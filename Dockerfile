FROM python:3.13.11-slim AS dependencies
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PORT=8765
WORKDIR /srv
COPY app/requirements.lock .
RUN python -m pip install --no-deps --index-url https://download.pytorch.org/whl/cpu torch==2.9.0+cpu \
    && python -m pip install -r requirements.lock && python -m pip check
FROM dependencies
RUN useradd --create-home --uid 1000 planner
COPY app/ .
USER planner
RUN python manage.py check
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/health',timeout=4).close()"
CMD ["python","serve.py"]
