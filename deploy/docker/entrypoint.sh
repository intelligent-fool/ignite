#!/bin/bash
#
# IGNITE Docker Entrypoint Script
#
set -e

# Start Xvfb in background for headless Chrome
Xvfb :99 -screen 0 1920x1080x24 -ac +extension GLX +render -noreset &

# Wait for Xvfb to be ready
sleep 2

# Change to backend directory
cd /app/backend

# Execute the main command
exec "$@"
