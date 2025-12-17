#!/usr/bin/env bash
# ~/Desktop/sysmon/logger.sh
# Logger for SysMon - writes CSV to user-writable folder

# -----------------------------
# Paths
# -----------------------------
WORK_DIR="$HOME/Desktop/sysmon/logs"
mkdir -p "$WORK_DIR"
METRICS_CSV="$WORK_DIR/metrics.csv"

# -----------------------------
# Variables from monitor.sh
# $1 = cpu_used
# $2 = mem_percent
# $3 = total_mem_mb
# $4 = free_mem_mb
# $5 = disk_info
# $6 = net_rx_kbps
# $7 = net_tx_kbps
# $8 = packet_loss_percent
# -----------------------------
timestamp=$(date +"%F %T")
cpu="$1"
mem_percent="$2"
total_mem_mb="$3"
free_mem_mb="$4"
disk_info="$5"
net_rx_kbps="$6"
net_tx_kbps="$7"
packet_loss="$8"

# Get max disk percentage
disk_max=$(echo "$disk_info" | tr '|' '\n' | awk -F: '{gsub("%","",$2); print $2}' | sort -nr | head -n1)
disk_max=${disk_max:-0}

# Create CSV if missing
if [ ! -f "$METRICS_CSV" ]; then
  echo "timestamp,cpu_percent,mem_percent,total_mem_mb,free_mem_mb,disk_max_percent,net_rx_kbps,net_tx_kbps,packet_loss_percent" > "$METRICS_CSV"
fi

# Append metrics line
echo "$timestamp,$cpu,$mem_percent,$total_mem_mb,$free_mem_mb,$disk_max,$net_rx_kbps,$net_tx_kbps,$packet_loss" >> "$METRICS_CSV"
