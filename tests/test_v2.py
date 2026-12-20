import unittest, tempfile, math
from pathlib import Path
from unittest.mock import patch
import matrices, manage, synthetic

class NewChecks(unittest.TestCase):
    def test_shared_array(self):
        d,t=matrices.build((0,-1000000,-1000000),[(1,1000000,1000000)])
        self.assertIs(d,t)
        self.assertEqual(d[1,0],math.isqrt(800000000000000))
        with self.assertRaises(ValueError):
            t[1,0]=1

    def test_reserved(self):
        for layout in synthetic.EXTRA:
            with self.assertRaises(ValueError):
                synthetic.make_case(split="train",layout=layout,seed=1)

    def test_cycle(self):
        from train_balanced import cycle
        for seed in (9801,9802,9803):
            cases=cycle(seed)
            self.assertEqual(len(set(cases)),54)
            for i in range(0,54,9):
                self.assertEqual(len({(a,b) for a,b,_ in cases[i:i+9]}),9)

    def test_supervisor(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(manage,"CONTROL",Path(tmp)/"run"), patch.object(manage.time,"sleep"):
            for codes in ([1,0],[1,1,1,1],[0]):
                manage.CONTROL.write_text("mine")
                with patch.object(manage.subprocess,"call",side_effect=codes) as worker:
                    if len(codes)==4:
                        with self.assertRaises(RuntimeError):
                            manage.supervise("mine")
                    else:
                        manage.supervise("mine")
                    self.assertFalse(manage.CONTROL.exists())
                    manage.supervise("mine")
                    self.assertEqual(worker.call_count,len(codes))
