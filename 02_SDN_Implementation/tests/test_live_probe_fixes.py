"Regression checks for live probe fixes (no Mininet required)."
import runpy,signal,subprocess,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ECMP=runpy.run_path(str(ROOT/"scripts/ecmp_live_probe.py"))
FAILOVER=runpy.run_path(str(ROOT/"scripts/failover_convergence_probe.py"))
class LiveProbeFixTests(unittest.TestCase):
 def test_ecmp_priority_matches_controller(self):
  self.assertEqual(ECMP["NORMAL_PRIORITY"],100)
  f={"src":"10.0.0.4","dst":"10.0.0.8","proto":"tcp","sport":43000,"dport":5300}
  flow="cookie=0, table=0, n_packets=2, priority=100,tcp,ipv4_src=10.0.0.4,ipv4_dst=10.0.0.8,tcp_src=43000,tcp_dst=5300 actions=output:3"
  self.assertEqual(ECMP["flows_for"](flow,f)[0]["priority"],100)
 def test_tcp_receiver_readiness_and_retries_are_reported(self):
  self.assertIn('print("READY",flush=True)',ECMP["SERVER"])
  self.assertIn("range(1,4)",ECMP["TCP"])
  self.assertIn('"result":"failed"',ECMP["TCP"])
  self.assertIn('json.loads(read_line_timeout(p.stdout,TCP_CONNECT_TIMEOUT+3))',Path(ROOT/"scripts/ecmp_live_probe.py").read_text())
  self.assertNotIn('print("CONNECTED",flush=True)',ECMP["TCP"])
  self.assertNotIn('read_line_timeout(p.stdout,2)',Path(ROOT/"scripts/ecmp_live_probe.py").read_text())
 def test_buffered_pipe_multiple_lines_are_read_without_losing_buffered_data(self):
  child=subprocess.Popen([sys.executable,"-u","-c","print('{\"connected\": true}',flush=True); print('next',flush=True)"],stdout=subprocess.PIPE)
  try:
   reader=ECMP["read_line_timeout"]
   self.assertEqual(reader(child.stdout,2),'{"connected": true}')
   self.assertEqual(reader(child.stdout,2),'next')
   self.assertEqual(child.wait(timeout=2),0)
  finally:
   if child.poll() is None:child.terminate();child.wait(timeout=2)
 def test_captured_ovs_flow_removed_priority_is_parsed(self):
  flow={"src":"10.0.0.4","dst":"10.0.0.8","proto":"tcp","sport":43000,"dport":5300}
  text="cookie=0xd15a5701, duration=4.404s, table=0, n_packets=95, n_bytes=12286, idle_timeout=300, send_flow_rem priority=100,tcp,in_port=1,nw_src=10.0.0.4,nw_dst=10.0.0.8,tp_src=43000,tp_dst=5300 actions=set_field:0->ip_dscp,set_queue:3,output:3"
  parsed=ECMP["flows_for"](text,flow)
  self.assertEqual(len(parsed),1)
  self.assertEqual(parsed[0]["priority"],100)
  self.assertEqual(parsed[0]["output"],3)
 def test_ping_statistics_include_sent_received_lost_errors(self):
  data=b"10 packets transmitted, 7 received, +1 errors, 30% packet loss\n"
  result,_=FAILOVER["parse_ping"](data,0,None,None)
  self.assertEqual({k:result["summary"][k] for k in ("sent","received","errors","lost","loss_percent")},{"sent":10,"received":7,"errors":1,"lost":3,"loss_percent":30.0})
 def test_monitor_termination_requests_sigint(self):
  class P:
   def __init__(self): self.sent=None
   def poll(self): return None
   def send_signal(self,s): self.sent=s
   def communicate(self,timeout): return (b"2 packets transmitted, 2 received, 0% packet loss\n",b"")
  p=P()
  output=FAILOVER["terminate_owned"](p)
  self.assertEqual(p.sent,signal.SIGINT)
  self.assertIn(b"packets transmitted",output)
if __name__=="__main__": unittest.main()
