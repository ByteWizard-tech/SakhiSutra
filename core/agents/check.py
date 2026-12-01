"""Check agent: vision comparison with the reference piece. Returns a flag reason, never a rejection."""
from core import llm
from core.photos import photo_url_ok
from core.agents import pay
from core.agents.common import active_assignment, msg, reported

UNAVAILABLE = "Automatic check unavailable; leader please review."
BAD_PHOTO_URL = "Sorry, I could not use that photo link. Please send the photo again."



def judge(sample_url: str | None, reference_url: str | None) -> tuple[bool, str]:
    """(looks_ok, reason). Offline, missing reference or model error -> not ok with UNAVAILABLE (leader decides)."""
    if not sample_url or not reference_url:
        return False, UNAVAILABLE
    verdict = llm.judge_photo(sample_url, reference_url)
    return verdict if verdict else (False, UNAVAILABLE)


# ---------- workflow ----------

def handle(ctx, action, target=None, fields=None):
    """photo | accept_flag / approve_photo / reject_flag (target=flag)."""
    if action == "photo":
        return _photo(ctx)
    return _resolve(ctx, target, "rejected_by_group" if action == "reject_flag" else "accepted")


def _photo(ctx):
    if ctx.ev.photo_url and not photo_url_ok(ctx.ev.photo_url):  # no URL = leader reviews by hand; never store or forward a token-bearing or plain-http URL
        return [ctx.reply(BAD_PHOTO_URL)]
    if ctx.is_leader and "reference" in (ctx.ev.text or "").lower():
        return _set_reference(ctx)
    order, a = active_assignment(ctx.store, ctx.member)
    if not order:
        return [ctx.reply("Photo received. You have no open task right now.")]
    ok, reason = judge(ctx.ev.photo_url, ctx.store.get("groups", ctx.ev.group_id).get("reference_photo_url"))
    if ok:
        return [ctx.reply("Looks good, it matches the reference piece.", speak=True)]
    fid = f"f_{ctx.store.next_id('f')}"
    pieces = reported(ctx.store, order["order_id"], ctx.mid)
    ctx.store.put("quality_flags", {"flag_id": fid, "order_id": order["order_id"], "member_id": ctx.mid,
                                    "photo_url": ctx.ev.photo_url, "reason": reason, "pieces": pieces,
                                    "status": "open", "ts": ctx.ev.ts.isoformat()})
    ctx.log("flag_raised", fid, {"reason": reason, "pieces": pieces}, ctx.mid)
    first = ("Approve", f"approve_photo:{fid}") if reason == UNAVAILABLE else ("Accept", f"accept_flag:{fid}")
    return [ctx.reply("Photo received. The group will look at it.", speak=True),
            msg(ctx.leader_id(), f"Check for {ctx.member['name']} ({pieces} {order['product']}): {reason} The group decides.", speak=True,
                buttons=[first, ("Reject", f"reject_flag:{fid}")])]


def _set_reference(ctx):
    if not ctx.ev.photo_url:
        return [ctx.reply("Please send the reference piece as a photo.")]
    group = ctx.store.get("groups", ctx.ev.group_id)
    group["reference_photo_url"] = ctx.ev.photo_url
    ctx.store.put("groups", group)
    ctx.log("reference_set", ctx.ev.group_id, {"photo_url": ctx.ev.photo_url}, ctx.mid)
    return [ctx.reply("Saved as the group's reference piece. Members' samples will be compared with it.")]


def _resolve(ctx, flag, status):
    if flag["status"] != "open":
        return [ctx.reply("Already decided.")]
    flag["status"] = status
    ctx.store.put("quality_flags", flag)
    ctx.log("flag_resolved", flag["flag_id"], {"status": status, "pieces": flag["pieces"]}, flag["member_id"])
    m = ctx.store.get("members", flag["member_id"])
    word = "accepted" if status == "accepted" else f"not accepted by the group; {flag['pieces']} pieces will not be paid"
    out = [ctx.reply(f"{m['name']}'s sample {word}.")]
    if status != "accepted":
        out.append(msg(m["member_id"], f"{m['name']}, the group did not accept your last sample. "
                       "Please talk to your leader.", speak=True))
    return out + pay.maybe_deliver(ctx, ctx.store.get("orders", flag["order_id"]))
