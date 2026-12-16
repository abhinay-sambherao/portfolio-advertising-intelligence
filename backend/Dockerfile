FROM python:3.11-slim
WORKDIR /app
COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY backend /app/backend
COPY data/warehouse.duckdb /app/data/warehouse.duckdb
COPY data/silver/quality_report.json /app/data/silver/quality_report.json
COPY data/gold/ml_evaluation.json /app/data/gold/ml_evaluation.json
COPY data/gold/engine_benchmark.json /app/data/gold/engine_benchmark.json
ENV DUCKDB_PATH=/app/data/warehouse.duckdb
WORKDIR /app/backend
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
