#!/usr/bin/env bash
# /opt/sysmon/logger.sh
# Write a CSV line for metrics

source /opt/sysmon/config.cfg
source /opt/sysmon/utils.sh


# expects globals from monitor: LOG_DIR, METRICS_CSV
# CSV format:
# timestamp,cpu_percent,mem_used_percent,total_mem_mb,free_mem_mb,disk_info,net_rx_kbps,net_tx_kbps

timestamp=$(date +"%F %T")
cpu="$1"
mem_percent="$2"
total_mem_mb="$3"
free_mem_mb="$4"
disk_info="$5"
net_rx_kbps="$6"
net_tx_kbps="$7"

ensure_log_dir 2>/dev/null

if [ ! -f "$METRICS_CSV" ]; then
  echo "timestamp,cpu_percent,mem_percent,total_mem_mb,free_mem_mb,disk_info,net_rx_kbps,net_tx_kbps" > "$METRICS_CSV"
fi

echo "$timestamp,$cpu,$mem_percent,$total_mem_mb,$free_mem_mb,\"$disk_info\",$net_rx_kbps,$net_tx_kbps" >> "$METRICS_CSV"
