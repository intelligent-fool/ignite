#!/bin/bash
#
# IGNITE - Uninstallation Script
#
set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

INSTALL_DIR="${INSTALL_DIR:-/opt/ignite}"
SERVICE_USER="${SERVICE_USER:-ignite}"

log_info() { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Check root
if [ "$EUID" -ne 0 ]; then
    log_error "Please run this script as root or with sudo"
    exit 1
fi

echo -e "${YELLOW}"
echo "╔═══════════════════════════════════════════════════════════════╗"
echo "║                                                               ║"
echo "║   IGNITE Uninstallation                                       ║"
echo "║                                                               ║"
echo "║   This will remove:                                           ║"
echo "║   - IGNITE application ($INSTALL_DIR)                         ║"
echo "║   - Systemd service (ignite.service)                          ║"
echo "║   - Nginx configuration                                       ║"
echo "║   - Service user ($SERVICE_USER)                              ║"
echo "║                                                               ║"
echo "╚═══════════════════════════════════════════════════════════════╝"
echo -e "${NC}"

read -p "Are you sure you want to uninstall IGNITE? [y/N] " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    log_info "Uninstallation cancelled"
    exit 0
fi

# Create backup
BACKUP_DIR="/tmp/ignite_backup_$(date +%Y%m%d_%H%M%S)"
log_info "Creating backup at $BACKUP_DIR..."
mkdir -p "$BACKUP_DIR"

# Backup config and job outputs
[ -d "$INSTALL_DIR/config" ] && cp -r "$INSTALL_DIR/config" "$BACKUP_DIR/" 2>/dev/null || true
[ -d "$INSTALL_DIR/job_outputs" ] && cp -r "$INSTALL_DIR/job_outputs" "$BACKUP_DIR/" 2>/dev/null || true
[ -d "$INSTALL_DIR/debug_outputs" ] && cp -r "$INSTALL_DIR/debug_outputs" "$BACKUP_DIR/" 2>/dev/null || true

# Stop services
log_info "Stopping services..."
systemctl stop ignite 2>/dev/null || true
systemctl stop xvfb 2>/dev/null || true

# Disable services
log_info "Disabling services..."
systemctl disable ignite 2>/dev/null || true
systemctl disable xvfb 2>/dev/null || true

# Remove systemd service files
log_info "Removing systemd services..."
rm -f /etc/systemd/system/ignite.service
rm -f /etc/systemd/system/xvfb.service
systemctl daemon-reload

# Remove nginx configuration
log_info "Removing Nginx configuration..."
rm -f /etc/nginx/sites-enabled/ignite.conf 2>/dev/null || true
rm -f /etc/nginx/sites-available/ignite.conf 2>/dev/null || true
rm -f /etc/nginx/conf.d/ignite.conf 2>/dev/null || true

# Reload nginx
systemctl reload nginx 2>/dev/null || true

# Remove installation directory
log_info "Removing installation directory..."
rm -rf "$INSTALL_DIR"

# Remove service user (optional)
read -p "Remove service user '$SERVICE_USER'? [y/N] " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    userdel "$SERVICE_USER" 2>/dev/null || true
    log_info "Service user removed"
fi

echo ""
echo -e "${GREEN}╔═══════════════════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║   IGNITE has been uninstalled successfully                    ║${NC}"
echo -e "${GREEN}╚═══════════════════════════════════════════════════════════════╝${NC}"
echo ""
echo "Backup saved at: $BACKUP_DIR"
echo ""
