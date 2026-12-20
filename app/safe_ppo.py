"""Frozen adaptive PPO inference with a one-way fallback and a shared clock."""
from dataclasses import dataclass
from numbers import Integral
import numpy as np
from adaptive_env import AdaptiveEnv, MENU
from validator import validate


@dataclass(frozen=True)
class Outcome:
    routes: tuple
    initial: int
    final: int
    elapsed_ms: float
    trigger: str
    stop: str
    history: tuple
    verified: object


def predict(model, obs, mask):
    if model is None:
        return None, "missing_model"
    if not np.isfinite(obs).all():
        return None, "bad_observation"
    try:
        raw = np.asarray(model.predict(obs.copy(), deterministic=True, action_masks=mask.copy())[0])
        action = raw.item() if raw.size == 1 else None
    except Exception as exc:
        return None, "policy_error_" + type(exc).__name__
    if (not isinstance(action, Integral) or isinstance(action,bool)
            or not 0 <= action < len(mask) or not mask[action]):
        return None, "invalid_action"
    return int(action), ""


def fallback(mask):
    return max((i for i in np.flatnonzero(mask)
                if MENU[i][0]=="worst" and MENU[i][2]==5),
               key=lambda i: MENU[i][1], default=None)


def solve(case, plan, seed, model, *, budget_ms=120):
    """Accept a feasible start. Never reset the search clock when switching."""
    if [c[0] for c in sorted(case[3],key=lambda c:c[0])] != list(range(1,len(case[3])+1)):
        raise ValueError("Expected consecutive customer IDs")
    env = AdaptiveEnv(budget_ms=budget_ms)
    obs,_ = env._start(case,plan,seed)
    search,clock = env.search,env.clock
    # Search validates the input and all improvements before replacing immutable routes.
    best,check = search.routes,search.check
    initial = check.distance_tenths
    trigger,stop = "", "no_action"
    history = []
    stalled = weak = 0
    reserve = 5.
    while env.mask.any():
        if clock.left() < reserve:
            stop = "reserve"
            break
        mask = env.action_masks()
        if not trigger:
            action,trigger = predict(model,obs,mask)
        if trigger:
            action = fallback(mask)
        if action is None:
            stop = "no_safe_action"
            break
        # Best single feasible transfer is already cached. No second solver call.
        reference = max((v[0] for options in search.transfer_options().values()
                         for v in options.values()),default=0)
        if clock.left() < reserve:
            stop = "reserve"
            break
        before = check.distance_tenths
        owner = "rule" if trigger else "ppo"
        t = clock.elapsed()
        try:
            obs,_,done,_,info = env.step(action)
        except Exception as exc:
            # A failed repair can leave the environment partially updated.
            # Restore the snapshot and rebuild its mask without resetting time.
            search.routes,search.check = best,check
            status = "repair_error_"+type(exc).__name__
            history.append((owner,int(action),before,before,reference,status))
            if trigger or clock.left()<reserve:
                stop = status
                break
            trigger = status
            env.cap = min(env.cap,6)
            try:
                obs = env._observe()
            except Exception:
                stop = "observation_error"
                break
            continue
        step = env.last
        status = "late" if clock.late else step.status
        if (not search.check.valid or step.before!=before or step.after>before
                or step.after!=search.check.distance_tenths or clock.late):
            stop = "late" if clock.late else "invalid_result"
            history.append((owner,int(action),before,before,reference,stop))
            break
        if step.after < before:
            best,check = search.routes,search.check
        saved = before-step.after
        history.append((owner,int(action),before,step.after,reference,status))
        stalled = stalled+1 if not saved else 0
        weak = weak+1 if 2*saved < reference else 0
        reserve = max(5.,min(15.,clock.elapsed()-t+1))
        if not trigger:
            if status in ("UNKNOWN","REJECTED"):
                trigger = status
            elif stalled >= 3:
                trigger = "stalled"
            elif weak >= 3:
                trigger = "low_gain"
            if trigger:
                stalled = 0
        elif stalled >= 2:
            stop = "fallback_stalled"
            break
        if done:
            stop = "deadline" if clock.left()<reserve else "no_action"
            break
    elapsed = clock.elapsed()
    verified = validate(case,best)
    if not verified.valid or verified.distance_tenths!=check.distance_tenths:
        raise RuntimeError("Final verification failed")
    return Outcome(best,initial,verified.distance_tenths,elapsed,trigger,stop,tuple(history),verified)
