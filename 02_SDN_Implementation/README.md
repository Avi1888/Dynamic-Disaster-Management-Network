# SDN Implementation: Dynamic Disaster Management Network

This folder contains Member 2's isolated SDN demonstration: a Ryu OpenFlow 1.3
controller, one Open vSwitch, and three Mininet hosts. The repository guide at
the root contains only the project title, so this README documents this
implementation's assumptions and run procedure.

## What the demonstration does

| Host | Address | Switch port |
| --- | --- | ---: |
| Hospital | `10.0.0.1/24` | 1 |
| Rescue | `10.0.0.2/24` | 2 |
| Public | `10.0.0.3/24` | 3 |

The controller installs static IPv4 forwarding rules at priority **100** and
an ARP flood rule at priority **10**. When emergency mode is ON, rescue UDP
traffic to hospital UDP destination port **5001** gets a more specific rule at
priority **300**. That is an OpenFlow rule-selection demonstration. It does
**not** reserve bandwidth, guarantee lower latency, or guarantee delivery.

## Compatibility and platform

- The controller uses Ryu 4.34 and OpenFlow 1.3; the Mininet switch is
  configured for OpenFlow13.
- The verified project environment is Ubuntu 26.04.1 under WSL2, Python
  3.9.25 in Conda environment `sdn-ryu`, Ryu 4.34, Mininet 2.3.0, and Open
  vSwitch 3.7.1.
- Mininet and Open vSwitch run inside Ubuntu/WSL2 or another Linux environment.
  Windows PowerShell and Windows Python cannot run Mininet's Linux namespaces.
- These instructions use the existing Conda environment and do not create or
  activate a `.venv`.

## Installation

Mininet and Open vSwitch are Linux system packages. For a new Ubuntu setup,
install them with:

```bash
sudo apt update
sudo apt install -y mininet openvswitch-switch iperf
sudo systemctl enable --now openvswitch-switch
```

Create an isolated Conda environment for the controller and install the pinned
Python dependency. First change to this folder; replace the placeholder with
the location where you checked out the project:

```bash
cd /path/to/Dynamic-Disaster-Management-Network/02_SDN_Implementation
conda create --name sdn-ryu python=3.9 -y
conda activate sdn-ryu
python -m pip install -r requirements.txt
python --version
ryu-manager --version
```

Expected controller versions in the verified environment are Python 3.9.25
and Ryu 4.34. The topology launcher uses the system Python where Mininet is
installed; the controller and REST helper use the active Conda environment.

### Current WSL2 machine-specific paths

The following paths apply to the current Windows checkout and Conda install.
They are examples for this machine; use your own project and Conda paths on
another computer. In each Ubuntu terminal, set the working directory:

```bash
cd /mnt/c/Users/Mahati/Dynamic-Disaster-Management-Network/02_SDN_Implementation
```

In controller/helper terminals, if Conda is not initialized automatically,
load this machine's Conda shell setup before running `conda activate`:

```bash
source /home/mahati/miniconda3/etc/profile.d/conda.sh
```

## Setup and execution

Use separate Ubuntu terminals, with the working directory set to
`02_SDN_Implementation` (the portable location depends on where you checked
out the project; the current WSL2 path is shown above).

**Terminal 1 — controller**

```bash
conda activate sdn-ryu
python --version
ryu-manager --version
bash scripts/start_controller.sh
```

Leave this terminal running. The REST API listens at `127.0.0.1:8080`. After
the topology starts, the Ryu log should report the switch connected using
OpenFlow 1.3. Do not start a second controller on these ports.

**Terminal 2 — topology**

```bash
bash scripts/run_topology.sh
```

This invokes `sudo` because Mininet creates network namespaces and configures
Open vSwitch. Enter your Ubuntu sudo password if prompted. Keep this terminal
open at the `mininet>` prompt. Do not run a second topology while this one is
active.

After changing controller code, stop the topology with `exit` and stop the
controller with Ctrl+C. Restart Terminal 1 first, then Terminal 2, so Ryu is
listening before the switch starts.

## Testing

### Ping connectivity

At the `mininet>` prompt, run:

```text
pingall
```

Expected result after address resolution: `0% dropped` (six directed
host-to-host pings). Run `pingall` before launching a background iperf server.
If Mininet reports `fping: command not found` or cannot parse ping output, use
these six direct checks instead; each should report `0% packet loss`:

```text
hospital ping -c 2 -W 1 10.0.0.2
hospital ping -c 2 -W 1 10.0.0.3
rescue ping -c 2 -W 1 10.0.0.1
rescue ping -c 2 -W 1 10.0.0.3
public ping -c 2 -W 1 10.0.0.1
public ping -c 2 -W 1 10.0.0.2
```

### Emergency ON/OFF mode and flow-table verification

In terminal 3, use the same working directory and Conda environment as
Terminal 1. On this WSL2 machine, the activation commands are listed in
“Current WSL2 machine-specific paths” above.

```bash
conda activate sdn-ryu
python3 scripts/set_emergency_mode.py status
python3 scripts/set_emergency_mode.py on
sudo ovs-ofctl -O OpenFlow13 dump-flows s1
```

Expected helper output is `Emergency mode: OFF`, then
`Emergency mode: ON`. The ON response is returned only after Ryu receives an
OpenFlow barrier reply for the switch; a switch-side FlowMod error or missing
switch acknowledgement is returned as an error instead of being reported as
success.

In the ON flow dump, confirm there is an entry with `priority=300`, IPv4 source
`10.0.0.2`, IPv4 destination `10.0.0.1`, UDP destination port `5001`, and
`actions=output:1`. Open vSwitch may print the fields in a different order or
use labels such as `nw_src`, `nw_dst`, and `tp_dst`. Also confirm the six normal
host-to-host IPv4 entries at priority 100 and the ARP entry at priority 10 are
still present.

Now disable emergency mode and inspect the table again:

```bash
python3 scripts/set_emergency_mode.py off
sudo ovs-ofctl -O OpenFlow13 dump-flows s1
```

Expected helper output is `Emergency mode: OFF`. The priority 300 cookie-tagged
rule should be gone, while all six priority 100 normal IPv4 rules and the
priority 10 ARP rule remain. The delete operation is scoped to the emergency
rule's cookie.

To send a packet that matches the emergency rule while it is ON, use the
Mininet prompt in terminal 2:

```text
hospital iperf -s -u -p 5001 &
rescue iperf -c 10.0.0.1 -u -p 5001 -t 3
```

Then dump flows again from terminal 3. The emergency flow's packet counter
should increase. Stop the background server before running `pingall` again:

```text
hospital pkill -x iperf
```

This demonstrates classification and OpenFlow rule priority; it does not
establish bandwidth reservation or lower latency.

`-O OpenFlow13` is important when querying an OpenFlow 1.3 switch. Run the
`ovs-ofctl` commands in a WSL Linux shell, not at the Mininet prompt.

## Verification record

Live checks actually run in the stated WSL2 environment during this session:

- Python 3.9.25 and Ryu 4.34 were queried from the active `sdn-ryu` Conda
  environment. The running controller's REST status initially returned OFF.
- Ubuntu 26.04.1 and Open vSwitch 3.7.1 were confirmed. OVS showed `s1`
  configured for OpenFlow13 and connected to `tcp:127.0.0.1:6653`.
- Initial `pingall` returned `0% dropped` (6/6 received).
- Emergency ON returned after the barrier acknowledgement and installed
  cookie `0xd15a57e`, priority 300, UDP, source `10.0.0.2`, destination
  `10.0.0.1`, destination port 5001, output port 1.
- iperf 2.2.1 sent rescue-to-hospital UDP traffic; the emergency rule counter
  increased to 270 packets and 408240 bytes.
- Emergency OFF removed the priority 300 entry. All six priority 100 IPv4
  entries and the priority 10 ARP entry remained. Six direct pings afterwards
  each reported 0% packet loss.
- A later `pingall` after the UDP test did not produce a reliable result:
  background iperf output interfered with ping parsing and Mininet reported
  `fping: command not found`. Stop the server and use the direct-ping fallback
  above for a clean post-traffic connectivity check.

## Evidence collection

Capture real evidence from the Linux VM after running the demo; do not fill in
screenshots or logs with expected output. Suggested files to save in a local
evidence directory (not required by the source code):

1. Screenshot of the Ryu terminal showing switch connection and protocol.
2. Screenshot of `pingall` showing the actual packet loss result.
3. Terminal capture of the ON/status/OFF helper responses.
4. `sudo ovs-ofctl -O OpenFlow13 dump-flows s1` output with emergency ON and
   again with it OFF.
5. Optional: client/server output for the UDP port 5001 example.

For text logs, redirect commands to files, for example:

```bash
sudo ovs-ofctl -O OpenFlow13 dump-flows s1 | tee flows-emergency-on.txt
```

Include the OS, Mininet, Open vSwitch, and Ryu versions with any submitted
evidence. The expected outputs above are guidance only; they are not reported
test results.

## Troubleshooting

- **Controller helper cannot connect:** check that terminal 1 is running and
  that local ports 6653 (OpenFlow) and 8080 (REST) are available.
- **Switch does not connect:** confirm the topology's controller address is
  `127.0.0.1:6653`, OVS is running, and both sides use OpenFlow 1.3.
- **No emergency flow appears:** first run `python3 scripts/set_emergency_mode.py on`,
  and inspect the helper's error response and Ryu terminal for a FlowMod error
  or barrier timeout. Confirm the dump uses `-O OpenFlow13` and runs in WSL.
- **Ping fails:** verify the three switch links/ports, controller connection,
  OVS service, and host addresses. The topology must run with root privileges.
- **`ovs-ofctl` reports a version mismatch:** include `-O OpenFlow13` exactly
  as shown.
- **Conda command is unavailable:** source
  `/home/mahati/miniconda3/etc/profile.d/conda.sh`, then run
  `conda activate sdn-ryu`.

## Project files

- `controller/emergency_controller.py` — OpenFlow 1.3 app and emergency API.
- `topology/disaster_topology.py` — three hosts, one OVS, fixed switch ports.
- `scripts/start_controller.sh` — controller launcher.
- `scripts/run_topology.sh` — privileged topology launcher.
- `scripts/set_emergency_mode.py` — emergency mode control/status helper.
- `requirements.txt` — pinned Ryu dependency.

## References

- [Ryu 4.34 OpenFlow 1.3 reference](https://ryu.readthedocs.io/en/stable/ofproto_v1_3_ref.html)
- [Ryu OpenFlow 1.3 example switch](https://github.com/faucetsdn/ryu/blob/master/ryu/app/example_switch_13.py)
- [Mininet download and installation guide](https://mininet.org/download/)
- [Mininet walkthrough](https://mininet.org/walkthrough/)
