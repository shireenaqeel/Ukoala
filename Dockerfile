FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY pyproject.toml run.py docker-entrypoint.sh ./
COPY src ./src
RUN python -m compileall -q src
RUN useradd --create-home --uid 1000 koala && mkdir -p /data && chmod +x docker-entrypoint.sh

# Hosted mode: accounts on, everything that must survive a restart lives in /data
# (a mounted volume): accounts, each person's progress, and log-in sessions.
ENV KOA_ACCOUNTS=1 \
    KOA_DATA_DIR=/data \
    NICEGUI_STORAGE_PATH=/data/.nicegui \
    PORT=8080

EXPOSE 8080
ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["python", "run.py"]
