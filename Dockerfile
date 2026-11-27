FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY hyperwhale ./hyperwhale
RUN mkdir -p /app/data
ENV DATABASE_PATH=/app/data/hyper_whale.db
CMD ["python", "-m", "zara.bot"]
