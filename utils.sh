#!/usr/bin/env bash
# /opt/sysmon/utils.sh
# Helper functions for sysmon

timestamp() {
  date +"%F %T"
}

log_info() {
  local msg="$1"
  echo "$(timestamp) [INFO] $msg"
  echo "$(timestamp),INFO,$msg" >> "$GENERAL_LOG" 2>/dev/null
}

log_warn() {
  local msg="$1"
  echo "$(timestamp) [WARN] $msg" >&2
  echo "$(timestamp),WARN,$msg" >> "$ALERT_LOG" 2>/dev/null
}

log_critical() {
  local msg="$1"
  echo "$(timestamp) [CRITICAL] $msg" >&2
  echo "$(timestamp),CRITICAL,$msg" >> "$ALERT_LOG" 2>/dev/null
}

# Ensure LOG_DIR variables are set (config.cfg should be sourced by caller)
ensure_log_dir() {
  if [ ! -d "$LOG_DIR" ]; then
    sudo mkdir -p "$LOG_DIR"
    sudo chown "$(whoami)":"$(whoami)" "$LOG_DIR"
  fi
}

# Simple percent ceil
pct() {
  awk "BEGIN{printf(\"%d\", $1+0.5)}"
}
