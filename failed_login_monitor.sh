#!/bin/bash
# --------------------------------------------
# Failed Login Attempts Detection
# For Kali Linux (systemd journal)
# Part of SysMon Project
# --------------------------------------------

LOG_DIR="/var/log/sysmon"
SECURITY_LOG="$LOG_DIR/security.log"

ALERT_THRESHOLD=5
CRITICAL_THRESHOLD=10

TIME_WINDOW="10 minutes"

mkdir -p "$LOG_DIR"

# Get failed SSH login attempts within time window
FAILED_COUNT=$(sudo journalctl _COMM=sshd --since "$TIME_WINDOW ago" \
    | grep -Ei "fail|failure|invalid|penalty" | wc -l)

TIMESTAMP=$(date "+%Y-%m-%d %H:%M:%S")

# Extract IP addresses (if available)
FAILED_IPS=$(sudo journalctl _COMM=sshd --since "$TIME_WINDOW ago" \
    | grep -Ei "fail|failure|invalid|penalty" \
    | grep -Eo '([0-9]{1,3}\.){3}[0-9]{1,3}|::1' \
    | sort | uniq)

# Alert Logic
if [ "$FAILED_COUNT" -ge "$CRITICAL_THRESHOLD" ]; then
    echo "[$TIMESTAMP] 🚨 CRITICAL: $FAILED_COUNT failed SSH login attempts detected!" | tee -a "$SECURITY_LOG"
    echo "Suspicious IPs:" | tee -a "$SECURITY_LOG"
    echo "$FAILED_IPS" | tee -a "$SECURITY_LOG"

elif [ "$FAILED_COUNT" -ge "$ALERT_THRESHOLD" ]; then
    echo "[$TIMESTAMP] ⚠ ALERT: $FAILED_COUNT failed SSH login attempts detected." | tee -a "$SECURITY_LOG"
    echo "Suspicious IPs:" | tee -a "$SECURITY_LOG"
    echo "$FAILED_IPS" | tee -a "$SECURITY_LOG"

else
    echo "[$TIMESTAMP] ✅ OK: Failed login attempts = $FAILED_COUNT" >> "$SECURITY_LOG"
fi
