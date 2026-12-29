FROM ubuntu:24.04
RUN sed -i 's/main restricted universe multiverse/main universe/g' /etc/apt/sources.list.d/ubuntu.sources && \
    apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    python3 ca-certificates xvfb fonts-liberation \
    libasound2t64 libatk-bridge2.0-0t64 libatk1.0-0t64 libatspi2.0-0t64 libcups2t64 \
    libdbus-1-3 libdrm2 libgbm1 libglib2.0-0t64 libnspr4 libnss3 libpango-1.0-0 \
    libx11-6 libxcb1 libxcomposite1 libxdamage1 libxext6 libxfixes3 libxkbcommon0 \
    libxrandr2 libcairo2 libpq5 && rm -rf /var/lib/apt/lists/*
ENV PYTHONPATH=/app:/opt/packages PLAYWRIGHT_BROWSERS_PATH=/opt/browsers \
    PYTHON_DOTENV_DISABLED=1 PYTHONDONTWRITEBYTECODE=1 ANONYMIZED_TELEMETRY=false \
    GROUND_CREW_PROXY=socks5://127.0.0.1:1080 BH_CHROME_PATH=/app/chrome \
    DISPLAY=:97 HOME=/tmp/home XDG_RUNTIME_DIR=/tmp/home
COPY packages /opt/packages
COPY browsers /opt/browsers
RUN ln -s /opt/browsers/chromium-*/chrome-linux*/chrome /opt/chrome
COPY ground_crew /app/ground_crew
COPY worker.py chrome /app/
WORKDIR /tmp
ENTRYPOINT ["/usr/bin/python3", "-u", "/app/worker.py"]
