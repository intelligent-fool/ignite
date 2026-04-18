#!/bin/bash
#
# IGNITE - Linux Server Installation Script
# Supports: Ubuntu 20.04/22.04, CentOS 7/8, RHEL 7/8
#
set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
INSTALL_DIR="${INSTALL_DIR:-/opt/ignite}"
SERVICE_USER="${SERVICE_USER:-ignite}"
SERVICE_GROUP="${SERVICE_GROUP:-ignite}"
IGNITE_PORT="${IGNITE_PORT:-5000}"
NGINX_PORT="${NGINX_PORT:-80}"
ENABLE_SSL="${ENABLE_SSL:-false}"

# Print banner
print_banner() {
    echo -e "${BLUE}"
    echo "╔═══════════════════════════════════════════════════════════════╗"
    echo "║                                                               ║"
    echo "║   ██╗ ██████╗ ███╗   ██╗██╗████████╗███████╗                  ║"
    echo "║   ██║██╔════╝ ████╗  ██║██║╚══██╔══╝██╔════╝                  ║"
    echo "║   ██║██║  ███╗██╔██╗ ██║██║   ██║   █████╗                    ║"
    echo "║   ██║██║   ██║██║╚██╗██║██║   ██║   ██╔══╝                    ║"
    echo "║   ██║╚██████╔╝██║ ╚████║██║   ██║   ███████╗                  ║"
    echo "║   ╚═╝ ╚═════╝ ╚═╝  ╚═══╝╚═╝   ╚═╝   ╚══════╝                  ║"
    echo "║                                                               ║"
    echo "║   Device Turn-up Automation - Linux Server Installer          ║"
    echo "║                                                               ║"
    echo "╚═══════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
}

# Logging functions
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

log_step() {
    echo -e "${BLUE}[STEP]${NC} $1"
}

# Detect OS
detect_os() {
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        OS=$ID
        VERSION=$VERSION_ID
    elif [ -f /etc/redhat-release ]; then
        OS="centos"
        VERSION=$(cat /etc/redhat-release | grep -oE '[0-9]+' | head -1)
    else
        log_error "Unsupported operating system"
        exit 1
    fi
    
    log_info "Detected OS: $OS $VERSION"
}

# Check if running as root
check_root() {
    if [ "$EUID" -ne 0 ]; then
        log_error "Please run this script as root or with sudo"
        exit 1
    fi
}

# Install system dependencies - Ubuntu/Debian
install_deps_ubuntu() {
    log_step "Installing system dependencies (Ubuntu/Debian)..."
    
    apt-get update
    apt-get install -y \
        python3 \
        python3-pip \
        python3-venv \
        nginx \
        chromium-browser \
        chromium-chromedriver \
        git \
        curl \
        wget \
        unzip \
        libgconf-2-4 \
        libnss3 \
        libxss1 \
        libasound2 \
        libatk-bridge2.0-0 \
        libgtk-3-0 \
        libgbm1
        
    # Create symlink for chromedriver if needed
    if [ ! -f /usr/local/bin/chromedriver ]; then
        ln -sf /usr/bin/chromedriver /usr/local/bin/chromedriver
    fi
}

# Install system dependencies - CentOS/RHEL
install_deps_centos() {
    log_step "Installing system dependencies (CentOS/RHEL)..."
    
    # Enable EPEL repository
    if [ "$VERSION" = "7" ]; then
        yum install -y epel-release
    else
        dnf install -y epel-release
    fi
    
    # Install packages
    yum install -y \
        python3 \
        python3-pip \
        nginx \
        git \
        curl \
        wget \
        unzip \
        libX11 \
        libXcomposite \
        libXdamage \
        libXrandr \
        mesa-libgbm \
        pango \
        alsa-lib \
        atk \
        cups-libs \
        gtk3 \
        nss
    
    # Install Chrome
    log_step "Installing Google Chrome..."
    cat > /etc/yum.repos.d/google-chrome.repo << 'EOF'
[google-chrome]
name=google-chrome
baseurl=https://dl.google.com/linux/chrome/rpm/stable/x86_64
enabled=1
gpgcheck=1
gpgkey=https://dl.google.com/linux/linux_signing_key.pub
EOF
    yum install -y google-chrome-stable
    
    # Install ChromeDriver
    log_step "Installing ChromeDriver..."
    CHROME_VERSION=$(google-chrome --version | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)
    CHROMEDRIVER_VERSION=$(curl -s "https://chromedriver.storage.googleapis.com/LATEST_RELEASE_${CHROME_VERSION%.*}")
    
    if [ -n "$CHROMEDRIVER_VERSION" ]; then
        wget -q "https://chromedriver.storage.googleapis.com/${CHROMEDRIVER_VERSION}/chromedriver_linux64.zip" -O /tmp/chromedriver.zip
        unzip -o /tmp/chromedriver.zip -d /usr/local/bin/
        chmod +x /usr/local/bin/chromedriver
        rm /tmp/chromedriver.zip
    else
        log_warn "Could not determine ChromeDriver version. Please install manually."
    fi
}

# Create service user
create_service_user() {
    log_step "Creating service user: $SERVICE_USER..."
    
    if id "$SERVICE_USER" &>/dev/null; then
        log_info "User $SERVICE_USER already exists"
    else
        useradd -r -s /bin/false -d "$INSTALL_DIR" "$SERVICE_USER"
        log_info "Created user: $SERVICE_USER"
    fi
}

# Install IGNITE application
install_application() {
    log_step "Installing IGNITE application to $INSTALL_DIR..."
    
    # Create installation directory
    mkdir -p "$INSTALL_DIR"
    
    # Copy application files (assumes script is run from repo root or repo is cloned)
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    REPO_DIR="$(dirname "$SCRIPT_DIR")"
    
    if [ -d "$REPO_DIR/backend" ]; then
        log_info "Copying from local repository: $REPO_DIR"
        cp -r "$REPO_DIR/backend" "$INSTALL_DIR/"
        cp -r "$REPO_DIR/frontend" "$INSTALL_DIR/"
        cp -r "$REPO_DIR/config" "$INSTALL_DIR/"
        [ -d "$REPO_DIR/docs" ] && cp -r "$REPO_DIR/docs" "$INSTALL_DIR/"
    else
        log_error "Cannot find IGNITE source files. Please run from repository root."
        exit 1
    fi
    
    # Create required directories
    mkdir -p "$INSTALL_DIR/backend/artifacts"
    mkdir -p "$INSTALL_DIR/debug_outputs"
    mkdir -p "$INSTALL_DIR/job_outputs"
    mkdir -p "$INSTALL_DIR/logs"
    mkdir -p "$INSTALL_DIR/screenshots"
    
    # Create Python virtual environment
    log_step "Creating Python virtual environment..."
    python3 -m venv "$INSTALL_DIR/venv"
    
    # Install Python dependencies
    log_step "Installing Python dependencies..."
    source "$INSTALL_DIR/venv/bin/activate"
    pip install --upgrade pip
    pip install -r "$INSTALL_DIR/backend/requirements.txt"
    pip install gunicorn
    deactivate
    
    # Set ownership
    chown -R "$SERVICE_USER:$SERVICE_GROUP" "$INSTALL_DIR"
    
    log_info "Application installed successfully"
}

# Configure systemd service
configure_systemd() {
    log_step "Configuring systemd service..."
    
    cat > /etc/systemd/system/ignite.service << EOF
[Unit]
Description=IGNITE - Device Turn-up Automation Service
Documentation=https://github.com/nokia/ignite
After=network.target network-online.target
Wants=network-online.target

[Service]
Type=notify
User=$SERVICE_USER
Group=$SERVICE_GROUP
WorkingDirectory=$INSTALL_DIR/backend
Environment="PATH=$INSTALL_DIR/venv/bin:/usr/local/bin:/usr/bin:/bin"
Environment="PYTHONUNBUFFERED=1"
Environment="DISPLAY=:99"
ExecStart=$INSTALL_DIR/venv/bin/gunicorn \\
    --bind 127.0.0.1:$IGNITE_PORT \\
    --workers 4 \\
    --threads 2 \\
    --timeout 300 \\
    --keep-alive 5 \\
    --max-requests 1000 \\
    --max-requests-jitter 50 \\
    --access-logfile $INSTALL_DIR/logs/access.log \\
    --error-logfile $INSTALL_DIR/logs/error.log \\
    --capture-output \\
    --enable-stdio-inheritance \\
    app:app
ExecReload=/bin/kill -s HUP \$MAINPID
ExecStop=/bin/kill -s TERM \$MAINPID
Restart=always
RestartSec=5
StartLimitBurst=5
StartLimitInterval=60

# Security hardening
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$INSTALL_DIR

[Install]
WantedBy=multi-user.target
EOF

    # Reload systemd
    systemctl daemon-reload
    
    log_info "Systemd service configured"
}

# Configure Nginx
configure_nginx() {
    log_step "Configuring Nginx reverse proxy..."
    
    # Backup default config
    if [ -f /etc/nginx/sites-enabled/default ]; then
        mv /etc/nginx/sites-enabled/default /etc/nginx/sites-available/default.bak 2>/dev/null || true
    fi
    
    # Determine nginx config directory
    if [ -d /etc/nginx/sites-available ]; then
        NGINX_CONF_DIR="/etc/nginx/sites-available"
        NGINX_ENABLED_DIR="/etc/nginx/sites-enabled"
    else
        NGINX_CONF_DIR="/etc/nginx/conf.d"
        NGINX_ENABLED_DIR="/etc/nginx/conf.d"
    fi
    
    # Create IGNITE nginx config
    cat > "$NGINX_CONF_DIR/ignite.conf" << EOF
# IGNITE - Device Turn-up Automation
# Nginx Reverse Proxy Configuration

upstream ignite_backend {
    server 127.0.0.1:$IGNITE_PORT;
    keepalive 32;
}

server {
    listen $NGINX_PORT;
    listen [::]:$NGINX_PORT;
    server_name _;
    
    # Security headers
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    
    # Logging
    access_log /var/log/nginx/ignite_access.log;
    error_log /var/log/nginx/ignite_error.log;
    
    # Max upload size (for artifacts)
    client_max_body_size 500M;
    
    # Timeouts for long-running operations
    proxy_connect_timeout 300;
    proxy_send_timeout 300;
    proxy_read_timeout 300;
    send_timeout 300;
    
    # Frontend static files
    location / {
        root $INSTALL_DIR/frontend;
        index index.html;
        try_files \$uri \$uri/ /index.html;
    }
    
    # API endpoints
    location /api/ {
        proxy_pass http://ignite_backend;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_set_header Connection "";
        
        # SSE support for progress streaming
        proxy_buffering off;
        proxy_cache off;
    }
    
    # Health check endpoint
    location /health {
        proxy_pass http://ignite_backend/api/health;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
    }
    
    # Static assets caching
    location ~* \.(css|js|png|jpg|jpeg|gif|ico|svg|woff|woff2|ttf|eot)$ {
        root $INSTALL_DIR/frontend;
        expires 7d;
        add_header Cache-Control "public, immutable";
    }
}
EOF

    # Enable site (for Ubuntu/Debian with sites-enabled)
    if [ -d /etc/nginx/sites-enabled ] && [ "$NGINX_CONF_DIR" = "/etc/nginx/sites-available" ]; then
        ln -sf "$NGINX_CONF_DIR/ignite.conf" "$NGINX_ENABLED_DIR/ignite.conf"
    fi
    
    # Test nginx config
    nginx -t
    
    log_info "Nginx configured successfully"
}

# Configure firewall
configure_firewall() {
    log_step "Configuring firewall..."
    
    if command -v ufw &> /dev/null; then
        # Ubuntu UFW
        ufw allow $NGINX_PORT/tcp
        ufw allow 443/tcp
        log_info "UFW rules added"
    elif command -v firewall-cmd &> /dev/null; then
        # CentOS/RHEL firewalld
        firewall-cmd --permanent --add-service=http
        firewall-cmd --permanent --add-service=https
        firewall-cmd --reload
        log_info "Firewalld rules added"
    else
        log_warn "No firewall detected. Please configure manually if needed."
    fi
}

# Setup Xvfb for headless Chrome
setup_xvfb() {
    log_step "Setting up Xvfb for headless browser support..."
    
    if [ "$OS" = "ubuntu" ] || [ "$OS" = "debian" ]; then
        apt-get install -y xvfb
    else
        yum install -y xorg-x11-server-Xvfb
    fi
    
    # Create Xvfb service
    cat > /etc/systemd/system/xvfb.service << 'EOF'
[Unit]
Description=X Virtual Frame Buffer Service
After=network.target

[Service]
ExecStart=/usr/bin/Xvfb :99 -screen 0 1920x1080x24 -ac +extension GLX +render -noreset
Restart=always

[Install]
WantedBy=multi-user.target
EOF

    systemctl daemon-reload
    systemctl enable xvfb
    systemctl start xvfb
    
    log_info "Xvfb configured and started"
}

# Start services
start_services() {
    log_step "Starting services..."
    
    # Enable and start IGNITE
    systemctl enable ignite
    systemctl start ignite
    
    # Enable and start Nginx
    systemctl enable nginx
    systemctl restart nginx
    
    log_info "Services started successfully"
}

# Verify installation
verify_installation() {
    log_step "Verifying installation..."
    
    # Wait for service to start
    sleep 3
    
    # Check IGNITE service
    if systemctl is-active --quiet ignite; then
        log_info "IGNITE service is running ✓"
    else
        log_error "IGNITE service failed to start"
        systemctl status ignite --no-pager
        exit 1
    fi
    
    # Check Nginx
    if systemctl is-active --quiet nginx; then
        log_info "Nginx service is running ✓"
    else
        log_error "Nginx service failed to start"
        exit 1
    fi
    
    # Test health endpoint
    if curl -s -o /dev/null -w "%{http_code}" "http://localhost:$NGINX_PORT/health" | grep -q "200"; then
        log_info "Health check passed ✓"
    else
        log_warn "Health check endpoint not responding (may need a moment to initialize)"
    fi
}

# Print completion message
print_completion() {
    echo ""
    echo -e "${GREEN}╔═══════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║                                                               ║${NC}"
    echo -e "${GREEN}║   IGNITE Installation Complete!                               ║${NC}"
    echo -e "${GREEN}║                                                               ║${NC}"
    echo -e "${GREEN}╚═══════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    echo -e "Installation Directory: ${BLUE}$INSTALL_DIR${NC}"
    echo -e "Service User:           ${BLUE}$SERVICE_USER${NC}"
    echo -e "Web Interface:          ${BLUE}http://$(hostname -I | awk '{print $1}'):$NGINX_PORT${NC}"
    echo -e "API Endpoint:           ${BLUE}http://$(hostname -I | awk '{print $1}'):$NGINX_PORT/api/${NC}"
    echo ""
    echo "Useful commands:"
    echo -e "  ${YELLOW}systemctl status ignite${NC}    - Check service status"
    echo -e "  ${YELLOW}systemctl restart ignite${NC}   - Restart service"
    echo -e "  ${YELLOW}journalctl -u ignite -f${NC}    - View live logs"
    echo -e "  ${YELLOW}tail -f $INSTALL_DIR/logs/error.log${NC}  - View app logs"
    echo ""
}

# Main installation flow
main() {
    print_banner
    check_root
    detect_os
    
    echo ""
    log_info "Starting IGNITE installation..."
    log_info "Install directory: $INSTALL_DIR"
    log_info "Service user: $SERVICE_USER"
    echo ""
    
    # Install dependencies based on OS
    case $OS in
        ubuntu|debian)
            install_deps_ubuntu
            ;;
        centos|rhel|rocky|almalinux)
            install_deps_centos
            ;;
        *)
            log_error "Unsupported OS: $OS"
            exit 1
            ;;
    esac
    
    create_service_user
    install_application
    setup_xvfb
    configure_systemd
    configure_nginx
    configure_firewall
    start_services
    verify_installation
    print_completion
}

# Run main function
main "$@"
