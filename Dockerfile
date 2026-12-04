# Job Hunter in a container. Build and start it with:  docker compose up -d
# then open http://localhost:8765
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    JOBHUNTER_HOME=/data \
    JOBHUNTER_HOST=0.0.0.0 \
    JOBHUNTER_PORT=8765 \
    JOBHUNTER_CONTAINER=1

WORKDIR /app

# Optional extras: PDF resumes and Claude-written cover letters. Playwright is left out because
# pre-fill opens a visible browser window, which a container can't show.
RUN pip install --no-cache-dir "pypdf>=4.0" "anthropic>=0.70"

COPY main.py ./
COPY jobhunter ./jobhunter
COPY data ./data
COPY examples ./examples

# Run as an ordinary user. /data holds the profile, resumes, job database and letters.
RUN useradd --create-home --uid 1000 jobhunter \
    && mkdir -p /data && chown jobhunter:jobhunter /data
USER jobhunter
VOLUME ["/data"]

EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/' % os.environ['JOBHUNTER_PORT'], timeout=4)"

ENTRYPOINT ["python", "main.py"]
CMD ["serve"]
