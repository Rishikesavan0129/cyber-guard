FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DEFAULT_TIMEOUT=300 PIP_RETRIES=10 PIP_NO_CACHE_DIR=1
WORKDIR /srv
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt requirements-ml.txt ./
RUN pip install -r requirements.txt
RUN pip install -r requirements-ml.txt
COPY app app
COPY dashboard dashboard
COPY config config
RUN useradd -m appuser && chown -R appuser /srv
USER appuser
EXPOSE 8000 8501
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
