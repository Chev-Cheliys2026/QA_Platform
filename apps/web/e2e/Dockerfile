FROM node:26.13.1-bookworm-slim AS accessibility
WORKDIR /checks
COPY apps/web/e2e/package*.json ./
RUN npm ci --ignore-scripts --no-audit

FROM mcr.microsoft.com/playwright/python:v1.65.2-noble

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY apps/web/e2e/requirements.lock /tmp/requirements.lock
RUN python -m pip install --no-cache-dir -r /tmp/requirements.lock
COPY apps/web/e2e/*.py ./
COPY --from=accessibility /checks/node_modules/axe-core/axe.min.js ./axe.min.js
ENV AXE_SCRIPT=/app/axe.min.js

CMD ["python", "test_profile_privacy.py"]
