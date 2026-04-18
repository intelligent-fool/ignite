#!/bin/bash
#
# IGNITE - Service Management Script
# Usage: ./manage.sh [command]
#
set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

INSTALL_DIR="${INSTALL_DIR:-/opt/ignite}"
SERVICE_NAME="ignite"

# Logging
log_info() { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Check if running as root
check_root() {
    if [ "$EUID" -ne 0 ]; then
        log_error "Please run this script as root or with sudo"
        exit 1
    fi
}

# Show service status
status() {
    echo -e "${BLUE}=== IGNITE Service Status ===${NC}"
    echo ""
    
    # IGNITE service
    echo -e "${YELLOW}IGNITE Service:${NC}"
    systemctl status $SERVICE_NAME --no-pager -l 2>/dev/null || echo "Service not found"
    echo ""
    
    # Nginx
    echo -e "${YELLOW}Nginx Service:${NC}"
    systemctl status nginx --no-pager -l 2>/dev/null || echo "Service not found"
    echo ""
    
    # Xvfb
    echo -e "${YELLOW}Xvfb Service:${NC}"
    systemctl status xvfb --no-pager -l 2>/dev/null || echo "Service not found"
    echo ""
    
    # Check ports
    echo -e "${YELLOW}Listening Ports:${NC}"
    ss -tlnp | grep -E ':(80|5000)' || echo "No relevant ports found"
}

# Start services
start() {
    check_root
    log_info "Starting IGNITE services..."
    
    systemctl start xvfb 2>/dev/null || true
    systemctl start $SERVICE_NAME
    systemctl start nginx
    
    log_info "Services started"
    sleep 2
    health_check
}

# Stop services
stop() {
    check_root
    log_info "Stopping IGNITE services..."
    
    systemctl stop $SERVICE_NAME
    # Don't stop nginx/xvfb as they might be used by other services
    
    log_info "IGNITE service stopped"
}

# Restart services
restart() {
    check_root
    log_info "Restarting IGNITE services..."
    
    systemctl restart xvfb 2>/dev/null || true
    systemctl restart $SERVICE_NAME
    systemctl reload nginx
    
    log_info "Services restarted"
    sleep 2
    health_check
}

# Reload configuration (graceful)
reload() {
    check_root
    log_info "Reloading IGNITE configuration..."
    
    systemctl reload $SERVICE_NAME 2>/dev/null || systemctl restart $SERVICE_NAME
    systemctl reload nginx
    
    log_info "Configuration reloaded"
}

# View logs
logs() {
    local follow=${1:-""}
    
    if [ "$follow" = "-f" ] || [ "$follow" = "--follow" ]; then
        journalctl -u $SERVICE_NAME -f
    else
        journalctl -u $SERVICE_NAME --no-pager -n 100
    fi
}

# View application logs
app_logs() {
    local log_type=${1:-"error"}
    local log_file="$INSTALL_DIR/logs/${log_type}.log"
    
    if [ -f "$log_file" ]; then
        tail -f "$log_file"
    else
        log_error "Log file not found: $log_file"
        echo "Available logs:"
        ls -la "$INSTALL_DIR/logs/" 2>/dev/null || echo "No logs directory"
    fi
}

# Health check
health_check() {
    echo -e "${BLUE}=== Health Check ===${NC}"
    
    # Check service
    if systemctl is-active --quiet $SERVICE_NAME; then
        echo -e "IGNITE Service: ${GREEN}Running${NC}"
    else
        echo -e "IGNITE Service: ${RED}Stopped${NC}"
    fi
    
    # Check nginx
    if systemctl is-active --quiet nginx; then
        echo -e "Nginx Service:  ${GREEN}Running${NC}"
    else
        echo -e "Nginx Service:  ${RED}Stopped${NC}"
    fi
    
    # Check API endpoint
    local health_response=$(curl -s -o /dev/null -w "%{http_code}" "http://localhost/api/health" 2>/dev/null)
    if [ "$health_response" = "200" ]; then
        echo -e "API Health:     ${GREEN}OK (HTTP 200)${NC}"
    else
        echo -e "API Health:     ${RED}Failed (HTTP $health_response)${NC}"
    fi
    
    # Check frontend
    local frontend_response=$(curl -s -o /dev/null -w "%{http_code}" "http://localhost/" 2>/dev/null)
    if [ "$frontend_response" = "200" ]; then
        echo -e "Frontend:       ${GREEN}OK (HTTP 200)${NC}"
    else
        echo -e "Frontend:       ${RED}Failed (HTTP $frontend_response)${NC}"
    fi
}

# Update application
update() {
    check_root
    log_info "Updating IGNITE..."
    
    local backup_dir="/tmp/ignite_backup_$(date +%Y%m%d_%H%M%S)"
    
    # Backup current installation
    log_info "Creating backup at $backup_dir"
    cp -r "$INSTALL_DIR" "$backup_dir"
    
    # Pull latest changes (if git repo)
    if [ -d "$INSTALL_DIR/.git" ]; then
        cd "$INSTALL_DIR"
        git pull origin main
    else
        log_warn "Not a git repository. Manual update required."
        exit 1
    fi
    
    # Update Python dependencies
    log_info "Updating Python dependencies..."
    source "$INSTALL_DIR/venv/bin/activate"
    pip install -r "$INSTALL_DIR/backend/requirements.txt" --upgrade
    deactivate
    
    # Restart service
    restart
    
    log_info "Update complete. Backup saved at $backup_dir"
}

# Cleanup old files
cleanup() {
    check_root
    log_info "Cleaning up old files..."
    
    # Clean old job outputs (older than 30 days)
    find "$INSTALL_DIR/job_outputs" -name "*.json" -mtime +30 -delete 2>/dev/null || true
    
    # Clean old debug outputs (older than 7 days)
    find "$INSTALL_DIR/debug_outputs" -name "*.json" -mtime +7 -delete 2>/dev/null || true
    
    # Clean old screenshots (older than 7 days)
    find "$INSTALL_DIR/screenshots" -name "*.png" -mtime +7 -delete 2>/dev/null || true
    
    # Clean old logs (older than 30 days)
    find "$INSTALL_DIR/logs" -name "*.log.*" -mtime +30 -delete 2>/dev/null || true
    
    log_info "Cleanup complete"
}

# Show version info
version() {
    echo -e "${BLUE}=== IGNITE Version Info ===${NC}"
    
    if [ -f "$INSTALL_DIR/backend/config/settings.py" ]; then
        grep -E "VERSION|APP_NAME" "$INSTALL_DIR/backend/config/settings.py" 2>/dev/null || true
    fi
    
    echo ""
    echo "Python version:"
    "$INSTALL_DIR/venv/bin/python" --version 2>/dev/null || echo "Not found"
    
    echo ""
    echo "Chrome version:"
    google-chrome --version 2>/dev/null || chromium-browser --version 2>/dev/null || echo "Not found"
    
    echo ""
    echo "ChromeDriver version:"
    chromedriver --version 2>/dev/null || echo "Not found"
}

# Show usage
usage() {
    echo "IGNITE Service Management Script"
    echo ""
    echo "Usage: $0 <command>"
    echo ""
    echo "Commands:"
    echo "  status      Show service status"
    echo "  start       Start all services"
    echo "  stop        Stop IGNITE service"
    echo "  restart     Restart all services"
    echo "  reload      Reload configuration (graceful)"
    echo "  logs [-f]   View systemd logs (-f to follow)"
    echo "  app-logs    View application logs (error/access)"
    echo "  health      Run health check"
    echo "  update      Update to latest version (git pull)"
    echo "  cleanup     Clean old files (jobs, logs, screenshots)"
    echo "  version     Show version information"
    echo "  help        Show this help message"
    echo ""
}

# Main
case "${1:-help}" in
    status)
        status
        ;;
    start)
        start
        ;;
    stop)
        stop
        ;;
    restart)
        restart
        ;;
    reload)
        reload
        ;;
    logs)
        logs "$2"
        ;;
    app-logs)
        app_logs "$2"
        ;;
    health)
        health_check
        ;;
    update)
        update
        ;;
    cleanup)
        cleanup
        ;;
    version)
        version
        ;;
    help|--help|-h)
        usage
        ;;
    *)
        log_error "Unknown command: $1"
        usage
        exit 1
        ;;
esac
