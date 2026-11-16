FROM mcr.microsoft.com/playwright/python:v1.65.2-noble

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY apps/web/e2e/requirements.lock /tmp/requirements.lock
RUN python -m pip install --no-cache-dir -r /tmp/requirements.lock
COPY apps/web/e2e/test_profile_privacy.py ./test_profile_privacy.py

CMD ["python", "test_profile_privacy.py"]
