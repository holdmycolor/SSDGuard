import subprocess, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
import guard as g

class Tests(unittest.TestCase):
    def simulate(self,rate=1600,growth=1,exe=g.SERVER,change=True,dt=5):
        ident=(222,33)
        p=Path("task-8.log")
        streak={}
        with patch.object(g,'path',return_value=exe), patch.object(g,'notice') as notice, patch.object(g,'hold',return_value=True) as hold:
            for i in range(3):
                old={p:(1700*g.M+i*growth,i)}
                new={p:(1700*g.M+(i+1)*growth,i+int(change))}
                streak,_=g.check({ident:(0,0)},{ident:(0,rate*g.M*5)},old,new,dt,streak)
                if i<2:
                    hold.assert_not_called()
            return hold.call_count

    def test_rewrite(self):
        self.assertEqual(self.simulate(),0)
        with patch.object(g,'AUTO',True):
            self.assertEqual(self.simulate(),1)
    @patch.object(g,'AUTO',True)
    def test_normal(self):
        for opts in [dict(rate=2),dict(growth=300*g.M),dict(exe='/other'),dict(change=False),dict(dt=20)]:
            self.assertEqual(self.simulate(**opts),0)
    def test_other_alert(self):
        ident=(123,1)
        streak={}
        with patch.object(g,'path',return_value='/other'), patch.object(g,'notice') as notify, patch.object(g,'hold') as hold:
            for _ in range(5):
                streak,_=g.check({ident:(0,0)},{ident:(900*g.M,0)},{},{},5,streak)
            notify.assert_called_once()
            hold.assert_not_called()
    def test_real_resume(self):
        child=subprocess.Popen(['/bin/sleep','12'])
        try:
            time.sleep(.15)
            pid=child.pid
            start=g.counters(pid)[0]
            def state():
                return subprocess.check_output(['/bin/ps','-o','state=','-p',str(pid)],text=True).strip()[0]
            wait=time.sleep
            def observe(seconds):
                wait(.1)
                self.assertEqual(state(),'T')
            with tempfile.TemporaryDirectory() as d, patch.object(g,'MARK',Path(d)/'test.json'), patch.object(g,'SERVER',g.path(pid)), patch.object(g.time,'sleep',observe):
                self.assertFalse(g.hold(pid,start+1,1))
                self.assertTrue(g.hold(pid,start,1))
                wait(.1)
                self.assertNotEqual(state(),'T')
                self.assertFalse(g.MARK.exists())
                with patch.object(g.time,'sleep',side_effect=RuntimeError):
                    with self.assertRaises(RuntimeError):
                        g.hold(pid,start,1)
                wait(.1)
                self.assertNotEqual(state(),'T')
        finally:
            child.kill()
            child.wait()

if __name__ == '__main__':
    unittest.main()
