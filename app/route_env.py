"""Gymnasium interface to the synthetic route improvement problem."""
from itertools import product
from time import perf_counter

import gymnasium as gym
import numpy as np

from initial_routes import generate
from lns import Search, STRATEGIES
from synthetic import LAYOUTS, make_case


ACTIONS = tuple(product(STRATEGIES, (2, 4, 6), (25, 50)))
FEATURES = (
    "customers", "fleet_used", "mean_load", "max_load", "mean_leg",
    "max_detour", "mean_wait", "min_slack", "mean_slack", "mean_return",
    "relative_distance", "budget_left", "stalled", "last_gain", "last_count",
    "last_limit", "last_unknown", *(f"last_{op}" for op in STRATEGIES),
)


class RouteEnv(gym.Env):
    """One episode spends a fixed allowance on improving one valid plan."""
    metadata = {"render_modes": []}
    actions = ACTIONS

    def __init__(self, *, n=10, layout="mixed", budget_ms=200, split="dev"):
        super().__init__()
        if split not in ("dev", "train"):
            raise ValueError("Only synthetic development or training cases are allowed")
        if type(n) is not int or not 6 <= n <= 200 or layout not in LAYOUTS:
            raise ValueError("Use 6..200 customers and a supported synthetic layout")
        if type(budget_ms) is not int or not 50 <= budget_ms <= 500 or budget_ms % 25:
            raise ValueError("Budget must be 50..500 in multiples of 25 ms")
        self._split = split
        self.n, self.layout, self.budget_ms = n, layout, budget_ms
        self.action_space = gym.spaces.Discrete(len(ACTIONS))
        self.observation_space = gym.spaces.Box(0, 1, (len(FEATURES),), dtype=np.float32)
        self.search = None
        self.remaining = 0

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if options:
            raise ValueError("reset does not accept external cases, routes or split overrides")
        self.search = None
        self.remaining = 0
        case_seed, op_seed = map(int, self.np_random.integers(0, 2**32, size=2))
        case = make_case(split=self._split, seed=case_seed, n=self.n, layout=self.layout)
        # Surface a construction failure rather than silently replacing a hard case.
        plan = generate(case)
        return self._start(case, plan, op_seed)

    def _start(self, case, plan, op_seed):
        """Initialize search from a verified plan, shared by matched evaluations."""
        self.search = Search(case, plan.routes, seed=op_seed, matrices=plan.matrices)
        self.initial = self.search.check.distance_tenths
        self.remaining = self.budget_ms
        self.last = None
        self.stalled = 0
        self.last_gain = 0.0
        self.last_limit = 0
        self.longest = max(1, int(self.search.d.max()))
        return self._observe(), {"distance": self.initial / 10}

    def _observe(self):
        s = self.search
        fleet, cap, depot, _ = s.case
        horizon = max(1, 10*depot[5])
        routes = s.check.routes
        distance = s.check.distance_tenths
        loads = [r.load/cap for r in routes]
        visits = [v for r in routes for v in r.visits]
        slack = [10*s.stops[v.customer][5] - v.start for v in visits]
        detour = max(int(s.d[a,i] + s.d[i,b] - s.d[a,b])
                     for r in s.routes for a,i,b in zip(r, r[1:], r[2:]))
        last = self.last
        values = [
            self.n/200, len(routes)/fleet, sum(loads)/len(routes), max(loads),
            distance/((self.n + len(routes))*self.longest),
            max(0, detour)/(2*self.longest),
            sum(v.start-v.arrival for v in visits)/(self.n*horizon),
            min(slack)/horizon, sum(slack)/(self.n*horizon),
            sum(r.return_time for r in routes)/(len(routes)*horizon),
            distance/max(1, self.initial), self.remaining/self.budget_ms,
            min(1,self.stalled*25/self.budget_ms), self.last_gain,
            len(last.removed)/6 if last else 0, self.last_limit/50,
            bool(last and last.status=="UNKNOWN"),
            *(bool(last and last.strategy==op) for op in STRATEGIES),
        ]
        return np.asarray(values, dtype=np.float32)

    def _take(self, op, count, requested):
        limit = min(self.remaining, requested)
        step = self.search.step(op, count=count, limit_ms=limit)
        self.remaining -= limit
        return step,limit

    def step(self, action):
        if not self.remaining:
            raise gym.error.ResetNeeded("Call reset before starting a new episode")
        if not self.action_space.contains(action):
            raise ValueError("Unknown action")
        op, count, requested = self.actions[int(action)]
        self.last, limit = self._take(op, count, requested)
        step = self.last
        self.last_limit = limit
        self.last_gain = float((step.before-step.after)/max(1, self.initial))
        self.stalled = 0 if self.last_gain else self.stalled + 1
        info = dict(strategy=op, count=count, limit_ms=limit, remaining_ms=self.remaining,
                    status=step.status, before=step.before/10, distance=step.after/10)
        # The finite resource allowance is part of the task and observation.
        return self._observe(), self.last_gain, self.remaining == 0, False, info


if __name__ == "__main__":
    env = RouteEnv()
    start = perf_counter()
    _, info = env.reset(seed=8101)
    print("Initial distance", info["distance"])
    total = 0
    for op, size, limit in product(STRATEGIES, (2, 4), (25,)):
        _, reward, done, _, info = env.step(ACTIONS.index((op, size, limit)))
        total += reward
        print(op, size, info["before"], "->", info["distance"], round(reward, 6))
        if done:
            break
    print(f"Total reward {total:.6f}, including reset {(perf_counter()-start)*1000:.1f} ms")
    env.close()
