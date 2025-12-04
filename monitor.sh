#!/usr/bin/env bash
# /opt/sysmon/monitor.sh
# Main system monitoring script

set -euo pipefail

# Load config
source /opt/sysmon/config.cfg
source /opt/sysmon/utils.sh

# ensure logs
ensure_log_dir

# track previous bytes for network bandwidth calculation
declare -A prev_bytes
get_iface_bytes() {
  local iface=$1
  local rx=$(cat /sys/class/net/"$iface"/statistics/rx_bytes 2>/dev/null || echo 0)
  local tx=$(cat /sys/class/net/"$iface"/statistics/tx_bytes 2>/dev/null || echo 0)
  echo "$rx $tx"
}

# pick first non-loopback, UP interface for bandwidth measurement
get_primary_iface() {
  ip -o link show up | awk -F': ' '$2!="lo"{print $2; exit}'
}

PRIMARY_IFACE=$(get_primary_iface)
[ -z "$PRIMARY_IFACE" ] && PRIMARY_IFACE="lo"

# init previous bytes
read -r r b <<< "$(get_iface_bytes "$PRIMARY_IFACE")"
prev_bytes["rx"]=$r
prev_bytes["tx"]=$b

# start loop
log_info "Starting sysmon (interval=${INTERVAL}s) on iface ${PRIMARY_IFACE}"
while true; do
  # Timestamp
  ts=$(date +"%F %T")

  # CPU: use top in batch mode to get overall cpu usage
  # get %idle from top and calculate used = 100 - idle
  cpu_idle=$(top -bn2 | grep "Cpu(s)" | tail -n1 | awk -F',' '{for(i=1;i<=NF;i++){if($i ~ /id/){print $i}}}' | awk '{print $1}' | tr -d '%id ')
  cpu_used=$(awk -v idle="$cpu_idle" 'BEGIN{printf("%.1f", 100 - idle)}')

  # Memory: percent used
  # free -m to extract used and total
  read -r total used free shared buff cache available <<< "$(free -m | awk 'NR==2{print $2,$3,$4,$5,$6,$7,$7}')"
  mem_percent=$(awk -v t="$total" -v a="$available" 'BEGIN{if(t>0) printf("%.1f", (t - a)/t*100); else print 0}')

  # Disk: check all non-virtual mountpoints; gather partitions over threshold
  disk_info=$(df --output=target,pcent,size,avail | awk 'NR>1{print $1":"$2":"$3":"$4}' | paste -sd " | " -)
  # detect partitions exceeding thresholds
  disk_alerts=""
  while IFS= read -r line; do
    mt=$(echo "$line" | cut -d: -f1)
    pct=$(echo "$line" | cut -d: -f2 | tr -d '%')
    if [ "$pct" -ge "$DISK_ALERT" ]; then
      disk_alerts="${disk_alerts}${mt}(${pct}%) "
    fi
  done < <(df --output=target,pcent | awk 'NR>1{print $1":"$2}')

  # Network: calc kbps using /sys/class/net
  read -r cur_rx cur_tx <<< "$(get_iface_bytes "$PRIMARY_IFACE")"
  prev_rx=${prev_bytes["rx"]}
  prev_tx=${prev_bytes["tx"]}
  rx_diff=$((cur_rx - prev_rx))
  tx_diff=$((cur_tx - prev_tx))
  # convert to kbps: bytes -> kilobits per second (over interval)
  net_rx_kbps=$(awk -v b="$rx_diff" -v t="$INTERVAL" 'BEGIN{printf("%.1f", (b*8/1024)/t)}')
  net_tx_kbps=$(awk -v b="$tx_diff" -v t="$INTERVAL" 'BEGIN{printf("%.1f", (b*8/1024)/t)}')

  prev_bytes["rx"]=$cur_rx
  prev_bytes["tx"]=$cur_tx

  # Basic packet loss check (ping 1.1.1.1 or 8.8.8.8) - 4 packets
  pkt_loss=$(ping -c 4 -w 6 1.1.1.1 >/tmp/ping_sysmon.$$ 2>/dev/null || true)
  loss_percent=$(awk -F'% packet loss' '/packet loss/{print $1}' /tmp/ping_sysmon.$$ 2>/dev/null | awk -F',' '{print $NF}' | tr -d ' ' || echo 0)
  # if parsing fails, set to 0
  loss_percent=${loss_percent:-0}
  rm -f /tmp/ping_sysmon.$$

  # Alerts logic
  # CPU
  cpu_int=$(printf "%.0f" "$cpu_used")
  if [ "$cpu_int" -ge "$CPU_CRITICAL" ]; then
    log_critical "CPU critical: ${cpu_used}%"
  elif [ "$cpu_int" -ge "$CPU_ALERT" ]; then
    log_warn "CPU high: ${cpu_used}%"
  fi

  # Memory
  mem_int=$(printf "%.0f" "$mem_percent")
  if [ "$mem_int" -ge "$RAM_CRITICAL" ]; then
    log_critical "Memory critical: ${mem_percent}% used (total ${total}MB)"
  elif [ "$mem_int" -ge "$RAM_ALERT" ]; then
    log_warn "Memory high: ${mem_percent}% used (total ${total}MB)"
  fi

  # Disk
  if [ -n "$disk_alerts" ]; then
    # decide critical vs alert by scanning percentages
    while IFS= read -r line; do
      mt=$(echo "$line" | cut -d: -f1)
      pct=$(echo "$line" | cut -d: -f2 | tr -d '%')
      if [ "$pct" -ge "$DISK_CRITICAL" ]; then
        log_critical "Disk critical on ${mt}: ${pct}% used"
      elif [ "$pct" -ge "$DISK_ALERT" ]; then
        log_warn "Disk high on ${mt}: ${pct}% used"
      fi
    done < <(df -P --output=target,pcent | awk 'NR>1{print $1":"$2}')
  fi

  # Network alerts
  net_mbps=$(awk -v k="$net_rx_kbps" 'BEGIN{printf("%.1f", k/1024)}') # rx in Mbps approx
  if (( $(echo "$net_mbps > $NET_BW_SPIKE_MBPS" | bc -l) )); then
    log_warn "Network bandwidth spike detected: ${net_mbps} Mbps rx"
  fi
  loss_int=$(printf "%.0f" "$loss_percent")
  if [ "$loss_int" -ge "$NET_PKT_LOSS_PERCENT" ]; then
    log_warn "Packet loss high: ${loss_percent}%"
  fi

  # Write metrics to CSV (call logger)
  /opt/sysmon/logger.sh "$cpu_used" "$mem_percent" "$total" "$free" "$disk_info" "$net_rx_kbps" "$net_tx_kbps"

  # Short live display (if running in foreground)
  echo "$(timestamp) CPU:${cpu_used}% MEM:${mem_percent}% DiskAlerts:${disk_alerts:-none} RX:${net_rx_kbps}kb/s TX:${net_tx_kbps}kb/s"

  sleep "$INTERVAL"
done

