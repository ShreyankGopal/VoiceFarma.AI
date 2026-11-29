FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY requirements.docker.txt .
RUN pip install --no-cache-dir -r requirements.docker.txt \
 && pip install --no-cache-dir emergentintegrations --extra-index-url https://d33sy5i8bnduwe.cloudfront.net/simple/
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini server.py ./
COPY tests ./tests
RUN useradd -m vf && mkdir -p /data/storage && chown -R vf /data /srv
USER vf
EXPOSE 8001
HEALTHCHECK --interval=15s --timeout=5s --retries=5 CMD curl -fs http://localhost:8001/api/health || exit 1
# Migrate (owner role) -> seed synthetic data -> serve (RLS-restricted app role)
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && uvicorn server:app --host 0.0.0.0 --port 8001"]
