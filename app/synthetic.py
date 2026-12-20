"""Synthetic VRPTW cases. No benchmark inputs or solver-generated labels."""
import argparse
import json
import random
from math import atan2, ceil, isqrt, tau
from pathlib import Path

from validator import validate

SPLITS = ("dev", "train", "validation")
LAYOUTS = ("random", "clustered", "mixed")
EXTRA = ("ring","corridor","grid","edge_depot")
ROOT = Path(__file__).resolve().parent / "data" / "synthetic" / "v1"


def _leg(a, b):
    return isqrt(100 * ((a[0]-b[0])**2 + (a[1]-b[1])**2))


def make_case(*, split, seed, n=20, layout="mixed", scenario="standard"):
    """Return only (fleet, capacity, depot, customers), in original units."""
    if scenario not in ("standard","tight","capacity"):
        raise ValueError("Unknown synthetic scenario")
    if split not in SPLITS or layout not in LAYOUTS+EXTRA:
        raise ValueError("Unknown split or layout")
    if split=="train" and layout in EXTRA:
        raise ValueError("Additional geographies reserved for evaluation")
    if type(seed) is not int or seed < 0 or type(n) is not int or not 1 <= n <= 200:
        raise ValueError("Use a nonnegative integer seed and 1 to 200 customers")
    rng = random.Random(f"v1/{split}/{seed}/{n}/{layout}")
    depot_xy = (rng.randint(40, 60), rng.randint(40, 60))
    if layout=="edge_depot":
        depot_xy=(0, rng.randint(0,10))
    centers = [(rng.randint(12, 88), rng.randint(12, 88)) for _ in range(4)]
    points = {depot_xy}
    jobs = []
    for _ in range(n):
        clustered = layout == "clustered" or (layout == "mixed" and rng.random() < .5)
        for attempt in range(100):
            if layout=="ring":
                from math import cos,sin
                theta,radius=rng.random()*tau,rng.randint(32,40)
                x,y=depot_xy
                xy=(x+round(radius*cos(theta)),y+round(radius*sin(theta)))
            elif layout=="corridor":
                x=rng.randint(0,100)
                xy=(x,round(0.75*x)+rng.randint(0,12))
            elif layout=="grid":
                xy=(rng.randrange(21)*5,rng.randrange(21)*5)
            elif clustered:
                x, y = rng.choice(centers)
                xy = (x + rng.randint(-10, 10), y + rng.randint(-10, 10))
            else:
                xy = (rng.randint(0, 100), rng.randint(0, 100))
            if xy not in points:
                break
        else:
            raise RuntimeError("Could not sample distinct locations")
        points.add(xy)
        jobs.append((xy, rng.randint(1, 9), rng.randint(2, 12)))

    # Assign customer IDs before constructing the private feasibility witness.
    rng.shuffle(jobs)
    offset = rng.random() * tau
    def angle(i):
        x, y = jobs[i][0]
        return (atan2(y - depot_xy[1], x - depot_xy[0]) + offset) % tau

    order = sorted(range(n), key=angle)
    group_size = min(10, max(2, ceil(n / 2)))
    fleet = ceil(n / group_size)
    routes, rows = [], []
    max_load = last_return = 0
    for k in range(fleet):
        group = order[k*n//fleet:(k+1)*n//fleet]
        routes.append([0, *(i+1 for i in group), 0])
        max_load = max(max_load, sum(jobs[i][1] for i in group))
        previous, clock = depot_xy, 0
        for i in group:
            xy, demand, service = jobs[i]
            clock += _leg(previous, xy)
            # Window bounds surround arrival without labelling the exact visit time.
            ready = max(0, clock // 10 - rng.randint(10, 85))
            due = (clock + 9) // 10 + rng.randint(15, 110)
            if scenario == "tight":
                ready = max(0,clock//10 - 10)
                due = (clock+9)//10 + 10
            rows.append((i+1, *xy, demand, ready, due, service))
            clock += 10 * service
            previous = xy
        last_return = max(last_return, clock + _leg(previous, depot_xy))
    capacity = max_load + rng.randint(1, max(2, max_load // 3))
    if scenario == "capacity":
        capacity = max_load
    close = max((last_return + 9) // 10, max(r[5] for r in rows)) + rng.randint(10, 50)
    case = (fleet, capacity, (0, *depot_xy, 0, 0, close, 0), sorted(rows))
    check = validate(case, routes)
    if not check.valid:
        raise RuntimeError(f"Generator feasibility failure: {check.errors}")
    return case


def fingerprint(case):
    """Match layouts even if IDs, windows or demands change."""
    _, _, depot, rows = case
    return tuple(depot[1:3]), tuple(sorted(tuple(row[1:3]) for row in rows))


def export(root=ROOT):
    """Create a reproducible starter set. Refuse to mix it with existing files."""
    records, seen = [], set()
    for split, count in (("dev", 1), ("train", 60), ("validation", 15)):
        for seed in range(count):
            n = 4 if split == "dev" else (10, 20, 30, 40, 50)[seed % 5]
            layout = "mixed" if split == "dev" else LAYOUTS[seed % 3]
            case = make_case(split=split, seed=seed, n=n, layout=layout)
            key = fingerprint(case)
            if key in seen:
                raise RuntimeError("Duplicate customer layout across generated examples")
            seen.add(key)
            records.append((split, f"{layout}_{n}_{seed}.json", case))
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise FileExistsError(f"Choose an empty output folder: {root}")
    for split, name, case in records:
        folder = root / split
        folder.mkdir(exist_ok=True)
        (folder / name).write_text(json.dumps(case, indent=2), encoding="utf-8")
    print(f"Validated {len(seen)} distinct layouts in {root}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", type=Path, help="Empty folder for synthetic cases")
    args = parser.parse_args()
    if args.export:
        export(args.export)
    else:
        print(make_case(split="dev", seed=0, n=4))
