from random import Random
from adaptive_env import MENU
class AdaptiveALNS:
    """Reward each selected component by smoothed distance savings per ms."""
    def __init__(self,seed):
        self.rng = Random(seed)
        self.weights = [dict.fromkeys(col,1.) for col in zip(*MENU)]

    def choose(self, mask):
        ids = list(mask.nonzero()[0])
        weights = [self.weights[0][MENU[i][0]]*self.weights[1][MENU[i][1]]*
                   self.weights[2][MENU[i][2]] for i in ids]
        return self.rng.choices(ids,weights=weights)[0]

    def update(self, i, gain, ms):
        score = .2 + min(4.,500*gain/max(1.,ms))
        for weights,key in zip(self.weights,MENU[i]):
            weights[key] = .65*weights[key]+.35*score
