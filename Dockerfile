# Stand-alone Docker image (the Home Assistant add-on builds tapo_h500_recordings/Dockerfile instead).
FROM python:3.13-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir pytapo==3.4.18
WORKDIR /app
COPY tapo_h500_recordings/app/ ./
CMD ["python", "-u", "sync.py"]
