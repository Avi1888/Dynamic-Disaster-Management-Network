
"""Live ECMP probe. Execute in this project's Mininet CLI with:
py exec(open('scripts/ecmp_live_probe.py').read(), dict(globals(), net=net))
"""

import queue
import threading
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import re
import subprocess
import sys
import time
from urllib.request import urlopen


HOSTS = {"h1", "h2", "r1", "r2", "p1", "p2", "srv1", "srv2"}
SWITCHES = {"s1", "s2", "s3", "s4", "s5", "s6"}
SRC, DST = "10.0.0.4", "10.0.0.8"
COUNT = 10
BASE = 5300
NORMAL_PRIORITY = 100
TCP_CONNECT_TIMEOUT = 5


SERVER = r"""import selectors,socket,sys,threading
q=selectors.DefaultSelector()
def handle(c):
 try:
  c.settimeout(120)
  while True:
   d=c.recv(4096)
   if not d: break
   c.sendall(b"ack")
 except OSError: pass
 finally: c.close()
for p in map(int,sys.argv[1:]):
 t=socket.socket(); t.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); t.bind(("0.0.0.0",p)); t.listen(64); q.register(t,1,0)
 u=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); u.bind(("0.0.0.0",p)); q.register(u,1,1)
print("READY",flush=True)
while True:
 for k,_ in q.select(1):
  if k.data==0:
   c,_=k.fileobj.accept(); threading.Thread(target=handle,args=(c,),daemon=True).start()
  else:
   d,a=k.fileobj.recvfrom(65535); k.fileobj.sendto(b"ack",a)
"""


TCP = r"""import json,socket,sys,time
src,sport,dst,dport=sys.argv[1],int(sys.argv[2]),sys.argv[3],int(sys.argv[4])
attempts=[]; s=None
for attempt in range(1,4):
 candidate=socket.socket(); candidate.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1); candidate.settimeout(5)
 try:
  candidate.bind((src,sport)); candidate.connect((dst,dport)); s=candidate; attempts.append({"attempt":attempt,"result":"connected"}); break
 except OSError as exc:
  attempts.append({"attempt":attempt,"result":"failed","error":type(exc).__name__+": "+str(exc)}); candidate.close()
if s is None:
 print(json.dumps({"connection_attempts":attempts,"connected":False}),flush=True); raise SystemExit(2)
print(json.dumps({"connection_attempts":attempts,"connected":True}),flush=True)
if sys.stdin.readline().strip()!="GO": raise SystemExit(3)
end=time.monotonic()+12; n=0
while time.monotonic()<end:
 s.sendall(b"x"*128); n+=1
 try:s.recv(3)
 except socket.timeout:pass
 time.sleep(.04)
s.close(); print(n)
"""


UDP = r"""import socket,sys,time
a,b,c,d=sys.argv[1],int(sys.argv[2]),sys.argv[3],int(sys.argv[4])
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.bind((a,b)); s.settimeout(.3); end=time.monotonic()+12; n=0
while time.monotonic()<end:
 s.sendto(b"x"*128,(c,d)); n+=1
 try:s.recvfrom(4096)
 except socket.timeout:pass
 time.sleep(.04)
s.close(); print(n)
"""


def cmd(a):
    try:
        p = subprocess.run(
            a,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=15
        )
        return {
            "argv": a,
            "returncode": p.returncode,
            "stdout": p.stdout,
            "stderr": p.stderr
        }
    except Exception as e:
        return {
            "argv": a,
            "returncode": None,
            "stdout": "",
            "stderr": str(e)
        }


# Keep a separate background reader for each subprocess pipe.
# This avoids select.select() on Windows subprocess pipes and
# preserves additional lines that have already been read.
_PIPE_READERS = {}


def read_line_timeout(stream, timeout):
    if stream not in _PIPE_READERS:
        lines = queue.Queue()
        _PIPE_READERS[stream] = lines

        def read_lines():
            while True:
                line = stream.readline()

                if not line:
                    lines.put(None)
                    return

                if isinstance(line, bytes):
                    line = line.decode("utf-8", errors="replace")

                lines.put(line.rstrip("\r\n"))

        threading.Thread(
            target=read_lines,
            daemon=True
        ).start()

    try:
        line = _PIPE_READERS[stream].get(timeout=timeout)
    except queue.Empty:
        raise TimeoutError(
            "timed out waiting for child readiness"
        )

    if line is None:
        raise RuntimeError("child exited before readiness")

    return line


def check_mode():
    found = []

    for x in Path("/proc").iterdir():
        if x.name.isdigit():
            try:
                cmdline = (x / "cmdline").read_bytes()

                if (
                    b"ryu-manager" in cmdline
                    and b"controller/emergency_controller.py" in cmdline
                ):
                    env = dict(
                        y.decode(errors="replace").split("=", 1)
                        for y in (x / "environ").read_bytes().split(b"\0")
                        if b"=" in y
                    )
                    found.append(
                        (
                            int(x.name),
                            env.get("SDN_ROUTING_ALGORITHM", "")
                        )
                    )
            except (OSError, PermissionError):
                pass

    if len(found) != 1 or found[0][1].lower() != "ecmp":
        raise RuntimeError(
            "expected one ECMP controller: " + repr(found)
        )

    return {
        "pid": found[0][0],
        "algorithm": found[0][1]
    }


def flows_for(text, f):
    rows = []

    for line in text.splitlines():
        if " actions=" not in line:
            continue

        left, actions = line.split(" actions=", 1)
        d = {}
        flags = set()

        for token in left.split(","):
            for p in token.strip().split():
                if "=" in p:
                    k, v = p.split("=", 1)
                    d[k.strip()] = v.strip()
                elif p:
                    flags.add(p)

        proto = (
            "tcp" if "tcp" in flags or "tcp_src" in d
            else "udp" if "udp" in flags or "udp_src" in d
            else ""
        )

        vals = (
            d.get("ipv4_src", d.get("nw_src", "")),
            d.get("ipv4_dst", d.get("nw_dst", "")),
            proto,
            d.get("tcp_src", d.get("udp_src", d.get("tp_src", ""))),
            d.get("tcp_dst", d.get("udp_dst", d.get("tp_dst", "")))
        )

        if vals != (
            f["src"],
            f["dst"],
            f["proto"],
            str(f["sport"]),
            str(f["dport"])
        ):
            continue

        m = re.search(r"(?:^|,)output:(\d+)(?:,|$)", actions)

        rows.append({
            "priority": int(d.get("priority", "0"), 0),
            "packets": int(d.get("n_packets", "0"), 0),
            "output": int(m.group(1)) if m else None,
            "raw": line
        })

    return rows


def dump(net, out, label):
    d = {}

    for s in sorted(net.switches, key=lambda x: x.name):
        r = cmd([
            "ovs-ofctl",
            "-O",
            "OpenFlow13",
            "dump-flows",
            s.name
        ])

        d[s.name] = r

        (out / (label + "_" + s.name + ".txt")).write_text(
            r["stdout"] or r["stderr"]
        )

    return d


def stop(p):
    if p and p.poll() is None:
        p.terminate()

        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(timeout=3)


def restore_owner(out):
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        return

    uid = int(os.environ.get("SUDO_UID", "1000"))
    gid = int(os.environ.get("SUDO_GID", "1000"))

    for item in [out, *out.rglob("*")]:
        try:
            os.chown(item, uid, gid)
        except OSError:
            pass


def append_flow(row, rows):
    if row not in rows:
        rows.append(row)


def run(net):
    stamp = datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%S.%fZ"
    )

    out = (
        Path.cwd()
        / "evidence"
        / "final_live"
        / (stamp + "_ecmp")
    )
    out.mkdir(parents=True, exist_ok=False)

    res = {
        "status": "FAIL",
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_dir": str(out),
        "flows": [],
        "errors": []
    }

    children = []
    server = None
    failure = None

    try:
        if {h.name for h in net.hosts} != HOSTS or {
            s.name for s in net.switches
        } != SWITCHES:
            raise RuntimeError("unexpected Mininet nodes")

        mode = check_mode()

        with urlopen(
            "http://127.0.0.1:8080/topology/status",
            timeout=5
        ) as r:
            status = json.loads(r.read())

        if (
            status.get("connected_switch_count") != 6
            or status.get("active_directed_links") != 18
        ):
            raise RuntimeError("topology not ready")

        br = cmd(["ovs-vsctl", "list-br"])

        if br["returncode"] or set(
            br["stdout"].splitlines()
        ) != SWITCHES:
            raise RuntimeError(
                "unexpected bridges: " + br["stdout"]
            )

        res["preconditions"] = {
            "controller": mode,
            "topology": status,
            "bridges": br
        }

        ports = list(range(BASE, BASE + COUNT))

        server = net.get("srv2").popen(
            [
                sys.executable,
                "-u",
                "-c",
                SERVER,
                *map(str, ports)
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )

        if read_line_timeout(server.stdout, 5) != "READY":
            raise RuntimeError(
                "receiver readiness marker missing"
            )

        tuples = []

        for proto, base in (("tcp", 43000), ("udp", 44000)):
            for i, p in enumerate(ports):
                tuples.append({
                    "proto": proto,
                    "src": SRC,
                    "dst": DST,
                    "sport": base + i,
                    "dport": p
                })

        res["five_tuples"] = tuples

        res["tcp_connection_policy"] = {
            "setup_concurrency": 1,
            "attempts_per_flow": 3,
            "connect_timeout_seconds": TCP_CONNECT_TIMEOUT
        }

        tcp_children = []

        for f in (x for x in tuples if x["proto"] == "tcp"):
            p = net.get("h2").popen(
                [
                    sys.executable,
                    "-u",
                    "-c",
                    TCP,
                    f["src"],
                    str(f["sport"]),
                    f["dst"],
                    str(f["dport"])
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )

            children.append((f, p))
            tcp_children.append((f, p))

            diagnostic = json.loads(read_line_timeout(p.stdout,TCP_CONNECT_TIMEOUT+3))

            row = {
                "tuple": f,
                "connection_attempts": diagnostic.get(
                    "connection_attempts", []
                ),
                "connected": diagnostic.get("connected", False)
            }

            append_flow(row, res["flows"])

            if not row["connected"]:
                raise RuntimeError(
                    "TCP connection failed after retries for %r: %r"
                    % (f, row["connection_attempts"])
                )

        for f in (x for x in tuples if x["proto"] == "udp"):
            p = net.get("h2").popen(
                [
                    sys.executable,
                    "-u",
                    "-c",
                    UDP,
                    f["src"],
                    str(f["sport"]),
                    f["dst"],
                    str(f["dport"])
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )

            children.append((f, p))

        for _f, p in tcp_children:
            p.stdin.write(b"GO\n")
            p.stdin.flush()
            p.stdin.close()

        time.sleep(2)
        first = dump(net, out, "sample1")

        time.sleep(2)
        second = dump(net, out, "sample2")

        paths = {"tcp": set(), "udp": set()}

        for f, p in children:
            a = flows_for(first["s2"]["stdout"], f)
            b = flows_for(second["s2"]["stdout"], f)

            row = next(
                (
                    item for item in res["flows"]
                    if item["tuple"] == f
                ),
                None
            )

            if row is None:
                row = {"tuple": f}

            row.update({
                "consistent": False,
                "counters_increased": False
            })

            if (
                len(a) != 1
                or len(b) != 1
                or a[0]["priority"] != NORMAL_PRIORITY
                or b[0]["priority"] != NORMAL_PRIORITY
                or a[0]["output"] not in (3, 4)
            ):
                row["error"] = (
                    "missing or ambiguous S2 learned-flow"
                )
                append_flow(row, res["flows"])
                continue

            port = a[0]["output"]

            if b[0]["output"] != port:
                row["error"] = (
                    "S2 output changed for the same five-tuple"
                )
                append_flow(row, res["flows"])
                continue

            if port == 3:
                path, mid, midout = "s2-s4-s6", "s4", 5
            else:
                path, mid, midout = "s2-s5-s6", "s5", 4

            paths[f["proto"]].add(path)

            specs = (
                ("s2", port),
                (mid, midout),
                ("s6", 1)
            )

            snap = {}
            good = True
            inc = True

            for sw, expected in specs:
                x = flows_for(first[sw]["stdout"], f)
                y = flows_for(second[sw]["stdout"], f)

                if len(x) != 1 or len(y) != 1:
                    good = False
                    inc = False
                    snap[sw] = {
                        "sample1": x,
                        "sample2": y
                    }
                    continue

                snap[sw] = {
                    "sample1": x[0],
                    "sample2": y[0],
                    "expected_output": expected
                }

                good = (
                    good
                    and x[0]["priority"] == NORMAL_PRIORITY
                    and y[0]["priority"] == NORMAL_PRIORITY
                    and x[0]["output"] == expected
                    and y[0]["output"] == expected
                )

                inc = inc and (
                    y[0]["packets"] > x[0]["packets"]
                )

            row.update({
                "path": path,
                "per_hop": snap,
                "consistent": good,
                "counters_increased": inc
            })

            if not good:
                row["error"] = (
                    "per-hop route/actions inconsistent"
                )
            elif not inc:
                row["error"] = (
                    "per-hop counters did not increase"
                )

            append_flow(row, res["flows"])

        for f, p in children:
            try:
                o, e = p.communicate(timeout=20)
            except subprocess.TimeoutExpired:
                stop(p)
                o, e = p.communicate()

            row = next(
                x for x in res["flows"]
                if x["tuple"] == f
            )

            row.update({
                "client_returncode": p.returncode,
                "client_output": (
                    o.decode(errors="replace") if o else ""
                ),
                "client_error": (
                    e.decode(errors="replace") if e else ""
                )
            })

            if p.returncode:
                row["error"] = (
                    row.get("error") or "traffic client failed"
                )

        checks = {
            "tcp_diversity": len(paths["tcp"]) == 2,
            "udp_diversity": len(paths["udp"]) == 2,
            "paths_consistent": (
                len(res["flows"]) == 2 * COUNT
                and all(x["consistent"] for x in res["flows"])
            ),
            "counters_increased": (
                len(res["flows"]) == 2 * COUNT
                and all(
                    x["counters_increased"]
                    for x in res["flows"]
                )
            ),
            "client_success": (
                len(res["flows"]) == 2 * COUNT
                and all(
                    x.get("client_returncode") == 0
                    for x in res["flows"]
                )
            ),
            "paths_by_protocol": {
                k: sorted(v) for k, v in paths.items()
            }
        }

        res["checks"] = checks

        res["status"] = (
            "PASS"
            if all(
                checks[k]
                for k in (
                    "tcp_diversity",
                    "udp_diversity",
                    "paths_consistent",
                    "counters_increased",
                    "client_success"
                )
            )
            else "FAIL"
        )

    except Exception as e:
        failure = e
        res["errors"].append(
            type(e).__name__ + ": " + str(e)
        )

    finally:
        for f, p in children:
            stop(p)

        stop(server)

        res["finished_utc"] = (
            datetime.now(timezone.utc).isoformat()
        )

        (out / "ecmp_results.json").write_text(
            json.dumps(res, indent=2, sort_keys=True)
        )

        (out / "report.md").write_text(
            "# Live ECMP validation\n\n"
            "Status: %s\n\nResults: %s\n"
            % (
                res["status"],
                json.dumps(res.get("checks", {}), sort_keys=True)
            )
        )

    restore_owner(out)

    print(
        "ECMP probe %s evidence=%s"
        % (res["status"], out)
    )

    if failure:
        raise failure

    if res["status"] != "PASS":
        raise RuntimeError(
            "ECMP checks failed; see evidence"
        )

    return res


if "net" in globals():
    result = run(net)
