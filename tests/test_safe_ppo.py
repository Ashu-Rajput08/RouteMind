import unittest
from unittest.mock import Mock, patch
import numpy as np
from safe_ppo import solve, predict
from adaptive_env import MENU
from initial_routes import generate, Plan
from lns import Search, Step
from validator import validate
from synthetic import make_case


class SafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case=make_case(split="dev",seed=15101,layout="mixed",n=200)
        cls.plan=generate(cls.case)

    def setUp(self):
        timer=patch("timed_percent.perf_counter",return_value=0.)
        self.now=timer.start()
        self.addCleanup(timer.stop)
        self.model=Mock()
        self.model.predict.return_value=(MENU.index(("worst",.5,5)),None)

    def check_run(self,model):
        result=solve(self.case,self.plan,94,model)
        checked=validate(self.case,result.routes)
        self.assertTrue(checked.valid)
        self.assertEqual(checked.distance_tenths,result.final)
        self.assertLessEqual(result.final,result.initial)
        return result

    def test_bad_action(self):
        for raw in (-1,1,1.2,True,np.nan,[],[0,1]):
            self.model.predict.return_value=(raw,None)
            self.assertEqual(predict(self.model,np.ones(32),np.array([True,False]))[1],"invalid_action")

    def test_policy_crash_and_missing_model(self):
        self.model.predict.side_effect=RuntimeError("test")
        for m in (self.model,None):
            with patch.object(Search,"step",side_effect=RuntimeError("test")):
                r=self.check_run(m)
            self.assertEqual(r.history[0][0],"rule")
            self.assertEqual(r.initial,r.final)
            self.assertTrue(r.trigger)

    def test_policy_timeout(self):
        def slow(*args,**kwargs):
            self.now.return_value=.121
            return 0,None
        self.model.predict.side_effect=slow
        with patch.object(Search,"step") as repair:
            r=self.check_run(self.model)
            repair.assert_not_called()
        self.assertEqual(r.stop,"reserve")

    def test_persistent_solver_exception(self):
        with patch.object(Search,"step",side_effect=RuntimeError("simulated")) as repair:
            r=self.check_run(self.model)
        self.assertEqual(repair.call_count,2)
        self.assertEqual(r.initial,r.final)
        self.assertEqual(r.stop,"repair_error_RuntimeError")

    def test_stall(self):
        cost=self.plan.check.distance_tenths
        with patch.object(Search,"step",return_value=Step("worst",(1,),"FEASIBLE",cost,cost,1,1)):
            r=self.check_run(self.model)
        self.assertEqual(r.trigger,"stalled")
        self.assertEqual([t[0] for t in r.history],["ppo"]*3+["rule"]*2)

    def test_invalid_solver_route(self):
        with patch.object(Search,"_repair",return_value=(((0,1,0),),"OPTIMAL",1)):
            r=self.check_run(self.model)
        self.assertEqual(r.trigger,"REJECTED")
        self.assertEqual(r.initial,r.final)

    def test_best_survives_later_failure(self):
        original=Search.step
        def fail_second(search,*args,**kwargs):
            if search.routes!=self.plan.routes:
                search.routes=()
                raise RuntimeError("simulated")
            return original(search,*args,**kwargs)
        with patch.object(Search,"step",fail_second):
            r=self.check_run(self.model)
        self.assertLess(r.final,r.initial)
        self.assertEqual(r.final,r.history[0][3])

    def test_late_repair(self):
        original=Search.step
        def late(search,*args,**kwargs):
            result=original(search,*args,**kwargs)
            self.now.return_value=.121
            return result
        with patch.object(Search,"step",late):
            r=self.check_run(self.model)
        self.assertEqual(r.stop,"late")
        self.assertEqual(r.final,r.initial)

    def test_no_transfers(self):
        with patch.object(Search,"transfer_options",return_value={}):
            r=self.check_run(self.model)
        self.assertFalse(r.history)
        self.model.predict.assert_not_called()

    def test_invalid_start(self):
        with self.assertRaises(ValueError):
            solve(self.case,Plan(((0,1,0),),self.plan.check,"invalid"),0,self.model)
