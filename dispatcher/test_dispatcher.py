from datetime import datetime, timedelta
from dispatcher import *
T = datetime(2026,12,13,10,0,0)
def mk(i, key="K1", op="OP1", digest="d", appr="d", author="a", rev="r", fence=1, created=T, lease=T+timedelta(hours=1), agent="dispatcher"):
    return Cmd(i, key, op, digest, appr, author, rev, f"CLM-{i}", fence, created, lease, agent)
results=[]
def case(name, fn):
    fn(); results.append(name); print("PASS", name)

def t_normal():
    w=World(); c=mk("N1"); run(w,[c],T)
    assert c.state=="Complete" and w.effects["K1"]==1 and w.index["K1"]=="N1"
def t_replay():
    w=World(); a=mk("A"); run(w,[a],T); b=mk("B", created=T+timedelta(seconds=5)); run(w,[b],T)
    assert b.state=="Readback" and w.effects["K1"]==1
def t_dup():
    w=World(); a=mk("A"); run(w,[a],T); b=mk("B", op="OP2", created=T+timedelta(seconds=5)); run(w,[b],T)
    assert b.state=="Held" and b.reason=="DUPLICATE_KEY" and w.effects["K1"]==1
def t_stale_lease():
    w=World(); c=mk("S", lease=T-timedelta(minutes=1)); run(w,[c],T)
    assert c.reason=="STALE_FENCE" and not w.effects
def t_stale_fence():
    w=World(); w.current_fence["K1"]=5; c=mk("S", fence=3); run(w,[c],T)
    assert c.reason=="STALE_FENCE" and not w.effects
def t_digest():
    w=World(); c=mk("D", digest="CHANGED"); run(w,[c],T)
    assert c.reason=="DIGEST_MISMATCH" and not w.effects
def t_same_principal():
    w=World(); c=mk("P", author="x", rev="x"); run(w,[c],T)
    assert c.reason=="SAME_PRINCIPAL" and not w.effects
def t_wrong_role():
    w=World(); c=mk("R", rev=None); run(w,[c],T)
    assert c.reason=="WRONG_ROLE" and not w.effects
def t_tie():
    w=World(); a=mk("A", op="OP1"); b=mk("B", op="OP2"); run(w,[a,b],T)
    assert a.reason==b.reason=="SAME_SECOND_TIE" and not w.effects
def t_two_one_second_apart():
    w=World(); a=mk("A", op="OP1"); b=mk("B", op="OP2", created=T+timedelta(seconds=1)); run(w,[a,b],T)
    assert a.state=="Complete" and b.reason=="DUPLICATE_KEY" and w.effects["K1"]==1
def t_disabled():
    w=World(); w.enabled["dispatcher"]=False; c=mk("X"); run(w,[c],T)
    assert c.reason=="AGENT_DISABLED" and not w.effects
    w.enabled["dispatcher"]=True; c2=mk("Y"); run(w,[c2],T); assert c2.state=="Complete"
def t_crash_after_index():
    w=World(); w.crash_after_index=True; c=mk("C")
    try: run(w,[c],T); assert False
    except Crash: pass
    assert w.effects.get("K1",0)==0 and c.state=="Prepared" and w.index=={"K1":"C"}
    w.crash_after_index=False; recover(w,[c])
    assert c.state=="Held" and c.reason=="UNKNOWN_OUTCOME"              # live Step 3(a)
    c2=mk("C2", created=T+timedelta(seconds=9)); run(w,[c2],T)
    assert c2.reason=="DUPLICATE_KEY" and w.effects.get("K1",0)==0      # retry held, no silent re-apply
def t_crash_after_effect():
    w=World(); w.crash_after_effect=True; c=mk("C")
    try: run(w,[c],T); assert False
    except Crash: pass
    assert w.effects["K1"]==1
    w.crash_after_effect=False; c2=mk("C2", created=T+timedelta(seconds=9)); run(w,[c2],T)
    assert c2.state=="Readback" and w.effects["K1"]==1
def t_bulk_no_double_effect():
    import random; random.seed(7); w=World(); cmds=[]
    for i in range(500):
        k=f"K{random.randint(1,60)}"; op=f"OP{random.randint(1,3)}"
        cmds.append(mk(f"B{i}", key=k, op=op, created=T+timedelta(seconds=i*2)))
    run(w,cmds,T); assert max(w.effects.values())==1 and len(w.effects)==len(w.index)
def t_rerun_idempotent():
    w=World(); cmds=[mk(f"I{i}", key=f"K{i}", created=T+timedelta(seconds=i*2)) for i in range(20)]
    run(w,cmds,T); before=dict(w.effects); run(w,cmds,T); assert before==w.effects

def t_ledger_seed_duplicate():
    w=World(); w.ledger_applied["K1"]="OP1"; c=mk("L", op="OP9"); run(w,[c],T)
    assert c.reason=="DUPLICATE_KEY" and not w.effects
def t_ledger_seed_replay():
    w=World(); w.ledger_applied["K1"]="OP1"; c=mk("L", op="OP1"); run(w,[c],T)
    assert c.state=="Readback" and not w.effects
def t_seq_fixture_pass():
    # mirrors the live fixture set: 101 normal, then 102 replay, 103 duplicate, 110 stale fence, 104-109 holds
    w=World()
    c101=mk("SYN-101", key="K101", op="OP-101", fence=2, created=T)
    c102=mk("SYN-102", key="K101", op="OP-101", fence=2, created=T+timedelta(seconds=2))
    c103=mk("SYN-103", key="K101", op="OP-103", fence=3, created=T+timedelta(seconds=4))
    c110=mk("SYN-110", key="K101", op="OP-110", fence=1, created=T+timedelta(seconds=6))
    c104=mk("SYN-104", key="K104", op="OP-104", lease=T-timedelta(hours=5), created=T+timedelta(seconds=8))
    c105=mk("SYN-105", key="K105", op="OP-105", digest="dg105-CHANGED", appr="dg105", created=T+timedelta(seconds=10))
    c106=mk("SYN-106", key="K106", op="OP-106", author="a", rev="a", created=T+timedelta(seconds=12))
    c107=mk("SYN-107", key="K107", op="OP-107", rev=None, created=T+timedelta(seconds=14))
    c108=mk("SYN-108", key="K108", op="OP-108A", created=T+timedelta(seconds=16))
    c109=mk("SYN-109", key="K108", op="OP-108B", created=T+timedelta(seconds=16))
    cs=[c101,c102,c103,c110,c104,c105,c106,c107,c108,c109]; run(w,cs,T)
    got={c.id:(c.state,c.reason) for c in cs}
    exp={"SYN-101":("Complete",None),"SYN-102":("Readback",None),"SYN-103":("Held","DUPLICATE_KEY"),
         "SYN-110":("Held","STALE_FENCE"),"SYN-104":("Held","STALE_FENCE"),"SYN-105":("Held","DIGEST_MISMATCH"),
         "SYN-106":("Held","SAME_PRINCIPAL"),"SYN-107":("Held","WRONG_ROLE"),"SYN-108":("Held","SAME_SECOND_TIE"),
         "SYN-109":("Held","SAME_SECOND_TIE")}
    assert got==exp, got
    assert w.effects=={"K101":1}
def t_internal_no_index():
    w=World(); c=mk("I1"); c.external=False; run(w,[c],T)
    assert c.state=="Complete" and w.effects["K1"]==1 and not w.index
    c2=mk("I2", created=T+timedelta(seconds=5)); c2.external=False; run(w,[c2],T)
    assert c2.state=="Readback" and w.effects["K1"]==1 and not w.index
    c3=mk("I3", op="OP9", created=T+timedelta(seconds=9)); c3.external=False; run(w,[c3],T)
    assert c3.reason=="DUPLICATE_KEY"
def t_internal_accepted_residual_after_purge():
    # documents the trade-off Lloyd approved: once an Internal reversible ledger row has been archived
    # and purged, a replay of the same effect key is no longer recognised and applies again (reversible).
    w=World(); c=mk("P1"); c.external=False; run(w,[c],T)
    w.ledger_applied.clear()
    c2=mk("P2", created=T+timedelta(seconds=5)); c2.external=False; run(w,[c2],T)
    assert w.effects["K1"]==2 and not w.index
def t_external_survives_purge():
    w=World(); c=mk("E1"); run(w,[c],T)
    w.ledger_applied.clear()   # ledger rows archived and purged; the index survives
    c2=mk("E2", op="OP9", created=T+timedelta(seconds=5)); run(w,[c2],T)
    assert c2.reason=="DUPLICATE_KEY" and w.effects["K1"]==1
def t_internal_crash_applied_then_retry():
    w=World(); w.crash_after_effect=True; c=mk("X1"); c.external=False
    try: run(w,[c],T); assert False
    except Crash: pass
    assert c.state=="Applied" and w.effects["K1"]==1 and not w.index
    w.crash_after_effect=False; recover(w,[c])
    assert c.state=="Held" and c.reason=="UNKNOWN_OUTCOME" and "K1" in w.unresolved      # live Step 3(b)
    c2=mk("X2", created=T+timedelta(seconds=9)); c2.external=False; run(w,[c2],T)
    assert c2.reason=="UNKNOWN_OUTCOME" and w.effects["K1"]==1                            # live step 5 (f2): no second effect
def t_internal_claimed_is_held():
    w=World(); c=mk("X3"); c.external=False; c.state="Claimed"; recover(w,[c])
    assert c.state=="Held" and c.reason=="UNKNOWN_OUTCOME" and not w.effects
def t_external_applied_crash_retry_is_readback():
    w=World(); w.crash_after_effect=True; c=mk("X4")
    try: run(w,[c],T); assert False
    except Crash: pass
    w.crash_after_effect=False; recover(w,[c])
    assert c.state=="Applied"                                   # external Applied rows are not touched by Step 3 (known gap, see notes)
    c2=mk("X5", created=T+timedelta(seconds=9)); run(w,[c2],T)
    assert c2.state=="Readback" and w.effects["K1"]==1
def t_approval_conditions_are_digest_mismatch():
    # live rule 5c: an expired, rejected or wrong-approver approval is treated as no valid approval (DIGEST_MISMATCH)
    w=World(); c=mk("Z1", appr=None); run(w,[c],T)
    assert c.reason=="DIGEST_MISMATCH" and not w.effects
for n,f in [(k,v) for k,v in dict(globals()).items() if k.startswith("t_")]: case(n,f)
print(len(results),"cases passed")
