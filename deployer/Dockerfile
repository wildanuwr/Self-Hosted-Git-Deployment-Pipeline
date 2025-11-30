FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
RUN mkdir -p /var/www

USER root
CMD ["python", "app.py", "--host", "0.0.0.0", "--port", "9000"]
