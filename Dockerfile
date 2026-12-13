FROM python:3.13-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir pytapo==3.4.18
WORKDIR /app
COPY h500lib/ h500lib/
COPY sync.py .
CMD ["python", "-u", "sync.py"]
