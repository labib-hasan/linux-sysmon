cat > /opt/sysmon/alert.py <<'EOF'
#!/usr/bin/env python3
"""
alert.py - receive metrics and create a small HTML report and optionally send email.
Usage: called from monitor.sh with args
"""

import argparse
import os
import datetime
import smtplib
from email.message import EmailMessage
import pandas as pd
import matplotlib.pyplot as plt
from jinja2 import Template

def load_config(path):
    # basic parsing simple KEY=VALUE
    cfg = {}
    if not os.path.exists(path):
        return cfg
    with open(path) as f:
        for line in f:
            line=line.strip()
            if not line or line.startswith('#'):
                continue
            if '=' in line:
                k,v = line.split('=',1)
                cfg[k.strip()] = v.strip()
    return cfg

def make_graph(csv_path, out_dir):
    try:
        df = pd.read_csv(csv_path, parse_dates=['timestamp'])
    except Exception:
        return {}
    # plot last 6 hours or all if small
    # ensure timestamp parsed
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    recent = df.tail(500)  # limit points
    out_files = {}
    for col, fname in [('cpu_percent', 'cpu.png'), ('mem_percent', 'mem.png'), ('disk_percent', 'disk.png')]:
        if col in recent.columns:
            plt.figure(figsize=(6,3))
            plt.plot(recent['timestamp'], recent[col])
            plt.xlabel('time')
            plt.ylabel(col)
            plt.tight_layout()
            path = os.path.join(out_dir, fname)
            plt.savefig(path)
            plt.close()
            out_files[col] = path
    return out_files

def build_html_report(ts, cpu, mem, disk, message, graphs):
    template = Template("""
    <html><head><meta charset="utf-8"><title>SysMon Alert {{ts}}</title></head>
    <body>
    <h2>System Alert - {{ts}}</h2>
    <p><strong>Message:</strong> {{message}}</p>
    <ul>
      <li>CPU: {{cpu}}%</li>
      <li>MEM: {{mem}}%</li>
      <li>Disk: {{disk}}%</li>
    </ul>
    {% for g in graphs %}
      <div><img src="{{g}}" style="max-width:800px"></div>
    {% endfor %}
    </body></html>
    """)
    return template.render(ts=ts, cpu=cpu, mem=mem, disk=disk, message=message, graphs=graphs)

def send_email(cfg, subject, html_body, attachments=None):
    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = cfg.get('EMAIL_FROM', cfg.get('SMTP_USER','sysmon@example.com'))
    msg['To'] = cfg.get('EMAIL_TO', '')
    msg.set_content('This is an HTML alert. Please view in an HTML-capable client.')
    msg.add_alternative(html_body, subtype='html')

    # attach images
    if attachments:
        for path in attachments:
            try:
                with open(path,'rb') as f:
                    data = f.read()
                maintype='image'
                subtype = os.path.splitext(path)[1].lstrip('.')
                msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=os.path.basename(path))
            except Exception:
                continue

    smtp_host = cfg.get('SMTP_HOST','')
    smtp_port = int(cfg.get('SMTP_PORT','587') or 587)
    smtp_user = cfg.get('SMTP_USER','')
    smtp_pass = cfg.get('SMTP_PASS','')

    if not smtp_host:
        print("SMTP not configured, skipping email")
        return False

    with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as s:
        s.starttls()
        if smtp_user:
            s.login(smtp_user, smtp_pass)
        s.send_message(msg)
    return True

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--time', required=True)
    parser.add_argument('--cpu', required=True)
    parser.add_argument('--mem', required=True)
    parser.add_argument('--disk', required=True)
    parser.add_argument('--iface', required=False, default='')
    parser.add_argument('--rx', required=False, default='0')
    parser.add_argument('--tx', required=False, default='0')
    parser.add_argument('--message', required=False, default='')
    parser.add_argument('--config', required=False, default='/opt/sysmon/config.cfg')
    args = parser.parse_args()

    cfg = load_config(args.config)
    work_dir = cfg.get('WORK_DIR','/opt/sysmon')
    log_dir = cfg.get('LOG_DIR','/var/log/sysmon')
    csv = cfg.get('METRICS_CSV', os.path.join(log_dir,'metrics.csv'))

    ts = args.time
    # create graphs
    graphs_dir = os.path.join(work_dir,'reports','graphs')
    os.makedirs(graphs_dir, exist_ok=True)
    graphs = make_graph(csv, graphs_dir)
    graph_paths = list(graphs.values())

    html = build_html_report(ts, args.cpu, args.mem, args.disk, args.message, graph_paths)
    fname = os.path.join(work_dir,'reports', f"alert-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}.html")
    with open(fname,'w') as f:
        f.write(html)

    # log
    with open(os.path.join(log_dir,'alerts.log'),'a') as la:
        la.write(f"{ts} ALERT: {args.message} (cpu={args.cpu}, mem={args.mem}, disk={args.disk})\\n")

    if cfg.get('ENABLE_EMAIL','0') == '1' or cfg.get('ENABLE_EMAIL','0') == 'True':
        try:
            sent = send_email(cfg, f"SysMon Alert {ts}", html, attachments=graph_paths)
            if sent:
                print("Email sent")
        except Exception as e:
            print("Email send failed:", e)

if __name__ == '__main__':
    main()
EOF

# make executable
sudo chmod +x /opt/sysmon/alert.py

