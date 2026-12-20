"""Construct a starting plan in memory. Running this file uses only synthetic stops."""
from dataclasses import dataclass, field
from math import atan2
from time import perf_counter

from matrices import build
from validator import EXAMPLE, Result, validate


@dataclass(frozen=True)
class Plan:
    routes: tuple[tuple[int, ...], ...]
    check: Result
    order: str
    matrices: tuple | None = field(default=None,repr=False,compare=False)


class NoPlanFound(RuntimeError):
    """The attempted insertion orders failed. A feasible plan might still exist."""


def _on_time(route, stops, times):
    clock = 10 * stops[0][4]
    for a, b in zip(route, route[1:]):
        ready, due, service = stops[b][4:7]
        start = max(clock + int(times[a, b]), 10 * ready)
        if start > 10 * due:
            return False
        clock = start + 10 * service
    return True


def _gaps(route,stops,times):
    """Earliest departure and latest possible next start for each insertion."""
    latest=10*stops[0][5]
    suffix=[]
    for a,b in reversed(list(zip(route,route[1:]))):
        suffix.append(latest)
        latest=min(10*stops[a][5],latest-times[a,b]-10*stops[a][6])
    clock=10*stops[0][4]
    for pos,(a,b) in enumerate(zip(route,route[1:]),1):
        yield pos,a,b,clock,suffix[-pos]
        clock=max(clock+times[a,b],10*stops[b][4])+10*stops[b][6]


def _insert(order, stops, fleet, capacity, distances, times):
    routes, loads = [], []
    # Cache only within this construction, updating the one changed van.
    d=memoryview(distances)
    t=memoryview(times)
    empty=list(_gaps((0,0),stops,t))
    gaps=[]
    for customer in order:
        demand,ready,due,service=stops[customer][3:]
        best = None
        # Unused vans are identical, so consider just one new route.
        for van in range(min(fleet, len(routes) + 1)):
            new = van == len(routes)
            if demand + (0 if new else loads[van]) > capacity:
                continue
            route = (0, 0) if new else routes[van]
            for pos,a,b,depart,latest in (empty if new else gaps[van]):
                start=max(depart+t[a,customer],10*ready)
                if start>10*due or start+10*service+t[customer,b]>latest:
                    continue
                extra = d[a,customer] + d[customer,b] - d[a,b]
                key = (extra, van, pos)
                if best is not None and key >= best[0]:
                    continue
                candidate = route[:pos] + (customer,) + route[pos:]
                best = key, candidate
        if best is None:
            return None
        (_, van, _), route = best
        if van == len(routes):
            routes.append(route)
            loads.append(demand)
            gaps.append([])
        else:
            routes[van] = route
            loads[van] += demand
        gaps[van]=list(_gaps(route,stops,t))
    return tuple(routes)


def _sweep(stops, fleet, capacity, times, deadline):
    """Try geographic orders. Split each into feasible trips using fewest vans."""
    depot = stops[0]
    ids = sorted((i for i in stops if i), key=lambda i: atan2(
        stops[i][2] - depot[2], stops[i][1] - depot[1]))
    n = len(ids)
    # Try different starting streets. Avoid a full search on large cases.
    offsets = sorted(range(n), key=lambda j: stops[ids[j]][5])[:50]
    for offset in offsets:
        if perf_counter() >= deadline:
            break
        order = ids[offset:] + ids[:offset]
        # best[j] is the smallest fleet that covers the first j stops.
        best = [0] + [fleet + 1] * n
        parent = [-1] * (n + 1)
        for i in range(n):
            if perf_counter() >= deadline:
                return None
            if best[i] >= fleet:
                continue
            clock, load, previous = 10 * depot[4], 0, 0
            for j in range(i, n):
                idx = order[j]
                demand, ready, due, service = stops[idx][3:]
                load += demand
                start = max(clock + int(times[previous, idx]), 10 * ready)
                if load > capacity or start > 10 * due:
                    break
                clock = start + 10 * service
                previous = idx
                if clock + int(times[idx, 0]) <= 10 * depot[5] and best[i]+1 < best[j+1]:
                    best[j+1], parent[j+1] = best[i]+1, i
        if best[n] <= fleet:
            routes = []
            end = n
            while end:
                begin = parent[end]
                routes.append((0, *order[begin:end], 0))
                end = begin
            return tuple(reversed(routes))
    return None


def generate(case, *, fallback_ms=25):
    """Return the first independently verified plan for a validated input case."""
    if not 0 <= fallback_ms <= 100:
        raise ValueError("Use 0 to disable the fallback or up to 100 ms")
    fleet, capacity, depot, customers = case
    distances, times = build(depot, customers)
    stops = {row[0]: row for row in [depot, *customers]}
    priorities = (
        ("earliest deadline", lambda r: (r[5], r[0])),
        ("narrowest window", lambda r: (r[5] - r[4], r[5], r[0])),
        ("largest demand", lambda r: (-r[3], r[5], r[0])),
    )
    tried = set()
    for name, priority in priorities:
        order = tuple(r[0] for r in sorted(customers, key=priority))
        if order in tried:
            continue
        tried.add(order)
        routes = _insert(order, stops, fleet, capacity, distances, times)
        if routes is None:
            continue
        check = validate(case, routes)
        if not check.valid:
            raise RuntimeError(f"Initial plan failed independent validation: {check.errors}")
        return Plan(routes, check, name, (distances,times))
    if fallback_ms > 0:
        routes = _sweep(stops, fleet, capacity, times, perf_counter() + fallback_ms/1000)
        if routes is not None:
            check = validate(case, routes)
            if not check.valid:
                raise RuntimeError(f"Sweep failed independent validation: {check.errors}")
            return Plan(routes, check, "geographic sweep", (distances,times))
    raise NoPlanFound(f"No complete plan after {len(tried)} insertion orders "
                      f"and {fallback_ms} ms fallback allowance.")


if __name__ == "__main__":
    plan = generate(EXAMPLE)
    print("Synthetic example |", plan.order)
    for route, stats in zip(plan.routes, plan.check.routes):
        print(f"Van {stats.van}: {route} | load {stats.load}/{EXAMPLE[1]} | return {stats.return_time/10:g}")
        for visit in stats.visits:
            print(f"  Stop {visit.customer}: arrive {visit.arrival/10:g}, start {visit.start/10:g}, leave {visit.departure/10:g}")
    print(f"Validated | distance {plan.check.distance_tenths/10:g}")
