FROM python:3.12-slim-bookworm
LABEL org.opencontainers.image.source="https://github.com/Vayaris/Download-Manager"
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/config \
    DM_CONTAINER=1 DM_CONFIG=/config/config.yml DM_DB=/config/downloads.db \
    DM_INSTALL_DIR=/opt/download-manager DM_YOUTUBE_COOKIES=/config/youtube-cookies.txt
RUN apt-get update && apt-get install -y --no-install-recommends aria2 ca-certificates tini tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/download-manager /downloads /config \
    && ln -s /config /opt/download-manager/config \
    && ln -s /config/tools /opt/download-manager/tools \
    && ln -s /config/logs /var/log/download-manager \
    && ln -s /usr/local /opt/download-manager/venv \
    && chown 1000:1000 /config /downloads
WORKDIR /opt/download-manager/current
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip check
COPY backend/ backend/
COPY frontend/ frontend/
COPY VERSION start-aria2.sh ./
COPY deploy/docker/entrypoint.py /usr/local/lib/dm-container.py
USER 1000:1000
EXPOSE 40320
HEALTHCHECK --interval=20s --timeout=6s --start-period=25s --retries=3 \
    CMD ["python", "/usr/local/lib/dm-container.py", "health"]
ENTRYPOINT ["/usr/bin/tini","--","python","/usr/local/lib/dm-container.py"]
