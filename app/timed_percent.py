from time import perf_counter
from dataclasses import replace
from lns import Step
BUDGET = 120


class Clock:
    def __init__(self, budget=BUDGET):
        self.budget = budget
        self.start = perf_counter()
        self.late = False

    def elapsed(self):
        return (perf_counter()-self.start)*1000

    def left(self):
        return max(0., self.budget-self.elapsed())

    def attempt(self, search, op, count, requested):
        previous = search.routes, search.check
        limit = min(self.left(), requested)
        if limit < 1:
            cost = search.check.distance_tenths
            return Step(op, (), "DEADLINE", cost, cost, 0., 0.), 0., 0.
        step = search.step(op, count=count, limit_ms=limit, cap=20 if count > 6 else 6)
        left = self.budget-self.elapsed()
        if left < 0:
            self.late = True
            search.routes, search.check = previous
            step = replace(step,after=step.before)
        return step, limit, left if left >= 1 else 0.



from stable_baselines3.common.callbacks import BaseCallback
class ExcludeUpdates(BaseCallback):
    """A rollout can end mid-route. Do not charge PPO weight updates to that route."""
    def __init__(self, env):
        super().__init__()
        self.raw = env
        self.paused = None

    def _on_step(self):
        return True

    def _on_rollout_end(self):
        self.paused = perf_counter()

    def _on_rollout_start(self):
        if self.paused is not None:
            self.raw.clock.start += perf_counter()-self.paused
            self.paused = None
