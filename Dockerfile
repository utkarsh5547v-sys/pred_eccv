# One image runs both services: the API and the Streamlit dashboard.
# docker-compose.yml starts it twice with a different command each time.
#
# Python 3.12 on purpose. The numba and llvmlite packages that SHAP depends on have the
# most reliable wheels there. Your models are saved in XGBoost's JSON format, so they load
# fine regardless of which Python version trained them.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# XGBoost needs the OpenMP runtime library, which the slim image doesn't include.
# Without it the app crashes on startup with "libgomp.so.1: cannot open shared object file".
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Run as a normal user instead of root.
RUN useradd --create-home --uid 1000 app

WORKDIR /app

# Install dependencies BEFORE copying the code. Docker caches this step, so changing a
# source file doesn't reinstall everything. Only changing requirements-docker.txt does.
COPY requirements-docker.txt .
RUN pip install -r requirements-docker.txt

COPY src/ ./src/
COPY models/ ./models/

# Where the API stores scored uploads. docker-compose mounts a volume here so results
# survive restarts. Created and owned by the app user so that volume is writable.
RUN mkdir -p /app/data/processed/uploads && chown -R app:app /app

USER app

EXPOSE 8000 8501

# Default command: the API. docker-compose overrides this for the dashboard.
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
