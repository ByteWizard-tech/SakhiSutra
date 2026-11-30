-- SQLite variant of db/schema.sql (keep the two in step).
-- Differences: jsonb/text[] -> JSON (TEXT), boolean -> BOOLEAN (INTEGER 0/1), timestamptz/date -> TEXT (ISO),
-- trigger -> SQLite BEFORE UPDATE/DELETE trigger with RAISE(ABORT).
-- Declared types JSON and BOOLEAN tell core/store.py how to (de)serialise.

create table if not exists groups (
  group_id text primary key,
  name text not null,
  leader_member_id text not null,
  lang text not null default 'kn',
  reference_photo_url text
);

create table if not exists members (
  member_id text primary key,
  group_id text not null references groups,
  telegram_user_id integer unique,
  name text not null,
  lang text not null default 'kn',
  role text not null check (role in ('leader', 'member')),
  capacity_per_day integer not null check (capacity_per_day > 0),
  skills JSON not null default '[]',
  rate_per_piece integer,
  join_code text unique
);

create table if not exists orders (
  order_id text primary key,
  group_id text not null references groups,
  buyer text,
  product text not null,
  quantity integer not null check (quantity > 0),
  created_at text not null,
  deadline text not null,
  material_per_piece integer not null,
  labour_hours_per_piece real not null,
  hourly_wage integer not null,
  overhead_per_piece integer not null,
  margin_per_piece integer not null,
  quoted_price_per_piece integer not null,
  labour_per_piece integer,
  status text not null check (status in
    ('draft', 'quote_approved', 'split_approved', 'in_production', 'delivered', 'paid')),
  delivered_at text,
  awaiting text check (awaiting in ('price', 'split', 'payout')),
  awaiting_since text,
  payout_overrides JSON,
  payout_paused BOOLEAN not null default 0
);

create table if not exists assignments (
  assignment_id text primary key,
  order_id text not null references orders,
  member_id text not null references members,
  pieces integer not null check (pieces >= 0),
  due_date text not null,
  overridden BOOLEAN not null default 0,
  unique (order_id, member_id)
);

create table if not exists progress (
  progress_id text primary key,
  order_id text not null references orders,
  member_id text not null references members,
  pieces integer not null check (pieces >= 0),
  ts text not null,
  source text not null check (source in ('text', 'voice', 'photo')),
  note text
);

create table if not exists quality_flags (
  flag_id text primary key,
  order_id text not null references orders,
  member_id text not null references members,
  photo_url text,
  reason text not null,
  pieces integer not null default 0,
  status text not null check (status in ('open', 'accepted', 'rejected_by_group')),
  ts text not null
);

create table if not exists reallocations (
  realloc_id text primary key,
  order_id text not null references orders,
  from_member_id text not null references members,
  to_member_id text not null references members,
  pieces integer not null check (pieces > 0),
  status text not null check (status in ('proposed', 'accepted', 'rejected'))
);

create table if not exists voice_pending (  -- a spoken number waiting for Yes/No before anything is stored
  pending_id text primary key,
  member_id text not null references members,
  group_id text not null references groups,
  intent text not null,
  fields JSON not null,
  event JSON not null,                       -- the original InboundEvent (its ts is used on Yes)
  status text not null check (status in ('open', 'confirmed', 'rejected', 'replaced', 'expired')),
  created_at text not null
);

create table if not exists counters (
  name text primary key,
  value integer not null
);

create table if not exists ledger (
  seq integer primary key,
  ts text not null,
  group_id text not null,
  event_type text not null,
  entity_id text not null,
  member_id text,
  payload JSON not null,
  prev_hash text not null,
  hash text not null unique
);

create trigger if not exists ledger_no_update before update on ledger
begin select raise(abort, 'ledger is append-only'); end;
create trigger if not exists ledger_no_delete before delete on ledger
begin select raise(abort, 'ledger is append-only'); end;
