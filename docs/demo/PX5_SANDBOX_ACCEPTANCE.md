# Проверка первого тренажёра PX5 на тестовом стенде

[План](../design/PX5_CLARIFYING_QUESTION_TRAINER_PLAN.md) и [ADR-0018](../adr/0018-versioned-trainer-attempts.md) описывают LRN-004–006. Тестовый тренажёр доступен из урока требований только при явном включении стенда. API также требует DEBUG и подтверждённый адрес с доменом `example.invalid`.

```sh
PX5_TRAINER_SANDBOX=true docker compose up -d --build --wait postgres redis mail api worker beat web shop-lab gateway
PX5_TRAINER_SANDBOX=true docker compose --profile checks run --build --rm lab-e2e python test_trainer_px5.py
docker compose exec -T api pytest tests/test_trainer_px5.py tests/test_candidate_closure_s7.py
```

В CI Compose использует отдельные синтетические данные. Перенос занятия и бронь библиотечного места проверяются одной реализацией. Сценарий проверяет управление с клавиатуры, видимый фокус, reload, историю, три локали, ширины 320 и 1440 CSS px и эквивалент reflow при 200%. API-тесты проверяют параллельный старт и отправку, повтор ответа, чужой идентификатор, выгрузку и удаление. CI сохраняет кадры пустой истории, ошибки и обратной связи при 320 и 1440 CSS px в артефакте `trainer-screenshots`. PX4 сохраняет отдельное визуальное сравнение.

Ручная методическая проверка, вычитка носителем и прогон скринридера остаются отдельными. Условия хранения для реальных аккаунтов — Q-33, `LEGAL-REVIEW-REQUIRED`.
