import unittest
from unittest.mock import patch
from adaptive_env import AdaptiveEnv, MENU, next_cap
from adaptive_eval import AdaptiveALNS
from synthetic import make_case
from initial_routes import generate
from validator import validate


class AdaptiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = make_case(split="dev",seed=14101,layout="random",n=200)
        cls.plan = generate(cls.case)

    def setUp(self):
        timer = patch("timed_percent.perf_counter",return_value=0.)
        self.now = timer.start()
        self.addCleanup(timer.stop)
        self.env = AdaptiveEnv()
        self.obs,_ = self.env._start(self.case,self.plan,14101)

    def test_guard_recovery(self):
        self.assertEqual(next_cap(20,10,10,False),5)
        self.assertEqual(next_cap(20,8,2,True),4)
        self.assertEqual(next_cap(5,4,3,False),7)
        self.assertEqual(next_cap(20,6,3,False),20)

    def test_no_large_circuit(self):
        env = self.env
        with patch.object(env.search,"transfer_options",return_value={i:{} for i in range(9)}):
            env._observe()
            self.assertEqual(max(env.actions[i][1] for i in env.mask.nonzero()[0]),8)
            with self.assertRaises(ValueError):
                env.step(MENU.index(("worst",10,5)))
        with patch.object(env.search,"transfer_options",return_value={}):
            env._observe()
            self.assertFalse(env.mask.any())

    def test_observation_and_reward(self):
        env = self.env
        self.assertTrue(env.observation_space.contains(self.obs))
        self.assertEqual(len(self.obs),32)
        i = max(env.mask.nonzero()[0],key=lambda i:env.actions[i][1])
        self.assertGreater(env.actions[i][1],6)
        with patch.object(env.search,"_circuit_repair",side_effect=AssertionError):
            obs,gain,_,_,info = env.step(i)
        self.assertTrue(env.observation_space.contains(obs))
        self.assertAlmostEqual(gain,(info["before"]-info["distance"])/info["before"])
        self.assertTrue(validate(self.case,env.search.routes).valid)
        env._start(self.case,self.plan,14101)
        self.assertFalse(env.recent)
        self.assertEqual(env.cap,20)

    def test_mask_at_deadline(self):
        self.now.return_value = .115
        self.env._observe()
        for i in self.env.mask.nonzero()[0]:
            _,k,limit = self.env.actions[i]
            self.assertLessEqual(k,6)
            self.assertEqual(limit,5)
        self.now.return_value = .121
        self.env._observe()
        self.assertFalse(self.env.mask.any())

    def test_shared_actions(self):
        policy = AdaptiveALNS(1)
        for _ in range(20):
            i = policy.choose(self.env.action_masks())
            self.assertTrue(self.env.mask[i])
            policy.update(i,.01,4)
        with self.assertRaises(ValueError):
            self.env.reset(options={"case":self.case})
