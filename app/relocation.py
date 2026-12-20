"""Screen single-stop transfers using forward and backward route times."""
import numpy as np
from ortools.sat.python import cp_model


def transfers(search, *, restrict=None):
    """For each customer and receiving van, retain its best feasible insertion."""
    d, t, stops = search.d, search.t, search.stops
    n = len(stops)
    owner = np.zeros(n,dtype=int)
    saved = np.zeros(n,dtype=np.int64)
    gaps = []
    for van,route in enumerate(search.routes):
        stats = search.check.routes[van]
        latest = 10*stops[0][5]
        for j in range(len(route)-2,-1,-1):
            a,b = route[j:j+2]
            leave = stats.visits[j-1].departure if j else 10*stops[0][4]
            gaps.append((van,j+1,a,b,leave,latest,search.case[1]-stats.load))
            if a:
                prev = route[j-1]
                owner[a] = van
                saved[a] = d[prev,a]+d[a,b]-d[prev,b]
                latest = min(10*stops[a][5],latest-t[a,b]-10*stops[a][6])
    if not gaps:
        return {}
    van,pos,a,b,leave,latest,space = np.asarray(gaps).T
    ids = np.arange(1,n) if restrict is None else np.asarray(restrict)
    x = ids[:,None]
    demand,ready,due,service = np.array([stops[i][3:7] for i in ids]).T[:,:,None]
    gain = saved[x] + d[a,b] - d[a,x] - d[x,b]
    start = np.maximum(leave+t[a,x],ready*10)
    ok = ((owner[x]!=van) & (gain>0) & (demand<=space) & (start<=10*due)
          & (start+10*service+t[x,b]<=latest))
    moves = {}
    for row,col in zip(*np.nonzero(ok)):
        i = int(ids[row])
        src,dst = int(owner[i]),int(van[col])
        option = (int(gain[row,col]), src, dst, int(pos[col]))
        choices = moves.setdefault(i,{})
        if dst not in choices or option[0] > choices[dst][0]:
            choices[dst] = option
    # Per-leg truncation can occasionally make skipping a stop take longer.
    for i in list(moves):
        route = search.routes[owner[i]]
        j = route.index(i)
        a,b = route[j-1],route[j+1]
        if t[a,b] > t[a,i]+t[i,b]+10*stops[i][6]:
            del moves[i]
    return moves


def pack(search, removed, moves, limit_ms):
    """Select compatible transfers, at most one change per van."""
    options = {}
    for i in removed:
        for gain,src,dst,pos in moves.get(i,{}).values():
            pair = tuple(sorted((src,dst)))
            if pair not in options or gain > options[pair][0]:
                options[pair] = gain,i,src,dst,pos
    if not options:
        return None
    model = cp_model.CpModel()
    used,terms,variables = {},[],[]
    for gain,i,src,dst,pos in options.values():
        take = model.new_bool_var(f"move_{i}_{dst}")
        variables.append((take,i,src,dst,pos))
        terms.append(gain*take)
        for v in (src,dst):
            used.setdefault(v,[]).append(take)
    for choices in used.values():
        model.add_at_most_one(choices)
    model.maximize(sum(terms))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.max_time_in_seconds = limit_ms/1000
    status = solver.solve(model)
    if status not in (cp_model.FEASIBLE,cp_model.OPTIMAL):
        return None,"UNKNOWN",solver.wall_time*1000
    routes = list(search.routes)
    for take,i,src,dst,pos in variables:
        if solver.value(take):
            routes[src] = tuple(x for x in routes[src] if x!=i)
            routes[dst] = routes[dst][:pos]+(i,)+routes[dst][pos:]
    return tuple(r for r in routes if len(r)>2),"TRANSFER_"+solver.status_name(status),solver.wall_time*1000
