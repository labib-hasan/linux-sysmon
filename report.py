#!/usr/bin/env python3

import os
import sys
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime
import warnings

# ----------------------------
# Paths (user-writable folder)
# ----------------------------
WORK_DIR = os.path.expanduser("~/Desktop/sysmon/logs")
os.makedirs(WORK_DIR, exist_ok=True)

CSV = f"{WORK_DIR}/metrics.csv"
REPORT_HTML = f"{WORK_DIR}/report.html"

IMG_CPU = f"{WORK_DIR}/cpu.png"
IMG_MEM = f"{WORK_DIR}/mem.png"
IMG_NET = f"{WORK_DIR}/net.png"
IMG_DISK = f"{WORK_DIR}/disk.png"
IMG_PACKET = f"{WORK_DIR}/packet.png"

TOP_CPU_FILE = f"{WORK_DIR}/top_cpu.log"   # optional log of top CPU procs
FAILED_LOGIN_FILE = f"{WORK_DIR}/failed_login.log"  # optional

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
# Load CSV
# ----------------------------
if not os.path.exists(CSV):
    print("Metrics CSV missing:", CSV)
    sys.exit(1)

# Define columns matching logger.sh
COLUMNS = [
    "timestamp", "cpu_percent", "mem_percent",
    "total_mem_mb", "free_mem_mb",
    "disk_info", "net_rx_kbps", "net_tx_kbps", "packet_loss"
]

df = pd.read_csv(CSV, names=COLUMNS, header=None)
df = df.fillna(0)

with warnings.catch_warnings():
    warnings.simplefilter("ignore", UserWarning)
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")

# Convert numeric columns
numeric_cols = ["cpu_percent", "mem_percent", "total_mem_mb", "free_mem_mb",
                "net_rx_kbps", "net_tx_kbps", "packet_loss"]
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
# Plot Function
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

# Disk % extracted from disk_info
def parse_disk_percent(x):
    if not isinstance(x, str):
        return 0

    # Case 1: formatted like "/(60%) | /home(45%)"
    if '(' in x and '%' in x:
        try:
            return max(
                int(p.split('(')[1].replace('%)', '').strip())
                for p in x.split('|')
                if '(' in p
            )
        except Exception:
            return 0

    # Case 2: numeric (old / simple format)
    try:
        return int(float(x))
    except Exception:
        return 0

disk_percent = df["disk_info"].apply(parse_disk_percent)

save_plot(df["timestamp"], disk_percent, "Disk Usage (%)", "Disk %", IMG_DISK,
          alert=DISK_ALERT, crit=DISK_CRITICAL)

save_plot(df["timestamp"], df["packet_loss"], "Packet Loss (%)", "% Loss", IMG_PACKET)

# Network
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
# Alerts & Table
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
check_alert("Disk Usage", disk_percent.iloc[-1], DISK_ALERT, DISK_CRITICAL)

if latest["packet_loss"] > PACKET_LOSS_LIMIT:
    alerts.append(f"<div class='critical-box'>CRITICAL – Packet Loss: {latest['packet_loss']}%</div>")

if latest["net_rx_kbps"] > NET_SPIKE or latest["net_tx_kbps"] > NET_SPIKE:
    alerts.append(f"<div class='alert-box'>ALERT – Network spike detected</div>")

# ----------------------------
# Prepare Percentage Table
# ----------------------------
table_html = f"""
<h2>Latest System Percentages</h2>
<table>
<tr><th>Resource</th><th>Usage</th></tr>
<tr><td>CPU</td><td>{latest['cpu_percent']}%</td></tr>
<tr><td>Memory</td><td>{latest['mem_percent']}%</td></tr>
<tr><td>Disk</td><td>{disk_percent.iloc[-1]}%</td></tr>
<tr><td>Network RX</td><td>{round(latest['net_rx_kbps']/1000,2)} Mbps</td></tr>
<tr><td>Network TX</td><td>{round(latest['net_tx_kbps']/1000,2)} Mbps</td></tr>
<tr><td>Packet Loss</td><td>{latest['packet_loss']}%</td></tr>
</table>
"""

# ----------------------------
# Include Top CPU Processes if available
# ----------------------------
top_cpu_html = ""
if os.path.exists(TOP_CPU_FILE):
    with open(TOP_CPU_FILE) as f:
        lines = f.read().strip()
        if lines:
            top_cpu_html = "<h2>Top CPU Processes</h2><pre>" + lines + "</pre>"

# ----------------------------
# Failed login summary if available
# ----------------------------
failed_html = ""
if os.path.exists(FAILED_LOGIN_FILE):
    with open(FAILED_LOGIN_FILE) as f:
        lines = f.read().strip()
        if lines:
            failed_html = "<h2>Recent Failed Logins</h2><pre>" + lines + "</pre>"

# ----------------------------
# Generate HTML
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
pre {{
    background: #eee; padding: 10px; border: 1px solid #ccc;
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
html += top_cpu_html
html += failed_html

html += f"""
<h2>CPU Usage</h2><img src="cpu.png">
<h2>Memory Usage</h2><img src="mem.png">
<h2>Network Usage</h2><img src="net.png">
<h2>Disk Usage</h2><img src="disk.png">
<h2>Packet Loss (%)</h2><img src="packet.png">

</body>
</html>
"""

with open(REPORT_HTML, "w") as f:
    f.write(html)

print("Report generated:", REPORT_HTML)
