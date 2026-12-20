"""Transfer-only controller. Sizes below 150 are outside the training range."""
from collections import deque
from itertools import product
import gymnasium as gym
import numpy as np
from route_env import RouteEnv, FEATURES, STRATEGIES
from timed_percent import Clock, BUDGET

PCTS = (.5, 1, 3, 4, 5, 7.5, 10)
MENU = tuple(product(STRATEGIES, PCTS, (5, 15)))
STATE = FEATURES + ("recent_gain", "recent_success", "recent_cost", "recent_unknown",
                    "transfer_share", "load_range", "size_cap",
                    *("success_"+op for op in STRATEGIES))


def next_cap(cap, k, ms, unknown):
    if unknown or ms > 9:
        return max(1, min(cap//2, k//2))
    return min(20, cap+2) if ms <= 6 else cap


class AdaptiveEnv(RouteEnv):
    def __init__(self, *, n=200, budget_ms=BUDGET, **kw):
        if type(budget_ms) is not int or not 50 <= budget_ms <= 200:
            raise ValueError("Expected 50 to 200 ms")
        super().__init__(n=n, **kw)
        self.budget_ms = budget_ms
        self.action_space = gym.spaces.Discrete(len(MENU))
        self.observation_space = gym.spaces.Box(0,1,(len(STATE),),dtype=np.float32)

    def _start(self, case, plan, op_seed):
        self.n = len(case[3])
        if not 50 <= self.n <= 200:
            raise ValueError("Expected 50 to 200 customers")
        self.actions = [(op,(self.n*int(p*2)+199)//200,ms) for op,p,ms in MENU]
        self.recent = deque(maxlen=5)
        self.rates = dict.fromkeys(STRATEGIES,.5)
        self.cap = 20
        self.clock = None
        return super()._start(case,plan,op_seed)

    def _observe(self):
        if self.clock is None:
            self.clock = Clock(self.budget_ms)
            # Enable screening locally even below the generic LNS threshold.
            self.search.use_transfers = True
        s = self.search
        costs = [r[2] for r in self.recent]
        est = sum(costs)/len(costs) if costs else 4.
        # Avoid building a new transfer table when there is no time left.
        available = len(s.transfer_options()) if self.clock.left() >= 2 else 0
        loads = [r.load for r in s.check.routes]
        self.remaining = self.clock.left()
        bound = min(self.cap,available)
        if self.remaining < max(3,est*.75):
            bound = 0
        elif self.remaining < 2*est:
            bound = min(bound,6)
        self.mask = np.array([k<=bound and (ms==5 or self.remaining>=ms)
                              for _,k,ms in self.actions],dtype=bool)
        if not self.mask.any():
            self.remaining = 0.
        original = super()._observe()
        original[14] = len(self.last.removed)/20 if self.last else 0
        count = max(1,len(self.recent))
        extra = [sum(r[0] for r in self.recent)*10/count,
                 sum(r[0]>0 for r in self.recent)/count,est/20,
                 sum(r[1] for r in self.recent)/count,
                 available/self.n,(max(loads)-min(loads))/s.case[1],bound/20,
                 *self.rates.values()]
        return np.clip(np.asarray([*original,*extra],dtype=np.float32),0,1)

    def action_masks(self):
        return self.mask.copy()

    def _take(self, op, count, requested):
        if count > len(self.search.transfer_options()):
            raise RuntimeError("Unscreened repair")
        step,limit,_ = self.clock.attempt(self.search,op,count,requested)
        if step.removed:
            gain = (step.before-step.after)/self.initial
            unknown = step.status=="UNKNOWN"
            self.recent.append((gain,unknown,step.total_ms))
            self.rates[op] = .65*self.rates[op]+.35*float(gain>0)
            self.cap = next_cap(self.cap,count,step.total_ms,unknown)
        return step,limit

    def step(self, action):
        if not self.action_space.contains(action) or not self.mask[int(action)]:
            raise ValueError("Masked action")
        obs,gain,_,trunc,info = super().step(action)
        info.update(percent=MENU[int(action)][1],requested=MENU[int(action)][2],
                    cap=self.cap,actual_ms=self.last.total_ms,late=self.clock.late,
                    elapsed=self.clock.elapsed(),remaining_ms=self.remaining)
        return obs,gain,not self.mask.any(),trunc,info
