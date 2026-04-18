# IGNITE - Linux Server Deployment Guide

This guide covers deploying IGNITE on a Linux server for centralized multi-user access.

## Quick Start

```bash
# Clone the repository
git clone https://github.com/nokia/ignite.git
cd ignite

# Run the installer (as root)
sudo ./deploy/install.sh

# Access the web interface
# http://<server-ip>/
```

## Requirements

### Hardware
- **CPU**: 2+ cores recommended
- **RAM**: 4GB minimum, 8GB recommended
- **Disk**: 20GB+ for application and artifacts

### Operating System
| OS | Version | Status |
|----|---------|--------|
| Ubuntu | 20.04, 22.04 | ✅ Supported |
| Debian | 10, 11 | ✅ Supported |
| CentOS | 7, 8 | ✅ Supported |
| RHEL | 7, 8, 9 | ✅ Supported |
| Rocky Linux | 8, 9 | ✅ Supported |
| AlmaLinux | 8, 9 | ✅ Supported |

### Network
- Outbound access to Nokia Artifactory (for artifact downloads)
- SSH access to target devices
- Port 80/443 open for web interface

## Installation

### Option 1: Automated Installation

```bash
# Clone repository
git clone https://github.com/nokia/ignite.git
cd ignite

# Run installer with defaults
sudo ./deploy/install.sh

# Or customize installation
sudo INSTALL_DIR=/opt/ignite \
     SERVICE_USER=ignite \
     NGINX_PORT=80 \
     ./deploy/install.sh
```

### Option 2: Manual Installation

1. **Install system dependencies:**

   ```bash
   # Ubuntu/Debian
   sudo apt update
   sudo apt install -y python3 python3-pip python3-venv nginx \
       chromium-browser chromium-chromedriver xvfb

   # CentOS/RHEL
   sudo yum install -y python3 python3-pip nginx xorg-x11-server-Xvfb
   # Install Chrome separately (see install.sh for details)
   ```

2. **Create service user:**

   ```bash
   sudo useradd -r -s /bin/false -d /opt/ignite ignite
   ```

3. **Install application:**

   ```bash
   sudo mkdir -p /opt/ignite
   sudo cp -r backend frontend config /opt/ignite/
   sudo python3 -m venv /opt/ignite/venv
   sudo /opt/ignite/venv/bin/pip install -r /opt/ignite/backend/requirements.txt
   sudo /opt/ignite/venv/bin/pip install gunicorn
   sudo chown -R ignite:ignite /opt/ignite
   ```

4. **Configure systemd services:**

   ```bash
   sudo cp deploy/systemd/ignite.service /etc/systemd/system/
   sudo cp deploy/systemd/xvfb.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now xvfb ignite
   ```

5. **Configure Nginx:**

   ```bash
   sudo cp deploy/nginx/ignite.conf /etc/nginx/sites-available/
   sudo ln -s /etc/nginx/sites-available/ignite.conf /etc/nginx/sites-enabled/
   sudo rm /etc/nginx/sites-enabled/default
   sudo nginx -t && sudo systemctl reload nginx
   ```

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `INSTALL_DIR` | `/opt/ignite` | Installation directory |
| `SERVICE_USER` | `ignite` | Service user account |
| `IGNITE_PORT` | `5000` | Backend application port |
| `NGINX_PORT` | `80` | Frontend web server port |
| `IGNITE_LOG_LEVEL` | `INFO` | Logging level (DEBUG, INFO, WARN, ERROR) |
| `DISPLAY` | `:99` | X display for headless Chrome |

### Configuration Files

| File | Purpose |
|------|---------|
| `/opt/ignite/config/turnup_config.json` | Application settings |
| `/etc/systemd/system/ignite.service` | Systemd service configuration |
| `/etc/nginx/sites-available/ignite.conf` | Nginx reverse proxy config |

### Adjusting Workers

Edit `/etc/systemd/system/ignite.service`:

```ini
# For more concurrent users, increase workers
ExecStart=/opt/ignite/venv/bin/gunicorn \
    --workers 8 \       # Increase for more CPU cores
    --threads 4 \       # Threads per worker
    ...
```

Then reload:
```bash
sudo systemctl daemon-reload
sudo systemctl restart ignite
```

## Service Management

Use the management script:

```bash
# View status
sudo ./deploy/manage.sh status

# Start/Stop/Restart
sudo ./deploy/manage.sh start
sudo ./deploy/manage.sh stop
sudo ./deploy/manage.sh restart

# Health check
sudo ./deploy/manage.sh health

# View logs
sudo ./deploy/manage.sh logs -f          # Systemd logs
sudo ./deploy/manage.sh app-logs error   # Application logs

# Update to latest
sudo ./deploy/manage.sh update

# Cleanup old files
sudo ./deploy/manage.sh cleanup
```

Or use systemctl directly:

```bash
sudo systemctl status ignite
sudo systemctl restart ignite
sudo journalctl -u ignite -f
```

## SSL/TLS Configuration

### Using Let's Encrypt

```bash
# Install certbot
sudo apt install certbot python3-certbot-nginx

# Obtain certificate
sudo certbot --nginx -d ignite.example.com

# Auto-renewal is configured automatically
```

### Using Custom Certificates

1. Edit `/etc/nginx/sites-available/ignite.conf`
2. Uncomment the HTTPS server block
3. Update certificate paths:
   ```nginx
   ssl_certificate /etc/ssl/certs/ignite.crt;
   ssl_certificate_key /etc/ssl/private/ignite.key;
   ```
4. Reload: `sudo nginx -t && sudo systemctl reload nginx`

## Monitoring

### Health Endpoint

```bash
curl http://localhost/health
# Returns: {"status": "healthy", "version": "1.2.0"}
```

### Log Files

| Log | Location |
|-----|----------|
| Application (access) | `/opt/ignite/logs/access.log` |
| Application (error) | `/opt/ignite/logs/error.log` |
| Systemd journal | `journalctl -u ignite` |
| Nginx access | `/var/log/nginx/ignite_access.log` |
| Nginx error | `/var/log/nginx/ignite_error.log` |

### Prometheus Metrics (Optional)

Add to Gunicorn config for metrics:

```bash
pip install prometheus-client
# Metrics available at /metrics endpoint
```

## Troubleshooting

### Service Won't Start

```bash
# Check status and logs
sudo systemctl status ignite
sudo journalctl -u ignite --no-pager -n 50

# Common issues:
# - Port already in use: lsof -i :5000
# - Permission issues: ls -la /opt/ignite
# - Python errors: /opt/ignite/venv/bin/python -c "import app"
```

### Selenium/Chrome Issues

```bash
# Check Xvfb is running
sudo systemctl status xvfb

# Test Chrome manually
DISPLAY=:99 chromium-browser --headless --no-sandbox --dump-dom https://google.com

# Check ChromeDriver
chromedriver --version
```

### Nginx 502 Bad Gateway

```bash
# Check if backend is running
curl http://127.0.0.1:5000/api/health

# Check Nginx error log
sudo tail -f /var/log/nginx/ignite_error.log

# Verify upstream configuration
sudo nginx -t
```

### Permission Denied

```bash
# Fix ownership
sudo chown -R ignite:ignite /opt/ignite

# Fix SELinux (CentOS/RHEL)
sudo setsebool -P httpd_can_network_connect 1
sudo semanage fcontext -a -t httpd_sys_rw_content_t "/opt/ignite(/.*)?"
sudo restorecon -Rv /opt/ignite
```

## Uninstallation

```bash
sudo ./deploy/uninstall.sh
```

This will:
- Stop and disable services
- Remove systemd service files
- Remove Nginx configuration
- Backup and remove `/opt/ignite`
- Optionally remove service user

## Directory Structure

```
/opt/ignite/
├── backend/
│   ├── app.py              # Flask application
│   ├── config/             # Application config
│   ├── modules/            # Python modules
│   ├── artifacts/          # Downloaded artifacts
│   └── requirements.txt
├── frontend/
│   ├── index.html
│   ├── css/
│   └── js/
├── config/
│   ├── turnup_config.json
│   └── topology_templates/
├── logs/
│   ├── access.log
│   └── error.log
├── job_outputs/            # Job result files
├── debug_outputs/          # GICI debug sessions
├── screenshots/            # Error screenshots
└── venv/                   # Python virtual environment
```

## Security Recommendations

1. **Enable SSL/TLS** for production deployments
2. **Configure firewall** to allow only necessary ports
3. **Use strong passwords** in turnup_config.json
4. **Restrict network access** to internal networks only
5. **Regular updates**: `sudo ./deploy/manage.sh update`
6. **Audit logging**: Enable verbose logging for compliance
7. **Backup configs**: Regular backups of `/opt/ignite/config/`

## Support

- **Issues**: https://github.com/nokia/ignite/issues
- **Documentation**: https://github.com/nokia/ignite/wiki
- **Internal**: Contact FNBB Chennai Automation Team
