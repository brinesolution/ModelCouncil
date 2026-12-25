FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN python -m pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
COPY simulation /app/simulation
# Without the trait workbooks the API silently falls back to a simpler population.
COPY data/traits /app/data/traits
COPY data/calibration /app/data/calibration

EXPOSE 8011

CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8011"]
