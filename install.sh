#!/usr/bin/env bash
# /opt/sysmon/install.sh
set -euo pipefail

# Create log dir
source /opt/sysmon/config.cfg
sudo mkdir -p "$LOG_DIR"
sudo chown "$(whoami)":"$(whoami)" "$LOG_DIR"

# Copy systemd service
SERVICE_PATH="/etc/systemd/system/sysmon.service"
sudo tee "$SERVICE_PATH" > /dev/null <<'EOF'
[Unit]
Description=Simple System Monitor (sysmon)
After=network.target

[Service]
Type=simple
ExecStart=/opt/sysmon/monitor.sh
Restart=always
User=root
StandardOutput=syslog
StandardError=syslog

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable sysmon.service

echo "Install complete. Use 'sudo systemctl start sysmon.service' to start."
