# Карта терминов: ТЗ → код

Как термины из [ТЗ](spec.md) называются в коде и где лежат. Пути взяты из структуры в [AGENTS.md](../AGENTS.md), раздел 2; корень Python-пакета — `backend/src/alert_hub/`.
Код ещё не написан: это целевые имена. Если имя в коде меняется, сначала правится эта таблица.

## Доменные понятия

| Термин ТЗ | Имя в коде | Где | Ссылка на ТЗ |
| --- | --- | --- | --- |
| Алерт (инцидент) | `Alert` | `domain/models/`, `domain/alerts/` | 2, 4.6, 6.1 |
| Статус алерта | `AlertStatus` (Enum: `created`, `notified`, `acknowledged`, `escalated`, `resolved`, `auto_resolved`) | `domain/alerts/` | 4.6 |
| Тип алерта | `AlertType` (справочник), `type_code` | `domain/models/`, `adapters/db/directories.py` | 6.1 |
| Критичность | `Severity` (Enum), `default_severity` | `domain/models/` | 4.1 |
| Ключ дедупликации алерта | `Alert.dedup_key` | `domain/alerts/` | FR-14, FR-17; AGENTS 4.1 |
| Опоздавший алерт | `Alert.late` | `domain/models/` | FR-13 |
| Снимок критериев | `Alert.criteria_snapshot` | `domain/models/` | 6.1 |
| Получатель (assignment) | `AlertAssignment` | `domain/models/`, `domain/alerts/` | 2, 4.7, 6.1 |
| Статус получателя | `AssignmentStatus` (Enum: `pending`, `timed_out`, `acknowledged`, `in_progress`, `resolved`, `reassigned`, `rejected`) | `domain/alerts/` | 4.7; AGENTS 4.5 |
| Реакция | `Reaction` (Enum: `acknowledged`, `in_progress`, `resolved`, `reassigned`, `rejected`, `help_requested`) | `domain/alerts/` | FR-31, FR-43; AGENTS 4.5 |
| Политика закрытия | `ClosingPolicy` (Enum: `all_required`, `any`) | `domain/alerts/` | FR-32 |
| Авто-закрытие | `auto_resolve`, `AlertType.auto_resolve_window_sec` | `domain/alerts/` | 2, FR-1…FR-10 |
| Эскалация | `EscalateAssignment` (use case), `EscalationScheduler` | `application/`, `workers/` | 4.4, 7.4 |
| Таймер эскалации | `escalation_jobs` (таблица) | `adapters/db/` | NFR-5; AGENTS 3.5 |
| SLA | `RecipientRule.sla_sec`, `AlertAssignment.sla_deadline` | `domain/models/` | 2, FR-41 |
| Уровень эскалации | `level` | `RecipientRule`, `AlertAssignment` | FR-41 |
| Матрица получателей | `RecipientRule` | `domain/models/`, `adapters/db/directories.py` | FR-30 |
| Журнал алерта | `AlertTimeline` (только добавление) | `domain/models/`, `adapters/db/alerts.py` | 3.2 (Journal), 6.2 |
| Правило контроля | `Rule` (Protocol), один класс на правило | `domain/rules/` | 3.2, 3.3, 4.1 |
| Гистерезис | `hysteresis` (параметры правила из справочника) | `domain/rules/` | 2, FR-1 |
| Справочник | `Directory`, эндпоинт `/directories/{name}` | `api/v1/routers/directories.py` | 6.2, 7.1, FR-11 |

## Рейс, трекер, данные PFT

| Термин ТЗ | Имя в коде | Где | Ссылка на ТЗ |
| --- | --- | --- | --- |
| Рейс | `Trip` | `domain/models/` | 2, 5.6, 6.1 |
| Критерии рейса (камера) | `TripCriteria` | `domain/models/` | 4.1.1, 6.1 |
| Камера | `compartment` (1–3) | везде | 4.1.1, 5.2 |
| Режим установки | `ReeferMode` (Enum: `continuous`, `auto`) | `domain/models/` | FR-1b, 4.1.1 |
| Геозона погрузки/выгрузки | `Geofence` (`kind`: `loading`, `unloading`) | `domain/models/` | FR-2, 5.6 |
| Ответственный по рейсу | `TripResponsible` | `domain/models/` | 6.1 |
| Перецепка (прицеп — период) | `TripUnitPeriod`, таблица `trip_unit_periods` | `domain/models/`, `adapters/db/trips.py` | 5.7; AGENTS 4.4 |
| Привязка показания к рейсу | `Binding` | `domain/binding/` | 3.2 |
| Трекер (unit) | `Unit`, `unit_id` | `domain/models/` | 2, 6.1 |
| Режим обслуживания | `Unit.maintenance_mode` | `domain/models/` | FR-16 |
| seq | `seq`, `UnitSequence.last_seq` | `domain/models/` | 2, 5.1; AGENTS 4.3 |
| Последние данные датчика | `LastSeen` | `domain/models/`, `adapters/cache/` | 6.1, 6.2 |
| Контроль seq | `SequenceTracker` | `application/` | 5.3 |
| Дозапрос пропусков | `GapRecovery` | `application/`, `adapters/pft/` | 5.3 |
| Сверка с PFT | `Reconciler` | `application/`, `workers/` | 5.4 |
| Приём данных | `Ingestion`, `ProcessTelemetry` (use case) | `application/`, `adapters/broker/` | 3.2, 5.3 |
| Контроль молчания | `Liveness` | `domain/liveness/` | 3.2, FR-7…FR-10 |
| Heartbeat PFT | `pft.heartbeat` | `adapters/broker/` | 5.1, FR-7 |
| Конверт сообщения PFT | `TelemetryEnvelope` | `contracts/pft-telemetry.schema.json` | 5.2 |
| Время на устройстве / приёма | `recorded_at` / `received_at` | везде | FR-12, 5.2 |
| Обработанное сообщение | `ProcessedMessage` | `adapters/db/ingestion.py` | 6.2, NFR-2 |
| Dead letter queue | `DLQ` | `adapters/broker/` | 2, 5.2 |
| TmsBridge | `tms_bridge` (отдельный сервис) | `tms_bridge/` | 5.10 |
| События рейса | `trip.opened`, `trip.updated`, `trip.closed`, `order.cancelled` | `adapters/broker/` | 5.7 |

## Люди, уведомления, API

| Термин ТЗ | Имя в коде | Где | Ссылка на ТЗ |
| --- | --- | --- | --- |
| Сотрудник | `Employee` (ключ — табельный номер `TABN`) | `domain/models/` | 5.9, 6.1 |
| ID сотрудника во внешней системе | `ExternalIdentity` | `domain/models/` | 3.2 (Identity), 5.9 |
| Канал уведомлений | `NotificationChannel` (Protocol), один файл на канал | `adapters/channels/` | 3.3, FR-50 |
| Попытка доставки | `Delivery` | `domain/models/`, `adapters/db/` | FR-52 |
| Шаблон уведомления | `NotificationTemplate` (справочник) | `domain/models/` | FR-53 |
| Резервный канал | `fallback_channel` | `application/` | FR-51 |
| Ссылка реакции | `ReactionLink` (хранится `token_hash`) | `domain/models/`, `adapters/db/` | FR-33, FR-34 |
| Клиент API | `ApiClient` (хранится `key_hash`, `scopes`) | `domain/models/`, `api/` | 7.2 |
| Webhook | `WebhookSubscription`, канал `webhook` | `adapters/channels/webhook.py` | 7.1, 7.2 |
| Проверка рейса | `POST /checks/trip`, `CheckTripDocuments` (use case) | `api/v1/routers/checks.py`, `application/` | FR-20 |
| Хранилище документов | `DocumentsPort` | `adapters/documents/` | 5.8 |
| Ключ идемпотентности | `Idempotency-Key` | `api/`, `adapters/cache/` | 7.2, NFR-2 |
