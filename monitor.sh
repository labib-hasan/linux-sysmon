#!/usr/bin/env bash
# ~/Desktop/sysmon/monitor.sh
# Main system monitoring script (stable & report-ready)

set -euo pipefail

# -----------------------------
# WORK DIR
# -----------------------------
WORK_DIR="$HOME/Desktop/sysmon/logs"
mkdir -p "$WORK_DIR"

# -----------------------------
# LOAD CONFIG & UTILS
# -----------------------------
source "$HOME/Desktop/sysmon/config.cfg"
source "$HOME/Desktop/sysmon/utils.sh"

ensure_log_dir

# -----------------------------
# FILES
# -----------------------------
TOP_CPU_FILE="$WORK_DIR/top_cpu.log"
FAILED_LOGIN_FILE="$WORK_DIR/failed_login.log"
METRICS_CSV="$WORK_DIR/metrics.csv"
ALERT_LOG="$WORK_DIR/alerts.log"
GENERAL_LOG="$WORK_DIR/sysmon.log"

# -----------------------------
# INIT METRICS CSV
# -----------------------------
if [ ! -f "$METRICS_CSV" ]; then
    echo "timestamp,cpu_usage,mem_usage,mem_total_mb,mem_free_mb,disk_info,net_rx_kbps,net_tx_kbps,packet_loss_percent" > "$METRICS_CSV"
fi

# -----------------------------
# NETWORK INTERFACE SETUP
# -----------------------------
declare -A prev_bytes

get_iface_bytes() {
    local iface=$1
    local rx=$(cat /sys/class/net/"$iface"/statistics/rx_bytes 2>/dev/null || echo 0)
    local tx=$(cat /sys/class/net/"$iface"/statistics/tx_bytes 2>/dev/null || echo 0)
    echo "$rx $tx"
}

get_primary_iface() {
    ip -o link show up | awk -F': ' '$2!="lo"{print $2; exit}'
}

PRIMARY_IFACE=$(get_primary_iface)
[ -z "$PRIMARY_IFACE" ] && PRIMARY_IFACE="lo"

read -r r b <<< "$(get_iface_bytes "$PRIMARY_IFACE")"
prev_bytes["rx"]=$r
prev_bytes["tx"]=$b

log_info "Starting sysmon (interval=${INTERVAL}s) on iface ${PRIMARY_IFACE}"

# -----------------------------
# MAIN LOOP
# -----------------------------
while true; do
    ts=$(date +"%F %T")

    # -----------------------------
    # CPU USAGE
    # -----------------------------
    cpu_idle=$(top -bn2 | grep "Cpu(s)" | tail -n1 | awk -F',' '{for(i=1;i<=NF;i++) if($i~/%id/){print $i}}' | awk '{print $1}' | tr -d '%')
    cpu_used=$(awk -v idle="$cpu_idle" 'BEGIN{printf("%.1f",100-idle)}')
    cpu_int=$(printf "%.0f" "$cpu_used")

    ps -eo pid,comm,pcpu --sort=-pcpu | head -n 6 | tail -n 5 > "$TOP_CPU_FILE"

    if [ "$cpu_int" -ge "$CPU_CRITICAL" ]; then
        log_critical "CPU critical: ${cpu_used}%"
    elif [ "$cpu_int" -ge "$CPU_ALERT" ]; then
        log_warn "CPU high: ${cpu_used}%"
    fi

    # -----------------------------
    # MEMORY
    # -----------------------------
    read -r total used free shared buff cache available <<< "$(free -m | awk 'NR==2{print $2,$3,$4,$5,$6,$7,$7}')"
    mem_percent=$(awk -v t="$total" -v a="$available" 'BEGIN{printf("%.1f",(t-a)/t*100)}')
    mem_int=$(printf "%.0f" "$mem_percent")

    if [ "$mem_int" -ge "$RAM_CRITICAL" ]; then
        log_critical "Memory critical: ${mem_percent}%"
    elif [ "$mem_int" -ge "$RAM_ALERT" ]; then
        log_warn "Memory high: ${mem_percent}%"
    fi

    # -----------------------------
    # DISK
    # -----------------------------
    disk_info=$(df --output=target,pcent | awk 'NR>1{printf "%s(%s) | ",$1,$2}')
    disk_info=${disk_info% | }

    while IFS= read -r line; do
        mt=$(echo "$line" | cut -d: -f1)
        pct=$(echo "$line" | cut -d: -f2 | tr -d '%')
        if [ "$pct" -ge "$DISK_ALERT" ]; then
            if [ "$pct" -ge "$DISK_CRITICAL" ]; then
                log_critical "Disk critical on $mt: ${pct}%"
            else
                log_warn "Disk high on $mt: ${pct}%"
            fi
        fi
    done < <(df --output=target,pcent | awk 'NR>1{print $1":"$2}')

    # -----------------------------
    # NETWORK
    # -----------------------------
    read -r cur_rx cur_tx <<< "$(get_iface_bytes "$PRIMARY_IFACE")"
    rx_diff=$((cur_rx - prev_bytes["rx"]))
    tx_diff=$((cur_tx - prev_bytes["tx"]))
    prev_bytes["rx"]=$cur_rx
    prev_bytes["tx"]=$cur_tx

    net_rx_kbps=$(awk -v b="$rx_diff" -v t="$INTERVAL" 'BEGIN{printf("%.1f",(b*8/1024)/t)}')
    net_tx_kbps=$(awk -v b="$tx_diff" -v t="$INTERVAL" 'BEGIN{printf("%.1f",(b*8/1024)/t)}')

    # -----------------------------
    # PACKET LOSS
    # -----------------------------
    ping -c 4 -w 6 1.1.1.1 >/tmp/ping_sysmon.$$ 2>/dev/null || true
    loss_percent=$(awk -F'% packet loss' '/packet loss/{print $1}' /tmp/ping_sysmon.$$ | awk -F',' '{print $NF}' | tr -d ' ')
    loss_percent=${loss_percent:-0}
    rm -f /tmp/ping_sysmon.$$

    if [ "$(printf "%.0f" "$loss_percent")" -ge "$NET_PKT_LOSS_PERCENT" ]; then
        log_warn "Packet loss high: ${loss_percent}%"
    fi

    # -----------------------------
    # FAILED SSH LOGINS
    # -----------------------------
    FAILED_COUNT=$(sudo journalctl _COMM=sshd --since "10 minutes ago" \
        | grep -Ei "fail|failure|invalid|penalty" | wc -l || true)

    if [ "$FAILED_COUNT" -ge 5 ]; then
        log_warn "SSH failed attempts: $FAILED_COUNT"
    fi

    # -----------------------------
    # WRITE METRICS (SAFE)
    # -----------------------------
    "$HOME/Desktop/sysmon/logger.sh" \
        "$cpu_used" "$mem_percent" "$total" "$free" \
        "$disk_info" "$net_rx_kbps" "$net_tx_kbps" "$loss_percent" || true

    # -----------------------------
    # LIVE OUTPUT
    # -----------------------------
    echo "$(timestamp) CPU:${cpu_used}% MEM:${mem_percent}% RX:${net_rx_kbps}kb/s TX:${net_tx_kbps}kb/s LOSS:${loss_percent}% SSHFails:${FAILED_COUNT}"

    # -----------------------------
    # SEND EMAIL ALERT WITH FULL METRICS
    # -----------------------------
    if [ -n "${EMAIL:-}" ]; then
        msmtp "$EMAIL" <<EOF
From: $EMAIL
To: $EMAIL
Subject: Sysmon Report - $ts

CPU Usage: ${cpu_used}% $( [ "$cpu_int" -ge "$CPU_ALERT" ] && echo "⚠️" ) $( [ "$cpu_int" -ge "$CPU_CRITICAL" ] && echo "🚨" )
Memory Usage: ${mem_percent}% of ${total}MB $( [ "$mem_int" -ge "$RAM_ALERT" ] && echo "⚠️" ) $( [ "$mem_int" -ge "$RAM_CRITICAL" ] && echo "🚨" )
Disk Usage: $disk_info
Packet Loss: ${loss_percent}% $( [ "$(printf "%.0f" "$loss_percent")" -ge "$NET_PKT_LOSS_PERCENT" ] && echo "⚠️" )
SSH Failed Logins: $FAILED_COUNT $( [ "$FAILED_COUNT" -ge 5 ] && echo "⚠️" )

Top CPU Processes:
$(cat "$TOP_CPU_FILE")

Network RX: ${net_rx_kbps} kb/s, TX: ${net_tx_kbps} kb/s
$( [ "$(echo "$net_rx_kbps/1024" | bc -l)" -gt "$NET_BW_SPIKE_MBPS" ] && echo "⚠️ Network spike detected" )

EOF
    fi

    sleep "$INTERVAL"
done

