# QA Uz

## Продолжение разработки

Новый разработчик или новая сессия начинает с [`docs/HANDOFF.md`](docs/HANDOFF.md). Там зафиксированы фактическое состояние `main`, открытые gates, обязательный порядок чтения и следующий этап PX1. Обновлённая продуктовая программа находится в [`docs/product/PRODUCT_EVOLUTION_PLAN.md`](docs/product/PRODUCT_EVOLUTION_PLAN.md). Не начинайте заново S0–S8 и не принимайте будущие пункты плана за реализованные требования.

QA Uz — платформа практической проверки QA-навыков: навык → задание → отправка → оценка → evidence. S2 добавляет профиль кандидата, управляемую видимость, ограниченные по времени grants и паспорт навыков без сводного процента.

## Быстрый запуск (WSL2)

Требования: Windows 11, WSL2 и Docker Desktop с включённой WSL integration. Репозиторий рекомендуется держать в файловой системе WSL (`~/src/qa-uz`), чтобы избежать медленного bind mount с `/mnt/c`. `.gitattributes` сохраняет LF для shell-скриптов и конфигурации контейнеров.

```bash
cp .env.example .env
docker compose up --build --wait
docker compose exec -T api python manage.py check_celery
docker compose ps
```

После запуска: платформа — `http://app.localhost`, Shop Lab — `http://lab.localhost`, API health — `http://localhost:8000/api/v1/health`, Mailpit — `http://localhost:8025`, S3 endpoint — `http://localhost:9000`. Платформа и лаборатория идут через один локальный порт, но разные host names; cookie платформы host-only и не передаётся lab-host.

В WSL2 команды выполняются из каталога репозитория на смонтированном диске Windows. Docker Desktop должен иметь включённую WSL integration; затем `docker compose up --build --wait` поднимает gateway на порту 80. Для проверки S3: `docker compose --profile checks run --build --rm lab-e2e`, `python scripts/scan_lab_leaks.py` и `sh scripts/chaos_lab_cleanup.sh`.

Остановка: `docker compose down`. Удаление локальных данных выполняется только явно: `docker compose down --volumes`.

## Проверки

Актуальные команды setup/run/test/lint/typecheck/migrate перечислены в `AGENTS.md`. CI повторяет их на чистой PostgreSQL, сверяет OpenAPI, выполняет реальную Celery health-задачу, dependency audit, формирует CycloneDX SBOM и сканирует git на секреты.

Privacy-сценарий S2 запускается отдельно в headless Chromium:

```bash
docker compose --profile checks run --build --rm privacy-e2e
```

Он создаёт только demo-аккаунт через локальный Mailpit и проверяет SSR/404, немедленное закрытие ссылки, `noindex`, отсутствие email и раздельные категории паспорта. Токен подтверждения не печатается.

## Зафиксированные версии

Версии сверены 2026-11-15 с официальными release pages/registries и закреплены в Dockerfile, compose, lockfiles и CI.

| Слой | Версия |
|---|---|
| Python | 3.14.2 |
| Django | 5.2.19 LTS |
| Django REST Framework | 3.18.3 |
| Celery | 5.7.0 |
| argon2-cffi / cryptography | 25.1.0 / 50.0.2 |
| Node.js / npm | 26.13.1 LTS / 11.20.0 |
| Next.js / React / React Query | 16.4.6 / 19.3.1 / 5.107.1 |
| TypeScript | 6.0.3 |
| Tailwind CSS | 4.3.5 |
| PostgreSQL | 18.7-bookworm |
| Redis | 8.10.3-alpine3.23 |
| Garage (S3-compatible) | 2.5.0 |
| Mailpit | 1.33.1 |
| Docker Engine / Compose, проверенные локально | 29.8.0 / 5.5.1 |
| GitHub Actions | checkout 7.0.1; setup-python 7.1.0; setup-node 7.1.0; upload-artifact 7.0.2 |
| Gitleaks | 8.30.1 |
| Playwright Python (только e2e) | 1.65.2; образ `mcr.microsoft.com/playwright/python:v1.65.2-noble` |

Полный Python-граф закреплён в `apps/api/requirements.lock`, npm-граф — в `apps/web/package-lock.json`, e2e-граф — в `apps/web/e2e/requirements.lock`. Источники: официальные страницы [Django 5.2 LTS](https://docs.djangoproject.com/en/5.2/releases/5.2/), [Node.js releases](https://nodejs.org/en/about/previous-releases), [Next.js support policy](https://nextjs.org/support-policy), registries [argon2-cffi](https://pypi.org/project/argon2-cffi/), [cryptography](https://pypi.org/project/cryptography/), [Playwright 1.65.2](https://pypi.org/project/playwright/1.65.2/) и [React Query](https://www.npmjs.com/package/@tanstack/react-query), official Docker images [PostgreSQL](https://hub.docker.com/_/postgres) и [Redis](https://hub.docker.com/_/redis), [Microsoft Playwright registry](https://mcr.microsoft.com/product/playwright), [Garage quick start](https://garagehq.deuxfleurs.fr/documentation/quick-start/), [Mailpit releases](https://github.com/axllent/mailpit/releases).

## Обоснование прямых зависимостей

| Зависимость | Зачем |
|---|---|
| Django, DRF, psycopg | HTTP/API-каркас и PostgreSQL по ADR-0001 |
| drf-spectacular | генерируемый и проверяемый OpenAPI-контракт |
| Celery, redis | фоновые задачи и проверяемый worker по архитектуре проекта |
| argon2-cffi 25.1.0 | Argon2id-хэширование паролей по AUTH-001; стандартный backend Django требует отдельный пакет |
| cryptography 50.0.2 | аутентифицированное шифрование TOTP secret отдельным ключом по AUTH-008 |
| ruff, mypy, django-stubs, DRF stubs | lint и строгая типизация Python |
| import-linter | автоматический запрет импорта моделей между контекстами |
| pytest, pytest-django | API-регрессии и проверки наблюдаемости |
| pip-audit | аудит Python-зависимостей и CycloneDX SBOM |
| Next.js, React | web-каркас по ADR-0001 |
| React Query 5.107.1 | единый lifecycle клиентских auth-запросов и явные pending/error/success состояния; требуется правилами `apps/web/AGENTS.md` |
| TypeScript, ESLint, eslint-config-next | строгие типы и lint web-кода |
| Tailwind CSS, PostCSS | дизайн-токены и utility build без runtime-зависимости |
| Vitest, Testing Library, jsdom | тесты i18n и пользовательского поведения компонентов |
| PostgreSQL, Redis | основное хранилище и очереди/кэш по ADR-0001 |
| Garage | поддерживаемое локальное S3-совместимое хранилище вместо неподдерживаемого MinIO Community container image |
| Mailpit | локальный SMTP-приёмник без внешней отправки писем |
| Gitleaks | CI-проверка отсутствия секретов |
| Playwright Python 1.65.2 | реальный Chromium-тест SSR и cache/privacy-переходов PROF-002/PRIV-003; изолирован в e2e-образе и не входит в production API |

Транзитивные зависимости отдельно не выбираются: их точные версии фиксируют lockfiles. Новая зависимость требует заполнить раздел «Зависимости» в PR-шаблоне.

## Ограничения S1–S2

Значения в `.env.example` предназначены только для локальной разработки и не являются секретами. Доставка писем проверяется только через Mailpit. Выбор production email provider/domain — `VERIFY-EXTERNAL` (Q-10), юридические шаблоны — `LEGAL-REVIEW-REQUIRED`, production-проверка утёкших паролей — Q-18. Узбекские строки требуют вычитки носителем.

Переводы таксономии и интерфейса S2 требуют вычитки носителями (Q-20). Режим `employers` и grants следуют безопасному допущению Q-19/ADR-0008 до продуктового подтверждения.
