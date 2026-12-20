"""Single-request adapter around the unchanged v1 controller."""
from time import perf_counter
import release

PIN = "fceaae042346ab1c18924e5e2517d3c5cab506ce0a0c4a159e609a82c30a3ecf"
MODEL = "adaptive_9802"
BUDGET = 120
SEARCH_SEED = 17011


class InputError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def fields(obj, names, where):
    if type(obj) is not dict or set(obj) != set(names):
        raise InputError("invalid_fields", f"{where} requires exactly {', '.join(names)}.")


def integer(x, name, minimum=0, maximum=1_000_000):
    if type(x) is not int or not minimum <= x <= maximum:
        raise InputError("invalid_number", f"{name} must be an integer in [{minimum}, {maximum}].")
    return x


def parse_request(body):
    fields(body,("fleet","capacity","depot","customers"),"Request")
    fleet=integer(body["fleet"],"fleet",1,200)
    capacity=integer(body["capacity"],"capacity",1)
    customers=body["customers"]
    if type(customers) is not list or not 50 <= len(customers) <= 200:
        raise InputError("unsupported_size","Provide 50 to 200 customers.")
    def stop(item,label,depot=False):
        names=("x","y","ready","due") + (() if depot else ("id","demand","service"))
        fields(item,names,label)
        values={k:integer(item[k],f"{label}.{k}",-1_000_000 if k in ("x","y") else 0)
                for k in names}
        if values["ready"]>values["due"]:
            raise InputError("invalid_window",f"{label} has ready later than due.")
        return (values.get("id",0),values["x"],values["y"],values.get("demand",0),
                values["ready"],values["due"],values.get("service",0))
    depot=stop(body["depot"],"depot",True)
    rows=sorted(stop(c,f"customers[{i}]") for i,c in enumerate(customers))
    if [r[0] for r in rows]!=list(range(1,len(rows)+1)):
        raise InputError("invalid_ids","Customer IDs must be unique and run from 1 through N.")
    return fleet,capacity,depot,rows


def describe_routes(routes, checked):
    return [dict(van=stats.van,stops=list(route),load=stats.load,
                 distance=stats.distance/10,return_time=stats.return_time/10,
                 visits=[dict(id=v.customer,arrival=v.arrival/10,start=v.start/10,
                              departure=v.departure/10) for v in stats.visits])
            for route,stats in zip(routes,checked.routes,strict=True)]


class Planner:
    def __init__(self):
        if release.ORIGIN!=PIN:
            raise RuntimeError("Unexpected evaluation freeze")
        self.model=release.load_frozen_model()
        import torch
        if (self.model.observation_space.shape!=(32,) or self.model.action_space.n!=56 or
                not all(torch.isfinite(p).all() for p in self.model.policy.parameters())):
            raise RuntimeError("Invalid frozen policy")
        self.model.policy.set_training_mode(False)
        # Initialize inference and the solver before accepting any customer request.
        from synthetic import make_case
        warm=self.plan(make_case(split="dev",seed=17001,n=200,layout="mixed"))
        reason=warm["fallback_reason"] or ""
        if reason.startswith(("policy_error","repair_error","invalid_action","bad_observation")):
            raise RuntimeError("Frozen planner warm-up failed")

    def plan(self,case):
        import torch
        from robustness import prepare
        from safe_ppo import solve
        t=perf_counter()
        status,plan=prepare(case)
        if plan is None:
            message=("No starting route found. Feasibility is unknown." if status=="no_start_found"
                     else "The delivery constraints failed the feasibility checks.")
            raise InputError(status,message)
        constructed=perf_counter()
        with torch.inference_mode():
            result=solve(case,plan,SEARCH_SEED,self.model,budget_ms=BUDGET)
        solved=perf_counter()
        checked=result.verified
        if (not checked.valid or checked.distance_tenths!=result.final or
                result.initial!=plan.check.distance_tenths or result.final>result.initial):
            raise RuntimeError("Unsafe output")
        routes=describe_routes(result.routes,checked)
        initial_routes=describe_routes(plan.routes,plan.check)
        return dict(version="v2",model=MODEL,valid=True,customers=len(case[3]),vans=len(routes),
                    initial_distance=result.initial/10,final_distance=result.final/10,
                    savings_pct=round(100*(result.initial-result.final)/result.initial,3)
                                if result.initial else 0.,
                    fallback_used=any(h[0]=="rule" for h in result.history),
                    fallback_reason=result.trigger or None,stop=result.stop,turns=len(result.history),
                    timing_ms=dict(search_budget=BUDGET,search=round(result.elapsed_ms,2),
                                   construction=round((constructed-t)*1000,2),
                                   solve=round((solved-constructed)*1000,2),
                                   pipeline=round((perf_counter()-t)*1000,2)),
                    initial_routes=initial_routes,routes=routes)
