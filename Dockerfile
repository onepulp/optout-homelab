FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY upstream ./upstream
COPY wrapper ./wrapper
COPY docs ./docs
COPY .upstream_commit .

ENV FDB_HOME=/data
RUN mkdir -p /data

EXPOSE 8080
CMD ["uvicorn", "wrapper.dashboard:app", "--host", "0.0.0.0", "--port", "8080"]
