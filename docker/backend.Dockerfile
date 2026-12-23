FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi uvicorn python-multipart pymupdf olefile httpx "pydantic>=2"
COPY backend/src /app/src
ENV PYTHONPATH=/app/src PYTHONUNBUFFERED=1
EXPOSE 8015
CMD ["uvicorn", "notice_analyzer.web:app", "--host", "0.0.0.0", "--port", "8015"]
