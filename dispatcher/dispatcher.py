"""Reference serial dispatcher for the Nkageng-FS Command Ledger (synthetic mode).
Decision order is the contract the scheduled task must follow. Pure logic, no network.
At-most-once rule: the Effect Key Index row is written BEFORE the effect; a crash between the two
leaves a Prepared ledger row with an index row. recover() (live Step 3) holds it as UNKNOWN_OUTCOME and any retry of the
key is held as DUPLICATE_KEY (the index holds no operation key). Internal reversible rows left Claimed/Applied are held too,
and a later attempt on the same key is held UNKNOWN_OUTCOME.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

@dataclass
class Cmd:
    id: str; effect_key: str; operation_key: str; digest: str
    approved_digest: str|None; author: str; reviewer: str|None
    claim_token: str; fence: int; created: datetime
    lease_expires: datetime; agent: str = "dispatcher"; state: str = "Prepared"
    reason: str|None = None; note: str = ""
    external: bool = True   # CG-25: False = Internal reversible (no permanent Effect Key Index row)

@dataclass
class World:
    enabled: dict = field(default_factory=lambda: {"dispatcher": True})
    current_fence: dict = field(default_factory=dict)   # effect_key -> highest valid fence
    index: dict = field(default_factory=dict)           # effect_key -> command id (live Effect Key Index has NO operation key)
    unresolved: set = field(default_factory=set)        # internal keys whose earlier attempt was Held UNKNOWN_OUTCOME
    ledger_applied: dict = field(default_factory=dict)  # effect_key -> operation_key from Applied/Complete/Readback ledger rows
    effects: dict = field(default_factory=dict)         # effect_key -> count of real effects
    crash_after_index: bool = False
    crash_after_effect: bool = False

class Crash(Exception): pass

def hold(c, reason, note=""):
    c.state, c.reason, c.note = "Held", reason, note
    return c

def recover(world, cmds):
    """Step 3 of the live prompt. (a) Prepared/Claimed row whose command id is in the index; (b) Internal reversible row left Claimed/Applied."""
    index_cmds = set(world.index.values())
    for c in cmds:
        if c.state in ("Prepared", "Claimed") and c.id in index_cmds:
            hold(c, "UNKNOWN_OUTCOME", "index row exists, outcome unknown; human to decide")
        elif (not c.external) and c.state in ("Claimed", "Applied"):
            hold(c, "UNKNOWN_OUTCOME", "left mid-apply; outcome unknown; human to decide")
            world.ledger_applied.pop(c.effect_key, None)
            world.unresolved.add(c.effect_key)

def run(world, cmds, now):
    """Serial pass over Prepared commands, oldest first. Returns the processed commands."""
    queue = sorted([c for c in cmds if c.state == "Prepared"], key=lambda c: (c.created, c.id))
    # same-second ties on one effect key: neither may win (createdTime has 1-second resolution)
    by_key = {}
    for c in queue: by_key.setdefault(c.effect_key, []).append(c)
    ties = {c.id for k, l in by_key.items() for c in l
            if len([x for x in l if x.created.replace(microsecond=0) == c.created.replace(microsecond=0)]) > 1
            and len(l) > 1 and c.state == "Prepared" and c.effect_key not in world.index
            and c.effect_key not in world.ledger_applied}
    for c in queue:
        if not world.enabled.get(c.agent, False):
            hold(c, "AGENT_DISABLED"); continue
        if c.reviewer is None or c.reviewer == c.author:
            hold(c, "SAME_PRINCIPAL" if c.reviewer == c.author else "WRONG_ROLE"); continue
        if c.approved_digest != c.digest:
            hold(c, "DIGEST_MISMATCH"); continue
        if c.lease_expires <= now or c.fence < world.current_fence.get(c.effect_key, 0):
            hold(c, "STALE_FENCE"); continue
        if c.id in ties:
            hold(c, "SAME_SECOND_TIE"); continue
        known_op = world.ledger_applied.get(c.effect_key)
        if known_op:
            if known_op == c.operation_key:
                if world.effects.get(c.effect_key, 0) >= 1 or c.effect_key in world.ledger_applied:
                    c.state, c.note = "Readback", "replay: no second effect"
                else:
                    hold(c, "UNKNOWN_OUTCOME", "ledger row exists but no effect observed")
            else:
                hold(c, "DUPLICATE_KEY", "effect key already used by another operation")
            continue
        if c.effect_key in world.index:     # key known only from the index: operation key unknown, so any command is a duplicate
            hold(c, "DUPLICATE_KEY", "effect key exists only in the Effect Key Index")
            continue
        if (not c.external) and c.effect_key in world.unresolved:   # live prompt step 5 (f2)
            hold(c, "UNKNOWN_OUTCOME", "an earlier attempt on this key is unresolved; human to decide")
            continue
        world.current_fence[c.effect_key] = max(c.fence, world.current_fence.get(c.effect_key, 0))
        if c.external:
            world.index[c.effect_key] = c.id        # permanent Effect Key Index row, written BEFORE the effect
        if world.crash_after_index and c.external: raise Crash("after index")
        c.state = "Applied"
        world.ledger_applied[c.effect_key] = c.operation_key   # ledger row now Applied
        world.effects[c.effect_key] = world.effects.get(c.effect_key, 0) + 1
        if world.crash_after_effect: raise Crash("after effect")
        if world.effects[c.effect_key] == 1: c.state = "Complete"   # readback matched
        else: hold(c, "UNKNOWN_OUTCOME", "readback saw more than one effect")
    return queue
