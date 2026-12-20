"""Bounded large neighbourhood search. Inputs are supplied in memory."""
from dataclasses import dataclass
from math import ceil
from random import Random
from time import perf_counter

from ortools.sat.python import cp_model

from matrices import build
from validator import validate
from relocation import transfers, pack

STRATEGIES = ("random", "worst", "related", "geographic")


def percentage_count(n, percent, cap=6):
    """Count customers only, round up once and apply an explicit cost ceiling."""
    if type(n) is not int or n < 1 or type(percent) is not int or not 1 <= percent <= 100:
        raise ValueError("Expected positive customer count and whole percent 1..100")
    if type(cap) is not int or not 1 <= cap <= 20:
        raise ValueError("Expected a cap from 1 to 20")
    return min(cap, (n * percent + 99) // 100)


@dataclass(frozen=True)
class Step:
    strategy: str
    removed: tuple
    status: str
    before: int
    after: int
    solve_ms: float
    total_ms: float


class Search:
    # Set to None for the original circuit-only control in matched experiments.
    transfer_threshold = 150

    def __init__(self, case, routes, seed=0, *, matrices=None):
        self.case = case
        self.routes = tuple(tuple(r) for r in routes)
        self.check = validate(case, self.routes)
        if not self.check.valid:
            raise ValueError(self.check.errors)
        self.stops = {s[0]: s for s in [case[2], *case[3]]}
        self.d, self.t = matrices if matrices is not None else build(case[2], case[3])
        self.rng = Random(seed)
        self._cached_routes = None
        self._moves = {}
        self.use_transfers = (self.transfer_threshold is not None
                              and len(case[3]) >= self.transfer_threshold)

    def transfer_options(self):
        if self.use_transfers and self.routes is not self._cached_routes:
            self._moves = transfers(self)
            self._cached_routes = self.routes
        return self._moves

    def select(self, strategy, count):
        ids = sorted(self.stops.keys() - {0})
        if strategy not in STRATEGIES or not 1 <= count <= len(ids):
            raise ValueError("Invalid removal strategy or count")
        moves = self.transfer_options()
        if len(moves) >= count:
            ids = sorted(moves)
        if strategy == "random":
            return tuple(self.rng.sample(ids, count))
        if strategy == "worst":
            if len(moves) >= count:
                return tuple(sorted(ids, key=lambda i: -max(moves[i].values())[0])[:count])
            savings = {i: self.d[a,i] + self.d[i,b] - self.d[a,b]
                       for route in self.routes for a,i,b in zip(route, route[1:], route[2:])}
            return tuple(sorted(ids, key=lambda i: -savings[i])[:count])
        anchor = self.rng.choice(ids)
        scale = max(1, self.d[anchor].max())
        def score(i):
            proximity = self.d[anchor,i] / scale
            if strategy == "geographic":
                return proximity
            a, b = self.stops[anchor], self.stops[i]
            return (proximity + abs(a[3]-b[3]) / self.case[1]
                    + (abs(a[4]-b[4])+abs(a[5]-b[5])) / max(1, 2*self.case[2][5]))
        return (anchor, *sorted((i for i in ids if i != anchor), key=score)[:count-1])

    def _repair(self, removed, limit_ms):
        moves = self.transfer_options()
        if len(moves) >= len(removed) and all(i in moves for i in removed):
            return pack(self, removed, moves, limit_ms)
        return self._circuit_repair(removed, limit_ms)

    def _circuit_repair(self, removed, limit_ms):
        fleet, cap, depot, _ = self.case
        routes = list(self.routes)
        active = [v for v,r in enumerate(routes) if set(r).intersection(removed)]
        # Include a nearby alternative even if all removed stops came from one van.
        others = [v for v in range(len(routes)) if v not in active]
        if len(active) < 3 and others:
            active.append(min(others, key=lambda v: min(self.d[i,j] for i in removed
                                                        for j in routes[v][1:-1])))
        if len(active) < 3 and len(routes) < fleet:
            active.append(len(routes))
            routes.append((0, 0))
        model = cp_model.CpModel()
        choices = {i: [] for i in removed}
        arcs, cost = {}, []
        stops = self.stops
        ids = set().union(*(routes[v] for v in active)) - {0}
        start = {i: model.new_int_var(10*stops[i][4], 10*stops[i][5], f"start{i}") for i in ids}
        rank = {i: model.new_int_var(1, len(ids), f"rank{i}") for i in ids}
        for v in active:
            fixed = [i for i in routes[v][1:-1] if i not in choices]
            remaining = cap - sum(stops[i][3] for i in fixed)
            for a,b in zip(fixed, fixed[1:]):
                model.add(rank[a] < rank[b])
            nodes = [0, *fixed, *removed]
            local = {i: k for k,i in enumerate(nodes)}
            circuit, load = [], []
            for i in removed:
                use = model.new_bool_var(f"use{v}_{i}")
                choices[i].append(use)
                circuit.append((local[i], local[i], use.Not()))
                load.append(stops[i][3] * use)
            model.add(sum(load) <= remaining)
            if not fixed:
                empty = model.new_bool_var(f"empty{v}")
                circuit.append((0, 0, empty))
                for i in removed:
                    model.add_implication(empty, choices[i][-1].Not())
            chain = set(zip([0, *fixed], [*fixed, 0]))
            arcs[v] = {}
            for a in nodes:
                for b in nodes:
                    if a == b or (a not in choices and b not in choices and (a,b) not in chain):
                        continue
                    delta = int(self.t[a,b]) + (10*stops[a][6] if a else 0)
                    if 10*stops[a][4] + delta > 10*stops[b][5]:
                        continue
                    take = model.new_bool_var(f"arc{v}_{a}_{b}")
                    circuit.append((local[a], local[b], take))
                    arcs[v][a,b] = take
                    cost.append(int(self.d[a,b]) * take)
                    depart = start[a] if a else 10*depot[4]
                    deadline = start[b] if b else 10*depot[5]
                    model.add(depart + delta <= deadline).only_enforce_if(take)
                    if a and b:
                        model.add(rank[a] < rank[b]).only_enforce_if(take)
            model.add_circuit(circuit)
        for options in choices.values():
            model.add_exactly_one(options)
        old = sum(self.check.routes[v].distance for v in active if v < len(self.routes))
        model.add(sum(cost) < old)
        model.minimize(sum(cost))
        solver = cp_model.CpSolver()
        solver.parameters.num_search_workers = 1
        solver.parameters.max_time_in_seconds = limit_ms / 1000
        status = solver.solve(model)
        name = ("NO_SHORTER_REPAIR" if status == cp_model.INFEASIBLE
                else solver.status_name(status))
        ms = solver.wall_time * 1000
        if status == cp_model.MODEL_INVALID:
            raise RuntimeError(solver.response_stats())
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None, name, ms
        for v in active:
            successor = {a:b for (a,b),x in arcs[v].items() if solver.value(x)}
            path = [0]
            while path[-1] in successor:
                path.append(successor[path[-1]])
                if path[-1] == 0:
                    break
            routes[v] = tuple(path)
        return tuple(r for r in routes if len(r) > 1), name, ms

    def step_percent(self, strategy, percent, limit_ms=25, *, cap=6):
        count = percentage_count(len(self.stops)-1, percent, cap)
        return self.step(strategy, limit_ms=limit_ms, count=count, cap=cap)

    def step(self, strategy, fraction=.10, limit_ms=50, *, count=None, cap=6):
        if not 0 < fraction <= 1 or not 0 < limit_ms <= 100:
            raise ValueError("Expected fraction in (0,1] and solver limit in (0,100] ms")
        begin = perf_counter()
        before = self.check.distance_tenths
        n = len(self.stops)-1
        if type(cap) is not int or not 1 <= cap <= 20:
            raise ValueError("Expected a cap from 1 to 20")
        if count is None:
            count = min(cap, n, max(2, ceil(n*fraction)))
        elif type(count) is not int or not 1 <= count <= min(cap, n):
            raise ValueError("Explicit repair size must fit the case and cap")
        removed = self.select(strategy, count)
        candidate, status, ms = self._repair(removed, limit_ms)
        if candidate is not None:
            checked = validate(self.case, candidate)
            if checked.valid and checked.distance_tenths < before:
                self.routes, self.check = candidate, checked
            else:
                status = "REJECTED"
        return Step(strategy, removed, status, before, self.check.distance_tenths,
                    ms, (perf_counter()-begin)*1000)

    def run_economy(self):
        """One pass over all strategies with two stops and a 25 ms solver target."""
        return self.run(steps=len(STRATEGIES), limit_ms=25, count=min(2, len(self.stops)-1))

    def run(self, steps=8, limit_ms=50, fraction=.10, *, count=None):
        history = []
        for i in range(steps):
            history.append(self.step(STRATEGIES[i % len(STRATEGIES)], fraction, limit_ms, count=count))
            if len(history) >= len(STRATEGIES) and history[-len(STRATEGIES)].before == history[-1].after:
                break
        return history


if __name__ == "__main__":
    from initial_routes import generate
    from synthetic import make_case

    case = make_case(split="dev", seed=0, n=4)
    search = Search(case, generate(case).routes)
    print("Before", search.routes, search.check.distance_tenths / 10)
    history = search.run()
    for step in history:
        print(step.strategy, step.removed, step.status, step.after / 10)
    print("After", search.routes, search.check.distance_tenths / 10)
    print(f"Solver {sum(s.solve_ms for s in history):.1f} ms | "
          f"full search loop {sum(s.total_ms for s in history):.1f} ms")
