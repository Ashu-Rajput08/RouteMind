"""Synthetic Step 13 scenarios and preflight for the frozen safe controller."""
from initial_routes import generate, NoPlanFound


def preflight(case):
    fleet,capacity,depot,rows = case
    if not rows or not 50 <= len(rows) <= 200:
        return "unsupported_size"
    if type(fleet) is not int or type(capacity) is not int or min(fleet,capacity)<=0:
        return "invalid_fleet"
    if any(len(r)!=7 or any(type(x) is not int for x in r) for r in [depot,*rows]):
        return "invalid_fields"
    if depot[0]!=0 or sorted(r[0] for r in rows)!=list(range(1,len(rows)+1)):
        return "invalid_ids"
    if any(min(r[3:])<0 or r[4]>r[5] for r in [depot,*rows]):
        return "invalid_window_or_load"
    if max(r[3] for r in rows)>capacity:
        return "infeasible_customer"
    if sum(r[3] for r in rows)>fleet*capacity:
        return "infeasible_fleet"
    if any(r[4]+r[6]>depot[5] for r in rows):
        return "infeasible_return"
    return "ok"


def prepare(case):
    reason=preflight(case)
    if reason!="ok":
        return reason,None
    try:
        return "ready",generate(case)
    except NoPlanFound:
        # A heuristic failing to construct a solution is not an infeasibility proof.
        return "no_start_found",None


def challenges(case):
    fleet,cap,depot,rows=case
    first=rows[0]
    def change(**changes):
        r=list(first)
        for key,value in changes.items():
            r[int(key)]=value
        return fleet,cap,depot,[tuple(r),*rows[1:]]
    return {
        "infeasible_customer":change(**{"3":cap+1}),
        "infeasible_fleet":(1,cap,depot,rows),
        "infeasible_return":change(**{"4":depot[5],"5":depot[5],"6":1}),
        "invalid_window_or_load":change(**{"4":5,"5":4}),
        "invalid_ids":change(**{"0":rows[1][0]}),
        "invalid_fleet":(0,cap,depot,rows),
        "unsupported_size":(fleet,cap,depot,[]),
    }
