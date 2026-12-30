FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY api/requirements.txt .
RUN pip --timeout 180 --retries 10 install --no-cache-dir -r requirements.txt
COPY api/ /srv/
COPY db/ /srv/db/
EXPOSE 8000
CMD ["sh", "-c", "python seed_local.py --if-empty && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
