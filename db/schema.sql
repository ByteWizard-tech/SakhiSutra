-- SakhiSutra Core schema (Supabase / Postgres). Source: docs/BACKEND_STRUCTURE.md §3.

create table groups (
  group_id text primary key,
  name text not null,
  leader_member_id text not null,
  lang text not null default 'kn',
  reference_photo_url text
);

create table members (
  member_id text primary key,
  group_id text not null references groups,
  telegram_user_id bigint unique,            -- written by Channel
  name text not null,
  lang text not null default 'kn',
  role text not null check (role in ('leader', 'member')),
  capacity_per_day int not null check (capacity_per_day > 0),
  skills text[] not null default '{}',
  rate_per_piece int,                        -- NOT DECIDED (piece vs hour); null = order labour rate
  join_code text unique                      -- 4 digits; Channel's /join maps telegram_user_id
);

create table orders (
  order_id text primary key,
  group_id text not null references groups,
  buyer text,                                -- NOT DECIDED whether stored
  product text not null,
  quantity int not null check (quantity > 0),
  created_at text not null,                  -- ISO with offset; text so the date is not shifted to UTC
  deadline date not null,
  material_per_piece int not null,
  labour_hours_per_piece numeric(4, 2) not null,
  hourly_wage int not null,
  overhead_per_piece int not null,
  margin_per_piece int not null,
  quoted_price_per_piece int not null,
  labour_per_piece int,                      -- paid per accepted piece; rescaled on a leader price change
  status text not null check (status in
    ('draft', 'quote_approved', 'split_approved', 'in_production', 'delivered', 'paid')),
  delivered_at date,                         -- on-time delivery record
  awaiting text check (awaiting in ('price', 'split', 'payout')),  -- leader reply expected after a Change tap
  awaiting_since text,                       -- ISO ts of the Change tap; expires after PENDING_REPLY_TIMEOUT_MIN
  payout_overrides jsonb,                    -- {member_id: amount} set by leader via change_payout
  payout_paused boolean not null default false  -- a member tapped Query; leader must resume
);

create table assignments (
  assignment_id text primary key,
  order_id text not null references orders,
  member_id text not null references members,
  pieces int not null check (pieces >= 0),
  due_date date not null,
  overridden boolean not null default false,
  unique (order_id, member_id)
);

create table progress (
  progress_id text primary key,
  order_id text not null references orders,
  member_id text not null references members,
  pieces int not null check (pieces >= 0),
  ts timestamptz not null,
  source text not null check (source in ('text', 'voice', 'photo')),
  note text                                  -- delay note when pieces = 0
);

create table quality_flags (
  flag_id text primary key,
  order_id text not null references orders,
  member_id text not null references members,
  photo_url text,
  reason text not null,
  pieces int not null default 0,
  status text not null check (status in ('open', 'accepted', 'rejected_by_group')),
  ts timestamptz not null
);

create table reallocations (
  realloc_id text primary key,
  order_id text not null references orders,
  from_member_id text not null references members,
  to_member_id text not null references members,
  pieces int not null check (pieces > 0),
  status text not null check (status in ('proposed', 'accepted', 'rejected'))
);

create table voice_pending (                -- a spoken number waiting for Yes/No before anything is stored
  pending_id text primary key,
  member_id text not null references members,
  group_id text not null references groups,
  intent text not null,
  fields jsonb not null,
  event jsonb not null,                      -- the original InboundEvent (its ts is used on Yes)
  status text not null check (status in ('open', 'confirmed', 'rejected', 'replaced', 'expired')),
  created_at timestamptz not null
);

create table counters (
  name text primary key,
  value bigint not null
);

-- Atomic id counter used by SupabaseStore.next_id (called via RPC).
create function next_id(counter text) returns bigint language sql as $$
  insert into counters (name, value) values (counter, 1)
  on conflict (name) do update set value = counters.value + 1
  returning value;
$$;

create table ledger (
  seq bigint primary key,
  ts text not null,                          -- text: hashed exactly as written
  group_id text not null,
  event_type text not null,
  entity_id text not null,
  member_id text,
  payload jsonb not null,
  prev_hash text not null,
  hash text not null unique
);

-- Append-only: block edits and deletes for everyone, including the service role.
create function ledger_append_only() returns trigger language plpgsql as $$
begin
  raise exception 'ledger is append-only';
end $$;
create trigger ledger_no_update_delete before update or delete on ledger
  for each row execute function ledger_append_only();
