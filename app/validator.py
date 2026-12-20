"""Check delivery sequences against raw stop data, independently of the solver."""
from dataclasses import dataclass
from math import isqrt
from numbers import Integral


@dataclass(frozen=True)
class Visit:
    customer: int
    arrival: int
    start: int
    departure: int


@dataclass(frozen=True)
class RouteStats:
    van: int
    load: int
    distance: int
    return_time: int
    visits: tuple[Visit, ...]


@dataclass(frozen=True)
class Result:
    errors: tuple[str, ...]
    routes: tuple[RouteStats, ...]

    @property
    def valid(self):
        return not self.errors

    @property
    def distance_tenths(self):
        # Never let a partial or invalid plan appear cheaper than a valid one.
        return sum(r.distance for r in self.routes) if self.valid else None


def validate(case, routes):
    """Use an analyze.load case and one [0, ..., 0] per used van.

    All returned times and distances are integer tenths. Loads are unscaled.
    """
    fleet, capacity, depot, customers = case
    stops = {row[0]: row for row in customers}
    if depot[0] != 0 or 0 in stops or len(stops) != len(customers):
        raise ValueError("Expected depot 0 and unique nonzero customer IDs")
    errors, stats = [], []
    seen = {}
    if not isinstance(routes, (list, tuple)):
        return Result(("Expected a list of van routes.",), ())
    if len(routes) > fleet:
        errors.append(f"Fleet limit exceeded: {len(routes)} vans, available {fleet}.")
    for van, route in enumerate(routes, 1):
        label = f"Van {van}"
        if not isinstance(route, (list, tuple)) or len(route) < 3:
            errors.append(f"{label}: expected depot, at least one customer, depot.")
            continue
        if any(isinstance(i, bool) or not isinstance(i, Integral) for i in route):
            errors.append(f"{label}: stop IDs must be integers.")
            continue
        if route[0] != 0 or route[-1] != 0 or 0 in route[1:-1]:
            errors.append(f"{label}: depot 0 must appear only at both ends.")
            continue
        unknown = sorted(set(route[1:-1]) - stops.keys())
        if unknown:
            errors.append(f"{label}: unknown customer IDs {unknown}.")
            continue

        previous = depot
        clock = 10 * depot[4]
        load = distance = 0
        visits = []
        for idx in route[1:]:
            stop = stops[idx] if idx else depot
            _, x, y, demand, ready, due, service = stop
            # Recompute from coordinates so a wrong cached table cannot pass unnoticed.
            leg = isqrt(100 * ((x - previous[1])**2 + (y - previous[2])**2))
            distance += leg
            arrival = clock + leg
            if idx == 0:
                if arrival > 10 * due:
                    errors.append(f"{label}: returns at {arrival/10:g}, depot closes at {due}.")
                break
            if idx in seen:
                errors.append(f"{label}: duplicate customer {idx}, first served by van {seen[idx]}.")
            else:
                seen[idx] = van
            load += demand
            start = max(arrival, 10 * ready)
            if start > 10 * due:
                errors.append(f"{label}: customer {idx} starts at {start/10:g}, deadline {due}.")
            clock = start + 10 * service
            visits.append(Visit(idx, arrival, start, clock))
            previous = stop
        if load > capacity:
            errors.append(f"{label}: load {load} exceeds capacity {capacity}.")
        stats.append(RouteStats(van, load, distance, arrival, tuple(visits)))
    missing = sorted(stops.keys() - seen.keys())
    if missing:
        errors.append(f"Missing customers: {missing}.")
    return Result(tuple(errors), tuple(stats))


# ID, X, Y, demand, earliest start, latest start, service duration
EXAMPLE = (2, 5, (0, 0, 0, 0, 0, 20, 0), [
    (1, 3, 0, 2, 5, 6, 2),
    (2, 5, 0, 3, 0, 9, 1),
    (3, 0, 4, 4, 0, 10, 1),
])


if __name__ == "__main__":
    for first in ([0, 1, 2, 0], [0, 2, 1, 0]):
        plan = [first, [0, 3, 0]]
        result = validate(EXAMPLE, plan)
        print(plan, "PASS" if result.valid else "FAIL")
        if result.valid:
            print("Total distance:", result.distance_tenths / 10)
        for error in result.errors:
            print(error)
