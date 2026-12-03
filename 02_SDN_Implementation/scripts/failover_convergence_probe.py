"""Continuous-ping S1-S2 failover/recovery probe. Run in the project's Mininet CLI:
py exec(open('scripts/failover_convergence_probe.py').read(), dict(globals(), net=net))
Only the exact S1-S2 edge is changed. H1 continuously pings H2 at 100 ms.
The target link is restored in finally; evidence records convergence and loss.
"""
from datetime import datetime, timezone
from pathlib import Path
import json, os, re, signal, subprocess, time
from urllib.request import urlopen

HOSTS={"h1","h2","r1","r2","p1","p2","srv1","srv2"}
SWITCHES={"s1","s2","s3","s4","s5","s6"}
URL="http://127.0.0.1:8080/topology/status"
INTERVAL=0.1
TIMEOUT=60
STABLE=4

def command(argv):
 try:
  p=subprocess.run(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=15)
  return {"argv":argv,"returncode":p.returncode,"stdout":p.stdout,"stderr":p.stderr}
 except Exception as e:return {"argv":argv,"returncode":None,"stdout":"","stderr":str(e)}
def status():
 with urlopen(URL,timeout=5) as r:
  if r.status!=200:raise RuntimeError("topology API HTTP "+str(r.status))
  return json.loads(r.read().decode())
def edge_for(net):
 for link in net.links:
  if {link.intf1.node.name,link.intf2.node.name}=={"s1","s2"}:return link
 raise RuntimeError("S1-S2 edge missing")
def capture(net,out,label):
 row={"captured_utc":datetime.now(timezone.utc).isoformat(),"controller":status(),
      "bridges":command(["ovs-vsctl","list-br"]),"links":[],"flows":{}}
 for link in net.links:
  row["links"].append({"intf1":link.intf1.name,"node1":link.intf1.node.name,
   "intf2":link.intf2.name,"node2":link.intf2.node.name,
   "up1":bool(link.intf1.isUp()),"up2":bool(link.intf2.isUp())})
 for sw in sorted(net.switches,key=lambda x:x.name):
  f=command(["ovs-ofctl","-O","OpenFlow13","dump-flows",sw.name]);row["flows"][sw.name]=f
  (out/(label+"_"+sw.name+"_flows.txt")).write_text(f["stdout"] or f["stderr"])
 (out/(label+".json")).write_text(json.dumps(row,indent=2,sort_keys=True))
 return row
def wait_stable(edge,up,expected_links):
 end=time.monotonic()+TIMEOUT;stable=0;last={}
 while time.monotonic()<end:
  s=status();u=bool(edge.intf1.isUp()) and bool(edge.intf2.isUp())
  matches=(u==up and s.get("active_directed_links")==expected_links and
   s.get("connected_switch_count")==6 and len(set(s.get("connected_switches",[])))==6)
  stable=stable+1 if matches else 0
  last={"captured_utc":datetime.now(timezone.utc).isoformat(),"stable_samples":stable,
        "target_link_up":[bool(edge.intf1.isUp()),bool(edge.intf2.isUp())],
        "active_directed_links":s.get("active_directed_links"),
        "connected_switches":s.get("connected_switches"),"controller_status":s}
  if stable>=STABLE:
   last["stable"]=True;last["elapsed_seconds"]=round(TIMEOUT-max(0,end-time.monotonic()),3);return last
  time.sleep(1)
 last["stable"]=False;last["elapsed_seconds"]=TIMEOUT;return last
def terminate_owned(p):
 if p is None:return b""
 method="already_exited"
 if p.poll() is None:
  method="SIGINT";p.send_signal(signal.SIGINT)
 try:o,_=p.communicate(timeout=5)
 except subprocess.TimeoutExpired:
  method="SIGTERM_fallback";p.terminate()
  try:o,_=p.communicate(timeout=3)
  except subprocess.TimeoutExpired:method="SIGKILL_fallback";p.kill();o,_=p.communicate(timeout=3)
 p._probe_shutdown_method=method
 return o or b""
def restore_owner(out):
 if os.geteuid()!=0:return
 uid=int(os.environ.get("SUDO_UID","1000"));gid=int(os.environ.get("SUDO_GID","1000"))
 for item in [out,*out.rglob("*")]:
  try:os.chown(item,uid,gid)
  except OSError:pass
def parse_ping(data,start_epoch,down_epoch,restore_epoch):
 text=data.decode(errors="replace");replies=[]
 for line in text.splitlines():
  m=re.search(r"\[(\d+(?:\.\d+)?)\].*icmp_seq[= ](\d+)",line)
  if m:replies.append({"epoch":float(m.group(1)),"seq":int(m.group(2)),"line":line})
 summary=None
 for line in text.splitlines():
  m=re.search(r"(\d+) packets transmitted,\s*(\d+) (?:packets )?received(?:,\s*\+(\d+) errors?)?,?\s*([\d.]+)% packet loss",line)
  if m:summary={"sent":int(m.group(1)),"received":int(m.group(2)),"errors":int(m.group(3) or 0),"lost":max(0,int(m.group(1))-int(m.group(2))),"loss_percent":float(m.group(4)),"line":line}
 metrics={"summary":summary,"reply_count":len(replies),"replies":replies}
 if down_epoch is not None and restore_epoch is not None:
  expected=[seq for seq in range(1,(summary or {}).get("sent",len(replies))+1)
            if down_epoch<=start_epoch+(seq-1)*INTERVAL<restore_epoch]
  received={r["seq"] for r in replies}
  got=[seq for seq in expected if seq in received]
  metrics["failure_window_packets_sent_estimate"]=len(expected)
  metrics["failure_window_packets_received"]=len(got)
  metrics["failure_window_packets_lost_estimate"]=len(expected)-len(got)
  metrics["failure_window_loss_percent_estimate"]=(100.0*(len(expected)-len(got))/len(expected) if expected else None)
  before=[r for r in replies if r["epoch"]<down_epoch]
  after=[r for r in replies if r["epoch"]>=restore_epoch]
  if before and after:
   metrics["last_reply_before_down"]=before[-1]
   metrics["first_reply_after_restore"]=after[0]
   metrics["silence_across_fault_seconds"]=round(after[0]["epoch"]-before[-1]["epoch"],3)
   metrics["restore_to_first_reply_seconds"]=round(after[0]["epoch"]-restore_epoch,3)
 return metrics,text

def run(net):
 stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
 out=Path.cwd()/"evidence"/"final_live"/(stamp+"_failover");out.mkdir(parents=True,exist_ok=False)
 result={"status":"FAIL","started_utc":datetime.now(timezone.utc).isoformat(),
         "evidence_dir":str(out),"link":["s1","s2"],"monitor_interval_seconds":INTERVAL,
         "errors":[],"phases":{}}
 monitor=None; changed=False; failure=None; restore_error=None
 down_epoch=None;restore_epoch=None;monitor_epoch=None;edge=None;ping=b""
 try:
  if {h.name for h in net.hosts}!=HOSTS or {s.name for s in net.switches}!=SWITCHES:
   raise RuntimeError("unexpected Mininet nodes; refusing link operation")
  bridges=command(["ovs-vsctl","list-br"])
  if bridges["returncode"] or set(bridges["stdout"].splitlines())!=SWITCHES:
   raise RuntimeError("unexpected bridge inventory: "+bridges["stdout"])
  initial=status()
  if initial.get("connected_switch_count")!=6 or initial.get("active_directed_links")!=18:
   raise RuntimeError("controller is not at expected six-switch/18-link baseline")
  edge=edge_for(net)
  if not edge.intf1.isUp() or not edge.intf2.isUp():raise RuntimeError("S1-S2 is already down")
  result["phases"]["before"]=capture(net,out,"before")
  monitor=net.get("h1").popen(["ping","-n","-D","-i",str(INTERVAL),"-w","180","10.0.0.4"],
                               stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
  monitor_epoch=time.time();time.sleep(2)
  if monitor.poll() is not None:raise RuntimeError("ping monitor exited before link test")
  down_epoch=time.time();result["link_down_requested_utc"]=datetime.now(timezone.utc).isoformat()
  changed=True
  net.configLinkStatus("s1","s2","down")
  result["phases"]["down_convergence"]=wait_stable(edge,False,16)
  result["phases"]["down"]=capture(net,out,"down")
  if not result["phases"]["down_convergence"]["stable"]:raise RuntimeError("fabric did not converge with link down")
  time.sleep(5)
  restore_epoch=time.time();result["link_restore_requested_utc"]=datetime.now(timezone.utc).isoformat()
  net.configLinkStatus("s1","s2","up");changed=False
  result["phases"]["restore_convergence"]=wait_stable(edge,True,18)
  result["phases"]["restored"]=capture(net,out,"restored")
  if not result["phases"]["restore_convergence"]["stable"]:raise RuntimeError("fabric did not converge after restore")
  time.sleep(3);result["status"]="PASS"
 except Exception as e:
  failure=e;result["errors"].append(type(e).__name__+": "+str(e))
 finally:
  if changed:
   try:
    net.configLinkStatus("s1","s2","up");changed=False
    result["finally_restore_utc"]=datetime.now(timezone.utc).isoformat()
    if edge is None:edge=edge_for(net)
    result["phases"]["finally_convergence"]=wait_stable(edge,True,18)
    result["phases"]["finally_restored"]=capture(net,out,"finally_restored")
    if not result["phases"]["finally_convergence"]["stable"]:restore_error=RuntimeError("restore did not converge")
   except Exception as e:
    restore_error=e;result["errors"].append("CRITICAL restore error: "+type(e).__name__+": "+str(e))
  if monitor is not None:
   ping=terminate_owned(monitor)
   result["ping_monitor_shutdown_method"]=getattr(monitor,"_probe_shutdown_method","unknown")
  (out/"continuous_ping.txt").write_bytes(ping)
  metrics,text=parse_ping(ping,monitor_epoch or time.time(),down_epoch,restore_epoch)
  result["continuous_ping"]=metrics
  if down_epoch is not None and restore_epoch is not None:
   result["link_down_to_restore_seconds"]=round(restore_epoch-down_epoch,3)
   result["down_convergence_seconds"]=result.get("phases",{}).get("down_convergence",{}).get("elapsed_seconds")
   result["restore_convergence_seconds"]=result.get("phases",{}).get("restore_convergence",{}).get("elapsed_seconds")
  result["link_restored"]=bool(edge and edge.intf1.isUp() and edge.intf2.isUp())
  if restore_error:result["status"]="CRITICAL_RESTORE_FAILURE"
  result["finished_utc"]=datetime.now(timezone.utc).isoformat()
  (out/"failover_results.json").write_text(json.dumps(result,indent=2,sort_keys=True))
  report=("# Continuous failover validation\n\nStatus: %s\nLink restored: %s\n"
          "Down-to-restore: %s seconds\nDown convergence: %s seconds\n"
          "Restore convergence: %s seconds\nContinuous ping summary: %s\n"
          "Failure-window loss estimate: %s%%\nRecovery to first reply: %s seconds\nEvidence: %s\n")%(
    result["status"],result["link_restored"],result.get("link_down_to_restore_seconds","not measured"),
    result.get("down_convergence_seconds","not measured"),result.get("restore_convergence_seconds","not measured"),
    metrics.get("summary"),metrics.get("failure_window_loss_percent_estimate","not measured"),
    metrics.get("restore_to_first_reply_seconds","not measured"),out)
  (out/"report.md").write_text(report)
 restore_owner(out)
 print("Failover probe %s link_restored=%s evidence=%s"%(result["status"],result["link_restored"],out))
 if restore_error:raise RuntimeError("CRITICAL: could not verify S1-S2 restoration") from restore_error
 if failure:raise failure
 if result["status"]!="PASS":raise RuntimeError("failover validation failed")
 return result
if "net" in globals():
 result=run(net)
