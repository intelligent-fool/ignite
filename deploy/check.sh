#!/bin/bash
#
# IGNITE - Quick Deployment Test Script
# Tests the deployment without making permanent changes
#
set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() { echo -e "${GREEN}[✓]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[!]${NC} $1"; }
log_error() { echo -e "${RED}[✗]${NC} $1"; }
log_test() { echo -e "${BLUE}[?]${NC} $1"; }

echo ""
echo -e "${BLUE}IGNITE Deployment Readiness Check${NC}"
echo "=================================="
echo ""

ERRORS=0

# Check OS
log_test "Checking operating system..."
if [ -f /etc/os-release ]; then
    . /etc/os-release
    log_info "OS: $PRETTY_NAME"
else
    log_error "Cannot detect OS"
    ((ERRORS++))
fi

# Check Python
log_test "Checking Python..."
if command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 --version 2>&1)
    log_info "Python: $PYTHON_VERSION"
else
    log_error "Python 3 not found"
    ((ERRORS++))
fi

# Check pip
log_test "Checking pip..."
if command -v pip3 &> /dev/null; then
    PIP_VERSION=$(pip3 --version 2>&1 | head -1)
    log_info "pip: $PIP_VERSION"
else
    log_warn "pip3 not found (will be installed)"
fi

# Check Chrome/Chromium
log_test "Checking Chrome..."
if command -v google-chrome &> /dev/null; then
    CHROME_VERSION=$(google-chrome --version 2>&1)
    log_info "Chrome: $CHROME_VERSION"
elif command -v chromium-browser &> /dev/null; then
    CHROME_VERSION=$(chromium-browser --version 2>&1)
    log_info "Chromium: $CHROME_VERSION"
elif command -v chromium &> /dev/null; then
    CHROME_VERSION=$(chromium --version 2>&1)
    log_info "Chromium: $CHROME_VERSION"
else
    log_warn "Chrome/Chromium not found (will be installed)"
fi

# Check ChromeDriver
log_test "Checking ChromeDriver..."
if command -v chromedriver &> /dev/null; then
    CHROMEDRIVER_VERSION=$(chromedriver --version 2>&1)
    log_info "ChromeDriver: $CHROMEDRIVER_VERSION"
else
    log_warn "ChromeDriver not found (will be installed)"
fi

# Check Nginx
log_test "Checking Nginx..."
if command -v nginx &> /dev/null; then
    NGINX_VERSION=$(nginx -v 2>&1)
    log_info "Nginx: installed"
else
    log_warn "Nginx not found (will be installed)"
fi

# Check systemd
log_test "Checking systemd..."
if command -v systemctl &> /dev/null; then
    log_info "systemd: available"
else
    log_error "systemd not available - manual startup required"
    ((ERRORS++))
fi

# Check ports
log_test "Checking port availability..."
if ss -tlnp | grep -q ':80 '; then
    log_warn "Port 80 is already in use"
else
    log_info "Port 80: available"
fi

if ss -tlnp | grep -q ':5000 '; then
    log_warn "Port 5000 is already in use"
else
    log_info "Port 5000: available"
fi

# Check disk space
log_test "Checking disk space..."
DISK_AVAIL=$(df -h / | awk 'NR==2 {print $4}')
log_info "Disk available: $DISK_AVAIL"

# Check memory
log_test "Checking memory..."
MEM_TOTAL=$(free -h | awk '/Mem:/ {print $2}')
MEM_AVAIL=$(free -h | awk '/Mem:/ {print $7}')
log_info "Memory: $MEM_AVAIL available of $MEM_TOTAL total"

# Check if source files exist
log_test "Checking source files..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"

if [ -d "$REPO_DIR/backend" ] && [ -f "$REPO_DIR/backend/app.py" ]; then
    log_info "Source files: found at $REPO_DIR"
else
    log_error "Source files not found"
    ((ERRORS++))
fi

# Summary
echo ""
echo "=================================="
if [ $ERRORS -eq 0 ]; then
    echo -e "${GREEN}All checks passed! Ready to install.${NC}"
    echo ""
    echo "Run the installer:"
    echo -e "  ${YELLOW}sudo ./deploy/install.sh${NC}"
else
    echo -e "${RED}Found $ERRORS error(s). Please fix before installing.${NC}"
fi
echo ""
