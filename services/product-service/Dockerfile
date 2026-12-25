FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

# Last, so building another version reuses every layer above.
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION

USER 1000
EXPOSE 8000
# One process per pod keeps the Prometheus counters correct; replicas add capacity.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "8", "--no-control-socket", "app:app"]
