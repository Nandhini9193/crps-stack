# The ML jobs are batch, not a service. Build this image and run individual
# commands against it, or schedule them with cron / Airflow / Prefect.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python", "score.py"]
