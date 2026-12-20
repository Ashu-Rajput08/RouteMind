"""Research only. Fresh PPO weights, original synthetic training split, no serving changes."""
from itertools import product
from random import Random
from collections import Counter
from pathlib import Path
import csv
import json
from hashlib import sha256
from time import perf_counter
import torch
from sb3_contrib import MaskablePPO
from adaptive_env import AdaptiveEnv
from timed_percent import ExcludeUpdates
from synthetic import make_case, LAYOUTS, fingerprint
from initial_routes import generate

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"experiments"/"balanced"
SEEDS=(9801,9802,9803)
SIZES=(150,175,200)
HORIZON=16


def layout_id(case):
    return sha256(json.dumps(fingerprint(case)).encode()).hexdigest()


def save(folder,name,rows):
    with (folder/(name+".csv")).open("x",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def cycle(seed):
    rng=Random(seed)
    bins={}
    for key in product(LAYOUTS,SIZES):
        values=list(range(14201,14207))
        rng.shuffle(values)
        bins[key]=values
    order=[]
    for _ in range(6):
        keys=list(bins)
        rng.shuffle(keys)
        order.extend((layout,n,bins[layout,n].pop()) for layout,n in keys)
    return order


class Balanced(AdaptiveEnv):
    def __init__(self,pool,seed):
        super().__init__(split="train")
        self.pool,self.seed=pool,seed
        self.index=0
        self.rows=[]

    def reset(self,*,seed=None,options=None):
        if options:
            raise ValueError("Training pool is fixed")
        if seed is not None:
            self.index=0
        if self.index%54==0:
            self.order=cycle(self.seed+self.index)
        self.key=self.order[self.index%54]
        self.index+=1
        self.turn=0
        case,plan=self.pool[self.key]
        obs,info=self._start(case,plan,210000+self.index)
        if not self.mask.any():
            raise RuntimeError("No starting move")
        return obs,info

    def step(self,action):
        obs,gain,done,_,info=super().step(action)
        self.turn+=1
        layout,n,case=self.key
        self.rows.append(dict(episode=self.index,turn=self.turn,case=case,n=n,layout=layout,
                              gain=gain,action=int(action),status=info["status"]))
        # Truncate rather than mislabelling a partial episode as a terminal route.
        return obs,gain,done,self.turn>=HORIZON and not done,info


def train():
    torch.set_num_threads(1)
    OUT.mkdir(parents=True,exist_ok=False)
    pool,seen={},set()
    for key in cycle(0):
        layout,n,seed=key
        case=make_case(split="train",seed=seed,n=n,layout=layout)
        seen.add(layout_id(case))
        pool[key]=(case,generate(case))
    if len(seen)!=54:
        raise RuntimeError("Unexpected repeated layout")
    (OUT/"training_ids.json").write_text(json.dumps(sorted(seen)))
    stats=[]
    for s in SEEDS:
        t=perf_counter()
        env=Balanced(pool,s)
        model=MaskablePPO("MlpPolicy",env,device="cpu",seed=s,n_steps=128,batch_size=64,
                          n_epochs=4,learning_rate=.001,ent_coef=.02,gamma=1,gae_lambda=.95,
                          policy_kwargs=dict(net_arch=dict(pi=[64,64],vf=[64,64])))
        model.learn(1024,callback=ExcludeUpdates(env))
        counts=Counter((r["layout"],r["n"],r["case"]) for r in env.rows)
        if set(counts)!=set(pool) or not all(torch.isfinite(p).all() for p in model.policy.parameters()):
            raise RuntimeError("Coverage or weights failed")
        model.save(OUT/f"candidate_{s}")
        save(OUT,f"steps_{s}",env.rows)
        stats.append(dict(seed=s,steps=len(env.rows),cases=len(counts),min_steps=min(counts.values()),
                          max_steps=max(counts.values()),seconds=round(perf_counter()-t,2)))
        print(stats[-1],flush=True)
        env.close()
    save(OUT,"coverage",stats)


if __name__=="__main__":
    train()
