import unittest
from scripts.member2_preflight import capacity_bps, ready, wait_ready, apply_baseline_cap

class TestPreflight(unittest.TestCase):
    def test_capacity(self):
        self.assertEqual(capacity_bps({}), 100000000)
        self.assertEqual(capacity_bps({'SDN_DEFAULT_LINK_BPS':'50000000'}), 50000000)
        with self.assertRaises(ValueError):
            capacity_bps({'SDN_DEFAULT_LINK_BPS':'1','SDN_QOS_LINK_BPS':'2'})
        with self.assertRaises(ValueError): capacity_bps({'SDN_QOS_LINK_BPS':'0'})
    def test_ready(self):
        self.assertTrue(ready({'connected_switch_count':6,'active_directed_links':18}))
        self.assertFalse(ready({'connected_switch_count':0,'active_directed_links':0}))
    def test_stable(self):
        now = [0]
        def sleep(s): now[0] += s
        good = {'connected_switch_count':6,'active_directed_links':18}
        samples = iter([good, {}, good, good, good])
        self.assertEqual(wait_ready(10, lambda:next(samples), lambda:now[0], sleep), good)
        self.assertEqual(now[0],4)
    def test_timeout(self):
        now = [0]
        def sleep(s): now[0] += s
        with self.assertRaises(RuntimeError): wait_ready(3, lambda:{}, lambda:now[0], sleep)
    def test_cap(self):
        calls=[]
        apply_baseline_cap(['s1-eth1','s2-eth2'],100000000,lambda args,**kw:calls.append((args,kw)))
        self.assertEqual(len(calls),2)
        self.assertIn('100000000bit',calls[0][0])
        self.assertTrue(calls[0][1]['check'])
