# PCAP Transfer and Analysis

The provided practice PCAP and CSV are available now. The procedure below describes how to analyze a future project capture after it is produced in the coordinated Linux session. Project capture and WSL commands are untested here because WSL and the project SDN implementation directory are unavailable.

## Locate and open a Linux capture

In Linux, confirm the exact PCAP path and file size:

```sh
ls -lh '<capture-file>.pcap'
wslpath -w '<capture-file>.pcap'
```

`wslpath` applies only in a WSL environment. Use the returned Windows path to manually open the saved file in Wireshark (**File → Open**). Opening an existing PCAP does not require live capture permissions.

## Verify and export with Windows TShark

Windows TShark 4.6.9 is installed at `C:\Program Files\Wireshark\tshark.exe`. In PowerShell, set actual paths and inspect the packet count:

```powershell
$capture = '<actual-capture-file.pcap>'
$tshark = 'C:\Program Files\Wireshark\tshark.exe'
& $tshark -r $capture -T fields -e frame.number | Measure-Object -Line
```

Export the required packet fields. The project file is one record per frame; blanks in TCP/UDP columns are expected for other protocols. Add columns only when the corresponding field is confirmed relevant:

```powershell
$csv = '<actual-output.csv>'
& $tshark -r $capture -T fields -E header=y -E separator=, -E quote=d `
  -e frame.number -e frame.time -e ip.src -e ip.dst -e _ws.col.protocol `
  -e tcp.srcport -e udp.srcport -e tcp.dstport -e udp.dstport `
  -e ip.dsfield.dscp -e frame.len -e icmp.type -e icmp.code |
  Set-Content -LiteralPath $csv -Encoding utf8
Import-Csv -LiteralPath $csv | Format-Table -AutoSize
```

For the supplied practice file, the existing `../06_Observation_Templates/Practice_Packet_Analysis.csv` already has 3 rows and 12 columns. Its contents were checked against TShark; no re-export was needed.

## Offline display filters

Use `-Y '<display-filter>'` with TShark for offline filtering. Filter expressions are the same Wireshark display-filter syntax. A zero-row result means the filter matched no packets in that file, not that the filter failed. Start with the project's [filter reference](../02_Filter_Reference/Wireshark_Filters.md), and report observed fields only.
