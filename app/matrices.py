"""One immutable distance/travel-time array per problem. Units are tenths."""
import numpy as np


def build(depot,customers):
    rows=sorted([depot,*customers])
    if [r[0] for r in rows]!=list(range(len(rows))) or depot[0]!=0:
        raise ValueError("Invalid stop IDs")
    xy=np.asarray([r[1:3] for r in rows],dtype=np.int64)
    if np.any(xy < -1_000_000) or np.any(xy > 1_000_000):
        raise ValueError("Unsupported coordinates")
    x,y=xy.T
    squared=(np.subtract.outer(x,x)**2+np.subtract.outer(y,y)**2)*100
    d=np.sqrt(squared).astype(np.int64)
    # Correct at the integer boundary rather than trusting floating point rounding.
    d-=d*d>squared
    d+=(d+1)**2<=squared
    d.flags.writeable=False
    return d,d
