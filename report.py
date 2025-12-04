#!/usr/bin/env python3

import os
import sys
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime
import warnings

# ----------------------------
# Paths
# ----------------------------
CSV = "/var/log/sysmon/metrics.csv"
REPORT_HTML = "/var/log/sysmon/report.html"

IMG_CPU = "/var/log/sysmon/cpu.png"
IMG_MEM = "/var/log/sysmon/mem.png"
IMG_NET = "/var/log/sysmon/net.png"
IMG_DISK = "/var/log/sysmon/disk.png"
IMG_PACKET = "/var/log/sysmon/packet.png"

# ----------------------------
# Thresholds
# ----------------------------
CPU_ALERT = 80
CPU_CRITICAL = 90

MEM_ALERT = 75
MEM_CRITICAL = 90

DISK_ALERT = 80
DISK_CRITICAL = 90

NET_SPIKE = 100_000  # kbps (100 Mbps)
PACKET_LOSS_LIMIT = 10  # %

# ----------------------------
# CSV Columns
# ----------------------------
COLUMNS = [
    "timestamp", "cpu_percent", "mem_percent",
    "net_rx_kbps", "net_tx_kbps",
    "disk_percent", "packet_loss_rx", "packet_loss_tx"
]

# ----------------------------
# Load CSV
# ----------------------------
if not os.path.exists(CSV):
    print("Metrics CSV missing:", CSV)
    sys.exit(1)

df = pd.read_csv(CSV, names=COLUMNS, header=None)
df = df.fillna(0)

# Suppress timestamp parsing warning
with warnings.catch_warnings():
    warnings.simplefilter("ignore", UserWarning)
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")

# Convert numeric columns
numeric_cols = [
    "cpu_percent", "mem_percent",
    "net_rx_kbps", "net_tx_kbps",
    "disk_percent", "packet_loss_rx", "packet_loss_tx"
]
for col in numeric_cols:
    df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

# Convert KB/s → kbps
df["net_rx_kbps"] *= 8
df["net_tx_kbps"] *= 8

# ----------------------------
# Helper: Scale Network
# ----------------------------
def scale_net(values):
    max_val = max(values)
    if max_val < 1_000:
        return values, "kbps"
    elif max_val < 1_000_000:
        return values / 1000, "Mbps"
    else:
        return values / 1_000_000, "Gbps"

# ----------------------------
# Plot Function with Alert/Critical
# ----------------------------
def save_plot(x, y, title, ylabel, out, alert=None, crit=None):
    plt.figure(figsize=(10,4))
    plt.plot(x, y, linewidth=2)
    if alert is not None:
        plt.axhline(alert, color="orange", linestyle="--", linewidth=1.5, label="Alert")
    if crit is not None:
        plt.axhline(crit, color="red", linestyle="--", linewidth=1.5, label="Critical")
    plt.title(title)
    plt.xlabel("Time")
    plt.ylabel(ylabel)
    plt.grid(True)
    plt.legend()
    plt.tight_layout()
    plt.savefig(out)
    plt.close()

# ----------------------------
# Generate Graphs
# ----------------------------
save_plot(df["timestamp"], df["cpu_percent"], "CPU Usage (%)", "CPU %", IMG_CPU,
          alert=CPU_ALERT, crit=CPU_CRITICAL)

save_plot(df["timestamp"], df["mem_percent"], "Memory Usage (%)", "Memory %", IMG_MEM,
          alert=MEM_ALERT, crit=MEM_CRITICAL)

save_plot(df["timestamp"], df["disk_percent"], "Disk Usage (%)", "Disk %", IMG_DISK,
          alert=DISK_ALERT, crit=DISK_CRITICAL)

save_plot(df["timestamp"], df["packet_loss_rx"], "Packet Loss RX (%)", "% Loss", IMG_PACKET)

# Network combined
rx_scaled, unit = scale_net(df["net_rx_kbps"])
tx_scaled, unit2 = scale_net(df["net_tx_kbps"])
unit = unit if unit == unit2 else "units"

plt.figure(figsize=(10,4))
plt.plot(df["timestamp"], rx_scaled, label="RX", linewidth=2)
plt.plot(df["timestamp"], tx_scaled, label="TX", linewidth=2)
plt.axhline(NET_SPIKE/1000, color="red", linestyle="--", linewidth=1.5, label="Spike Threshold")
plt.title("Network Usage")
plt.xlabel("Time")
plt.ylabel(f"Bandwidth ({unit})")
plt.grid(True)
plt.legend()
plt.tight_layout()
plt.savefig(IMG_NET)
plt.close()

# ----------------------------
# Generate Alerts and Percentage Table
# ----------------------------
latest = df.iloc[-1]
alerts = []

def check_alert(name, value, alert, critical, unit="%"):
    if value >= critical:
        alerts.append(f"<div class='critical-box'>CRITICAL – {name}: {value}{unit}</div>")
    elif value >= alert:
        alerts.append(f"<div class='alert-box'>ALERT – {name}: {value}{unit}</div>")

check_alert("CPU Usage", latest["cpu_percent"], CPU_ALERT, CPU_CRITICAL)
check_alert("Memory Usage", latest["mem_percent"], MEM_ALERT, MEM_CRITICAL)
check_alert("Disk Usage", latest["disk_percent"], DISK_ALERT, DISK_CRITICAL)

if latest["packet_loss_rx"] > PACKET_LOSS_LIMIT:
    alerts.append(f"<div class='critical-box'>CRITICAL – Packet Loss RX: {latest['packet_loss_rx']}%</div>")
if latest["packet_loss_tx"] > PACKET_LOSS_LIMIT:
    alerts.append(f"<div class='critical-box'>CRITICAL – Packet Loss TX: {latest['packet_loss_tx']}%</div>")

if latest["net_rx_kbps"] > NET_SPIKE or latest["net_tx_kbps"] > NET_SPIKE:
    alerts.append(f"<div class='alert-box'>ALERT – Network spike detected</div>")

# Prepare Percentage Table
table_html = f"""
<h2>Latest System Percentages</h2>
<table>
<tr><th>Resource</th><th>Usage</th></tr>
<tr><td>CPU</td><td>{latest['cpu_percent']}%</td></tr>
<tr><td>Memory</td><td>{latest['mem_percent']}%</td></tr>
<tr><td>Disk</td><td>{latest['disk_percent']}%</td></tr>
<tr><td>Network RX</td><td>{round(latest['net_rx_kbps']/1000,2)} Mbps</td></tr>
<tr><td>Network TX</td><td>{round(latest['net_tx_kbps']/1000,2)} Mbps</td></tr>
<tr><td>Packet Loss RX</td><td>{latest['packet_loss_rx']}%</td></tr>
<tr><td>Packet Loss TX</td><td>{latest['packet_loss_tx']}%</td></tr>
</table>
"""

# ----------------------------
# Generate HTML Report
# ----------------------------
html = f"""
<html>
<head>
<title>System Monitoring Report</title>
<style>
body {{ font-family: Arial; margin: 20px; }}
h2 {{ color: #333; }}
table, th, td {{ border: 1px solid #444; border-collapse: collapse; padding: 8px; }}
th {{ background: #ddd; }}
.alert-box {{
    border: 2px solid orange;
    padding: 10px;
    background: #fff3cd;
}}
.critical-box {{
    border: 2px solid red;
    padding: 10px;
    background: #f8d7da;
}}
img {{
    border: 2px solid #444;
    margin-bottom: 20px;
}}
</style>
</head>
<body>

<h1>System Monitoring Report</h1>
<p>Generated: {datetime.now()}</p>

<h2>Alerts</h2>
"""

if alerts:
    html += "".join(alerts)
else:
    html += "<p>No alerts. System stable.</p>"

html += table_html

html += f"""
<h2>CPU Usage</h2>
<img src="cpu.png">

<h2>Memory Usage</h2>
<img src="mem.png">

<h2>Network Usage</h2>
<img src="net.png">

<h2>Disk Usage</h2>
<img src="disk.png">

<h2>Packet Loss (%)</h2>
<img src="packet.png">

</body>
</html>
"""

with open(REPORT_HTML, "w") as f:
    f.write(html)

print("Report generated:", REPORT_HTML)
