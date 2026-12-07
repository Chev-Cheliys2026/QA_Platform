# Приёмка PX3. Первая миссия

## Путь гостя

1. Гость проверяет отмену за 49 и 48 часов. Обе подачи используют один набор результатов и один переход. Переключение подачи после первой проверки сохраняет её результат и не открывает регистрацию раньше второй проверки. Результат одинаков в обоих порядках проверок.
2. После двух проверок показано наблюдение о списании на границе. Объяснение рядом с переходом указывает, что лаборатория — отдельное задание с правилом 24 часов. Кандидат выводит ожидаемый результат из нового правила.
3. Завершение сохраняется при возврате из регистрации и в новой вкладке этого браузера. Ошибочная ссылка показывает сообщение и переход к повторной отправке. Регистрация отправляет письмо в Mailpit. Тест открывает путь и фрагмент из доставленного письма на локальном origin приложения. Попытка входа после открытия ссылки, но до нажатия кнопки подтверждения, возвращает 401. Только после нажатия кнопки и обычного входа кандидат попадает в кабинет.
4. Без маркера кабинет предлагает штатный старт. Маркер `qa_uz_booking_demo=completed` добавляет контекст о пройденном демо. Начатый урок, черновик и возврат на доработку имеют приоритет. Маркер не содержит иных данных и не открывает паспорт гостю.
5. Паспорт нового кандидата пуст сразу после входа. Затем кандидат читает правило 24 часов и проверяет 23, 24 и 25. Сервер подтверждает трассу отчёта, но после отправки отчёта паспорт остаётся пустым. Возврат на доработку также не создаёт подтверждение. После принятия независимым ревьюером появляется одно активное подтверждение платформы с навыком `requirements-analysis`.

## Снимки и доступность

| Подача | 320 px | 1440 px |
|---|---|---|
| Сюжет | [Телефон](../../apps/web/e2e/visual-baselines/landing-story-phone.png) | [Десктоп](../../apps/web/e2e/visual-baselines/landing-story-desktop.png) |
| Рабочая задача | [Телефон](../../apps/web/e2e/visual-baselines/landing-demo-phone.png) | [Десктоп](../../apps/web/e2e/visual-baselines/landing-demo-desktop.png) |

Снимки в таблице показывают завершённое демо в узбекской локали. В визуальную регрессию также входят начальное состояние демо, регистрация с контекстом миссии, лаборатория и оба состояния кабинета. Браузерная проверка также переключает русский и английский и сверяет названия подачи, найденное расхождение, продолжение и название навыка. Enter и Space запускают проверку и переключают подачу. Тест проверяет видимый фокус на переключателе. Масштаб 200% проверяется через эквивалент reflow в Chromium: 720×450 CSS px при device scale 2 для исходных 1440×900. Отдельно проверен масштаб 200% через меню Chromium. В узбекской версии обе проверки выполнены клавишей Enter, фокус виден, наблюдение доступно, а ширина содержимого совпала с шириной области просмотра (582 CSS px). Автоматическая проверка также включает reduced motion. Исследование с реальными новичками отложено.

7 декабря 2026 года ручная проверка в Windows-браузере с классической вертикальной полосой прокрутки обнаружила горизонтальное переполнение при 320×800: `innerWidth=320`, `clientWidth=305`, `scrollWidth=320`. Причиной был `min-width: 320px` у `body`. После удаления минимальной ширины главная, Story, Professional и регистрация дали `innerWidth=320`, `clientWidth=305`, `scrollWidth=305`; контент не обрезан, горизонтальной полосы нет. Visual regression теперь временно резервирует `scrollbar-gutter: stable`, проверяет, что gutter действительно занял место, и требует `scrollWidth <= clientWidth`. Эталоны не изменились.

## Команды проверок

Веб-проверки из корня репозитория:

```sh
npm --prefix apps/web run lint
npm --prefix apps/web run typecheck
npm --prefix apps/web test
npm --prefix apps/web run build
```

Локально прошли lint, typecheck, 17 веб-тестов и production-сборка Next.js. Сквозной прогон прошёл от письма до подтверждения навыка, включая возврат на доработку и сценарий QA Lead.

В GitHub CI используются команды из [workflow](../../.github/workflows/ci.yml). Для повторения ключевых проверок на отдельном тестовом стенде:

```sh
docker compose up -d --build --wait postgres redis mail api worker beat web shop-lab gateway
docker compose --profile checks run --build --rm privacy-e2e
docker compose --profile checks run --build --rm lab-e2e
booking_email="booking-manual-$(date +%s)@example.invalid"
screenshots="$(mktemp -d)"
docker compose --profile checks run --rm -e BOOKING_E2E_EMAIL="$booking_email" \
  -e BOOKING_SCREENSHOTS=/screenshots -v "$screenshots:/screenshots" \
  lab-e2e python test_booking_journey.py
docker compose exec -T -e BOOKING_E2E_EMAIL="$booking_email" api python manage.py shell \
  < scripts/verify_booking_journey_trace.py
docker compose --profile checks run --rm \
  -v "$screenshots:/screenshots" -v "$PWD/apps/web/e2e/visual-baselines:/baselines:ro" \
  lab-e2e python visual_snapshots.py /screenshots /baselines
actors="$(docker compose exec -T api python manage.py shell -v 0 < apps/api/fixtures/seed_booking_review_actors.py)"
printf '%s' "$actors" | docker compose --profile checks run --rm -T -e BOOKING_E2E_EMAIL="$booking_email" \
  lab-e2e python test_booking_review.py
```

## За рамками PX3

Первая миссия использует существующие регистрацию, жизненный цикл токенов, прогресс, лабораторию, оценки и паспорт. Программа PX4, перенос незавершённого урока между сеансами, новые лаборатории, аналитика, боевой SMTP, новые зависимости и модели бэкенда остаются за рамками. До начала PX4 нужна отдельная ручная приёмка и решение владельца.
