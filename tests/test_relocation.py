import unittest

from initial_routes import generate
from lns import Search
from relocation import transfers, pack
from synthetic import make_case
from validator import validate


class TransferTests(unittest.TestCase):
    def test_every_destination_against_exhaustive_insertion(self):
        for layout in ("random","clustered","mixed"):
            case=make_case(split="dev",seed=12345,n=30,layout=layout)
            plan=generate(case)
            search=Search(case,plan.routes)
            found=transfers(search)
            gains={}
            for src, route in enumerate(plan.routes):
                for i in route[1:-1]:
                    for dst, target in enumerate(plan.routes):
                        if dst==src:
                            continue
                        for j in range(1,len(target)):
                            routes=list(plan.routes)
                            routes[src]=tuple(x for x in route if x!=i)
                            routes[dst]=target[:j]+(i,)+target[j:]
                            check=validate(case,[r for r in routes if len(r)>2])
                            if check.valid:
                                gain=plan.check.distance_tenths-check.distance_tenths
                                if gain>0:
                                    gains[i,dst]=max(gains.get((i,dst),0),gain)
            self.assertEqual(gains,{(i,j):v[0] for i,d in found.items() for j,v in d.items()})

    def test_empty_van_and_competing_moves(self):
        case=(3,3,(0,0,0,0,0,100,0),
              [(i,i,0,1,0,90,1) for i in (1,2,3)])
        search=Search(case,((0,1,0),(0,2,0),(0,3,0)))
        moves=transfers(search)
        routes,_,_=pack(search,tuple(moves),moves,50)
        result=validate(case,routes)
        self.assertTrue(result.valid)
        self.assertEqual(len(routes),2)
        self.assertEqual(result.distance_tenths,80)

    def test_large_case_and_cache(self):
        case=make_case(split="dev",seed=12001,n=200,layout="random")
        search=Search(case,generate(case).routes)
        first=search.transfer_options()
        self.assertTrue(first)
        self.assertIs(first,search.transfer_options())
        step=search.step("worst",count=2,limit_ms=50)
        self.assertLess(step.after,step.before)
        self.assertIsNot(first,search.transfer_options())
        self.assertTrue(validate(case,search.routes).valid)
