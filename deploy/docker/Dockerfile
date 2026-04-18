# IGNITE - Docker Deployment
#
# Build: docker build -t ignite:latest -f deploy/docker/Dockerfile .
# Run:   docker run -d -p 5000:5000 --name ignite ignite:latest
#
FROM python:3.10-slim-bullseye

LABEL maintainer="FNBB Chennai Automation Team"
LABEL description="IGNITE - Device Turn-up Automation"
LABEL version="1.2.0"

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget \
    gnupg \
    unzip \
    xvfb \
    libgconf-2-4 \
    libnss3 \
    libxss1 \
    libasound2 \
    libatk-bridge2.0-0 \
    libgtk-3-0 \
    libgbm1 \
    fonts-liberation \
    libappindicator3-1 \
    xdg-utils \
    && rm -rf /var/lib/apt/lists/*

# Install Chrome
RUN wget -q -O - https://dl.google.com/linux/linux_signing_key.pub | apt-key add - \
    && echo "deb [arch=amd64] http://dl.google.com/linux/chrome/deb/ stable main" > /etc/apt/sources.list.d/google-chrome.list \
    && apt-get update \
    && apt-get install -y google-chrome-stable \
    && rm -rf /var/lib/apt/lists/*

# Install ChromeDriver
RUN CHROME_VERSION=$(google-chrome --version | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1) \
    && CHROMEDRIVER_VERSION=$(wget -qO- "https://chromedriver.storage.googleapis.com/LATEST_RELEASE_${CHROME_VERSION%.*}") \
    && wget -q "https://chromedriver.storage.googleapis.com/${CHROMEDRIVER_VERSION}/chromedriver_linux64.zip" -O /tmp/chromedriver.zip \
    && unzip /tmp/chromedriver.zip -d /usr/local/bin/ \
    && chmod +x /usr/local/bin/chromedriver \
    && rm /tmp/chromedriver.zip

# Create app directory and user
RUN useradd -r -s /bin/false -d /app ignite
WORKDIR /app

# Copy requirements first for caching
COPY backend/requirements.txt ./backend/
RUN pip install --no-cache-dir -r backend/requirements.txt \
    && pip install --no-cache-dir gunicorn

# Copy application files
COPY backend ./backend/
COPY frontend ./frontend/
COPY config ./config/

# Create necessary directories
RUN mkdir -p /app/backend/artifacts \
    /app/debug_outputs \
    /app/job_outputs \
    /app/logs \
    /app/screenshots \
    && chown -R ignite:ignite /app

# Environment variables
ENV PYTHONUNBUFFERED=1
ENV DISPLAY=:99
ENV IGNITE_ENV=production
ENV IGNITE_LOG_LEVEL=INFO

# Expose port
EXPOSE 5000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD wget -q --spider http://localhost:5000/api/health || exit 1

# Start script
COPY deploy/docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

USER ignite
ENTRYPOINT ["/entrypoint.sh"]
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "4", "--threads", "2", "--timeout", "300", "app:app"]
