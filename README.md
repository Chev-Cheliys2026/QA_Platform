# QA Uz

QA Uz — платформа практической проверки QA-навыков: навык → задание → отправка → оценка → evidence. S0 содержит только воспроизводимое окружение, каркасы API и web, i18n, наблюдаемость и CI; продуктовые потоки начинаются в следующих спринтах.

## Быстрый запуск (WSL2)

Требования: Windows 11, WSL2 и Docker Desktop с включённой WSL integration. Репозиторий рекомендуется держать в файловой системе WSL (`~/src/qa-uz`), чтобы избежать медленного bind mount с `/mnt/c`. `.gitattributes` сохраняет LF для shell-скриптов и конфигурации контейнеров.

```bash
cp .env.example .env
docker compose up --build --wait
docker compose exec -T api python manage.py check_celery
docker compose ps
```

После запуска: web — `http://localhost:3000`, API health — `http://localhost:8000/api/v1/health`, Shop Lab — `http://localhost:8080`, Mailpit — `http://localhost:8025`, S3 endpoint — `http://localhost:9000`.

Остановка: `docker compose down`. Удаление локальных данных выполняется только явно: `docker compose down --volumes`.

## Проверки

Актуальные команды setup/run/test/lint/typecheck/migrate перечислены в `AGENTS.md`. CI повторяет их на чистой PostgreSQL, сверяет OpenAPI, выполняет реальную Celery health-задачу, dependency audit, формирует CycloneDX SBOM и сканирует git на секреты.

## Зафиксированные версии

Версии сверены 2026-11-15 с официальными release pages/registries и закреплены в Dockerfile, compose, lockfiles и CI.

| Слой | Версия |
|---|---|
| Python | 3.14.2 |
| Django | 5.2.19 LTS |
| Django REST Framework | 3.18.3 |
| Celery | 5.7.0 |
| Node.js / npm | 26.13.1 LTS / 11.20.0 |
| Next.js / React | 16.4.6 / 19.3.1 |
| TypeScript | 6.0.3 |
| Tailwind CSS | 4.3.5 |
| PostgreSQL | 18.7-bookworm |
| Redis | 8.10.3-alpine3.23 |
| Garage (S3-compatible) | 2.5.0 |
| Mailpit | 1.33.1 |
| Docker Engine / Compose, проверенные локально | 29.8.0 / 5.5.1 |
| GitHub Actions | checkout 7.0.1; setup-python 7.1.0; setup-node 7.1.0; upload-artifact 7.0.2 |
| Gitleaks | 8.30.1 |

Полный Python-граф закреплён в `apps/api/requirements.lock`, npm-граф — в `apps/web/package-lock.json`. Источники: официальные страницы [Django 5.2 LTS](https://docs.djangoproject.com/en/5.2/releases/5.2/), [Node.js releases](https://nodejs.org/en/about/previous-releases), [Next.js support policy](https://nextjs.org/support-policy), official Docker images [PostgreSQL](https://hub.docker.com/_/postgres) и [Redis](https://hub.docker.com/_/redis), [Garage quick start](https://garagehq.deuxfleurs.fr/documentation/quick-start/), [Mailpit releases](https://github.com/axllent/mailpit/releases).

## Обоснование прямых зависимостей

| Зависимость | Зачем в S0 |
|---|---|
| Django, DRF, psycopg | HTTP/API-каркас и PostgreSQL по ADR-0001 |
| drf-spectacular | генерируемый и проверяемый OpenAPI-контракт |
| Celery, redis | фоновые задачи и проверяемый worker по архитектуре проекта |
| ruff, mypy, django-stubs, DRF stubs | lint и строгая типизация Python |
| import-linter | автоматический запрет импорта моделей между контекстами |
| pytest, pytest-django | API-регрессии и проверки наблюдаемости |
| pip-audit | аудит Python-зависимостей и CycloneDX SBOM |
| Next.js, React | web-каркас по ADR-0001 |
| TypeScript, ESLint, eslint-config-next | строгие типы и lint web-кода |
| Tailwind CSS, PostCSS | дизайн-токены и utility build без runtime-зависимости |
| Vitest, Testing Library, jsdom | тесты i18n и пользовательского поведения компонентов |
| PostgreSQL, Redis | основное хранилище и очереди/кэш по ADR-0001 |
| Garage | поддерживаемое локальное S3-совместимое хранилище вместо неподдерживаемого MinIO Community container image |
| Mailpit | локальный SMTP-приёмник без внешней отправки писем |
| Gitleaks | CI-проверка отсутствия секретов |

Транзитивные зависимости отдельно не выбираются: их точные версии фиксируют lockfiles. Новая зависимость требует заполнить раздел «Зависимости» в PR-шаблоне.

## Ограничения S0

Значения в `.env.example` предназначены только для локальной разработки и не являются секретами. Юридические тексты, реальные провайдеры, production hosting, продуктовые данные и функции S1+ не входят в S0. Узбекские строки требуют вычитки носителем согласно `docs/open-questions.md`.
