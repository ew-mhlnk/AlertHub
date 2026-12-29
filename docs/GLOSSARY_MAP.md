# Карта терминов: ТЗ → код

Как термины из [ТЗ](spec.md) называются в коде и где лежат. Пути взяты из структуры в [AGENTS.md](../AGENTS.md), раздел 2; корень Python-пакета — `backend/src/alert_hub/`.
С этапа 0 часть имён уже есть в коде (перечисления, модели, порты), остальные — целевые. Если имя в коде меняется, сначала правится эта таблица.

## Доменные понятия

| Термин ТЗ | Имя в коде | Где | Ссылка на ТЗ |
| --- | --- | --- | --- |
| Алерт (инцидент) | `Alert` | `domain/models/`, `domain/alerts/` | 2, 4.6, 6.1 |
| Статус алерта | `AlertStatus` (Enum: `created`, `notified`, `acknowledged`, `escalated`, `resolved`, `auto_resolved`) | `domain/alerts/` | 4.6 |
| Способ закрытия | `Alert.resolution` (Enum: `policy`, `auto`, `manual`) | `domain/alerts/` | AGENTS 4, п. 10 |
| Ручное закрытие | `CloseAlertManually` (use case), событие `closed_manually` | `application/use_cases/` | AGENTS 4, п. 10 |
| Технический алерт | `AlertType` с кодом `TECH-*` (`TECH-DLQ`, `TECH-GAP`, `TECH-TRIP-UNIT`, `TECH-EMPLOYEE`, `TECH-DELIVERY`, `TECH-DOCS`); открывает `RaiseTechnicalAlert` | `adapters/db/directories.py`, `application/use_cases/raise_technical_alert.py` | 5.2, 5.9; AGENTS 4, п. 1 |
| Доказательства нарушения | `AlertEvidence` (только добавление) | `domain/models/`, `adapters/db/alert_journal.py` | AGENTS 4, п. 16 |
| Тип алерта | `AlertType` (справочник), `type_code` | `domain/models/`, `adapters/db/directories.py` | 6.1 |
| Группа типа алерта | `AlertCategory` (Enum: `cargo`, `documents`, `order`, `link`, `service`), поле `alert_types.category`; по ней делятся вкладки и списки консоли | `domain/models/enums.py` | 4.1 |
| График к алерту по температуре | `ShowAlertEvidence` (`GET /api/v1/alerts/{id}/evidence`): показания, норма, точка срабатывания, место | `application/use_cases/show_alert_evidence.py`, `domain/rules/evidence_norm.py` | FR-1, FR-1a, FR-2 |
| Критичность | `Severity` (Enum), `default_severity` | `domain/models/` | 4.1 |
| Ключ дедупликации алерта | `Alert.dedup_key`, шаблон `AlertType.dedup_template` | `domain/alerts/` | FR-14, FR-17; AGENTS 4.1 |
| Опоздавший алерт | `Alert.late` | `domain/models/` | FR-13 |
| Политика опоздавших алертов | `LatePolicy` (Enum: `escalate_normally`, `notify_without_escalation`, `auto_resolve_with_report`), `AlertType.late_policy` | `domain/alerts/` | FR-13, 10.2; AGENTS 4.7 |
| Снимок критериев | `Alert.criteria_snapshot` | `domain/models/` | 6.1 |
| Получатель (assignment) | `AlertAssignment` | `domain/models/`, `domain/alerts/` | 2, 4.7, 6.1 |
| Статус получателя | `AssignmentStatus` (Enum: `pending`, `timed_out`, `acknowledged`, `in_progress`, `resolved`, `reassigned`, `rejected`) | `domain/alerts/` | 4.7; AGENTS 4.5 |
| Реакция | `Reaction` (Enum: `acknowledged`, `in_progress`, `resolved`, `reassigned`, `rejected`, `help_requested`) | `domain/alerts/` | FR-31, FR-43; AGENTS 4.5 |
| Политика закрытия | `ClosingPolicy` (Enum: `all_required`, `any`) | `domain/alerts/` | FR-32 |
| Авто-закрытие | `auto_resolve`, `AlertType.auto_resolve_window_sec` | `domain/alerts/` | 2, FR-1…FR-10 |
| Эскалация | `EscalateAssignment` (use case: следующий уровень по SLA, `help_requested`, общему `rejected`), `EscalationReason`, `next_level_rules`, `all_required_rejected`; отметка `AlertAssignment.escalated_at` не даёт добавить уровень дважды | `application/use_cases/escalate_assignment.py`, `escalation_targets.py`, `domain/alerts/escalation.py` | 4.4, 7.4; FR-40…FR-43; AGENTS 4, п. 5 |
| EscalationScheduler | Таймер SLA — строка `scheduled_jobs` (`kind = escalation`, `dedup_key = escalation:{assignment_id}`); выполняет `RunEscalationJob` в отдельном цикле воркера уведомлений | `application/use_cases/escalation_jobs.py`, `run_escalation_job.py`, `workers/notifications.py` | 7.4; NFR-4, NFR-5 |
| Таймер эскалации и отложенные задачи | `scheduled_jobs` (таблица, поле `kind`) | `adapters/db/` | NFR-5; AGENTS 3.5, 3.10 |
| Кто назначается на роль | `AssignRecipients` (use case), `RoleResolver` (роль → сотрудники: `trip_responsibles` для водителя и менеджера, `role_assignments` с графиком дежурств для остальных, запасной вариант — `Employee.supervisor_id`), `RecipientDirectory` (порт) | `application/use_cases/assign_recipients.py`, `role_resolver.py`, `adapters/db/recipients.py` | FR-30; AGENTS 4, п. 11 |
| График дежурств | `DutySchedule`, `DutyShift`, `parse_duty_schedule` (поле `role_assignments.duty_schedule`: `{"timezone": "Europe/Minsk", "shifts": [{"weekdays": [1, 2, 3, 4, 5], "from": "08:00", "to": "20:00"}]}`) | `domain/notifications/duty_schedule.py` | AGENTS 4, п. 11 |
| Все уровни сразу (FR-3, FR-4) | `AlertType.notify_all_levels`, `starting_rules` | `domain/alerts/alert_type.py`, `domain/notifications/recipient_rule.py` | FR-42 |
| Маршрут алерта по late_policy | `Routing` (`normal`, `without_escalation`, `silent`), `routing_for` | `domain/alerts/late_policy.py` | FR-13; AGENTS 4, п. 7 |
| Тихое письмо при авто-закрытии | `follow_up_closed_alert` (отмена таймеров и отправок при любом закрытии), `TemplatePurpose.SILENT_RESOLVE`, `schedule_silent_resolve` | `application/use_cases/alert_close_follow_up.py`, `notification_jobs.py` | FR-44 |
| Матрица получателей | `RecipientRule` (справочник `recipient_rules`), `plan_assignments` — одно назначение на сотрудника | `domain/notifications/` | FR-30, FR-41 |
| SLA | `RecipientRule.sla_sec`, `AlertAssignment.sla_deadline` | `domain/models/` | 2, FR-41 |
| Ближайший срок ответа | `ResponseDeadline`, `current_deadline` (считается при чтении, в базе не хранится) | `domain/alerts/response_deadline.py` | FR-41 |
| Уровень эскалации | `level` | `RecipientRule`, `AlertAssignment` | FR-41 |
| Матрица получателей | `RecipientRule` | `domain/models/`, `adapters/db/directories.py` | FR-30 |
| Журнал алерта (модуль Journal) | `AlertTimeline` (только добавление) | `domain/journal/`, `adapters/db/alert_journal.py` | 3.2, 6.2 |
| Правило контроля | `Rule` (Protocol), один класс на правило | `domain/rules/` | 3.2, 3.3, 4.1 |
| Привязка показания к рейсу | `bind` → `TripBinding` (рейс, задание, окно) | `domain/binding/trip_binding.py` | 5.7; AGENTS 4, пп. 4, 8 |
| Повторный прогон после trip.opened | `ReevaluateTrip` | `application/use_cases/reevaluate_trip.py` | AGENTS 4, п. 20 |
| Гистерезис | `hysteresis` (параметры правила из справочника) | `domain/rules/` | 2, FR-1 |
| Справочник | `Directory`, эндпоинт `/directories/{name}` | `api/v1/routers/directories.py` | 6.2, 7.1, FR-11 |
| История изменений справочника | `DirectoryRevision` (только добавление), `Alert.directory_revision` | `adapters/db/directories.py` | AGENTS 4, п. 22 |
| Журнал действий администраторов | `AuditLog` (только добавление) | `adapters/db/audit.py` | AGENTS 4, п. 22 |
| Сроки хранения | справочник `retention_policies` | `adapters/db/directories.py` | AGENTS 4, п. 23 |

## Рейс, трекер, данные PFT

| Термин ТЗ | Имя в коде | Где | Ссылка на ТЗ |
| --- | --- | --- | --- |
| Рейс | `Trip`, ключ TMS `Trip.tms_trip_id` (= `TGREIS.KREIS`) | `domain/models/` | 2, 5.6, 6.1; AGENTS 4, п. 8 |
| Задание рейса (заказ в рейсе) | `TripLeg` (= `TIREIS`) | `domain/models/`, `adapters/db/trips.py` | 5.6; AGENTS 4, п. 8 |
| Критерии задания (камера) | `TripCriteria` (привязаны к `TripLeg`) | `domain/models/` | 4.1.1, 6.1; AGENTS 4, п. 8 |
| Камера | `compartment` (1–3) | везде | 4.1.1, 5.2 |
| Режим установки | `ReeferMode` (Enum: `continuous`, `auto`) | `domain/models/` | FR-1b, 4.1.1 |
| Геозона погрузки/выгрузки | `Geofence` (`kind`: `loading`, `unloading`; полигон `area` + исходные центр и радиус из TMS), проверка попадания по кругу (`is_inside`, формула гаверсинусов) | `domain/models/`, `domain/binding/geo.py` | FR-2, 5.6, 6.1; AGENTS 1 |
| Ответственный по рейсу | `TripResponsible` | `domain/models/` | 6.1 |
| Перецепка (прицеп — период) | `TripUnitPeriod`, таблица `trip_unit_periods` | `domain/models/`, `adapters/db/trips.py` | 5.7; AGENTS 4.4 |
| Привязка показания к рейсу | `Binding` | `domain/binding/` | 3.2 |
| Трекер (unit) | `Unit`, `unit_id` | `domain/models/` | 2, 6.1 |
| Режим обслуживания | `Unit.maintenance_mode`, `maintenance_until`, `PUT /units/{id}/maintenance`, `SetUnitMaintenance`, `ExpireUnitMaintenance` | `domain/liveness/maintenance.py`, `api/v1/routers/units.py`, `application/use_cases/` | FR-16; AGENTS 4, п. 12 |
| Начало контроля трекера | `units.monitoring_since` (добавлен в реестр или вышел из обслуживания) | `domain/liveness/snapshot.py` | FR-8, ТЗ 9 (этап 5) |
| seq | `seq`, `UnitSequence.last_seq`, `UnitSequence.epoch` (сброс счётчика) | `domain/models/` | 2, 5.1; AGENTS 4, пп. 3, 19 |
| Последние данные датчика | `LastSeen` | `domain/models/`, `adapters/cache/` | 6.1, 6.2 |
| Контроль seq | `SequenceTracker` | `application/use_cases/` | 5.3 |
| Дозапрос пропусков | `GapRecovery` | `application/use_cases/`, `adapters/pft/` | 5.3 |
| Сверка с PFT | `Reconciler` | `application/use_cases/`, `workers/` | 5.4 |
| Приём данных (модуль Ingestion) | `ProcessTelemetry` (use case) | `application/use_cases/`, `adapters/broker/` | 3.2, 5.3 |
| Контроль молчания (модуль Liveness) | `domain/liveness/`, `CheckLiveness` (задача `liveness_check`), `plan_silence` | `domain/liveness/`, `application/use_cases/` | 3.2, FR-7…FR-10 |
| Heartbeat PFT | `pft.heartbeat`, `RecordPftHeartbeat`, таблица `pft_link` | `adapters/broker/`, `adapters/db/liveness.py` | 5.1, FR-7 |
| Подавление каскада при обрыве PFT | `silence_opening_allowed` | `domain/liveness/link.py` | FR-15 |
| Пауза после старта и восстановления связи | `pft_link.silence_grace_until`, параметр `liveness_grace_sec` | `domain/liveness/link.py` | AGENTS 4, п. 25 |
| Лестница порогов молчания | `SilenceLadder`, таблицы `liveness_thresholds` (subject × context × level), `liveness_levels` | `domain/liveness/thresholds.py` | FR-8, FR-9, ТЗ 10.1 |
| Конверт сообщения PFT | `TelemetryEnvelope` | `contracts/pft-telemetry.schema.json` | 5.2 |
| Время на устройстве / приёма | `recorded_at` / `received_at` | везде | FR-12, 5.2 |
| Обработанное сообщение | `ProcessedMessage` | `adapters/db/ingestion.py` | 6.2, NFR-2 |
| Dead letter queue | `DLQ`, таблица `dlq_messages`, эндпоинты `/dlq/messages` | `adapters/broker/`, `api/v1/routers/dlq.py` | 2, 5.2; AGENTS 4, п. 29 |
| События рейса (контракт) | `contracts/tms-events.schema.json`, `snapshot_version` | `contracts/` | 5.7; AGENTS 4, п. 13 |
| TmsBridge | `tms_bridge` (отдельный сервис) | `tms_bridge/` | 5.10 |
| События рейса | `trip.opened`, `trip.updated`, `trip.closed`, `order.cancelled` | `adapters/broker/` | 5.7 |

## Люди, уведомления, API

| Термин ТЗ | Имя в коде | Где | Ссылка на ТЗ |
| --- | --- | --- | --- |
| Сотрудник (модуль Identity) | `Employee` (ключ — табельный номер `TABN`) | `domain/identity/` | 3.2, 5.9, 6.1 |
| ID сотрудника во внешней системе | `ExternalIdentity`, `employee_ref` | `domain/identity/` | 3.2, 5.9, 7.3 |
| Канал уведомлений | `NotificationChannel` (Protocol), один файл на канал | `adapters/channels/` | 3.3, FR-50 |
| Попытка доставки | `DeliveryRecord`, `DeliveryJournal` (таблица `deliveries`, каждая попытка — новая запись; отправка — задача `scheduled_jobs`) | `application/ports/notifications.py`, `domain/notifications/delivery.py`, `adapters/db/deliveries.py` | FR-52; AGENTS 3.10 |
| Повтор и что дальше | `RetrySchedule`, `decide_next_step` (`retry`, `fallback`, `give_up`, `exhausted`) | `domain/notifications/delivery.py` | FR-51 |
| Сводка | `DigestPolicy`, `DigestTask`, `SendDigest` | `domain/notifications/digest.py`, `application/use_cases/` | AGENTS 4, п. 26 |
| Шаблон уведомления | `MessageTemplate`, `render_template` (справочник `notification_templates`, только поля из `TEMPLATE_FIELDS`) | `domain/notifications/template.py`, `adapters/db/templates.py` | FR-53 |
| Роль получателя | `RecipientRole` (код из справочника `recipient_roles`: название и должности TMS) | `domain/models/enums.py`, `domain/directories/` | FR-30; AGENTS 10, D-16 |
| Личный кабинет | канал `cabinet` (`CabinetChannel`), `EmployeeAlerts`, `/employees/{id}/alerts` | `adapters/channels/cabinet.py`, `application/use_cases/employee_alerts.py` | AGENTS 10, D-17, D-19 |
| Срочный тип | `AlertType.urgent`: одного кабинета мало | `domain/alerts/alert_type.py` | AGENTS 10, D-17 |
| Рабочие часы | `AlertType.working_hours`, `next_working_moment`, `add_working_time` (признак `office_hours`, параметр `working_hours`) | `domain/notifications/working_time.py` | AGENTS 10, D-20 |
| Заказ вне рейса | `OrderEvent`, `TmsOrder`, `ApplyOrder` | `domain/models/order_event.py`, `application/use_cases/apply_order.py` | AGENTS 10, D-18 |
| Сотрудник TMS | `EmployeeEvent`, `Employment`, `ApplyEmployee` | `domain/identity/tms_employee.py`, `application/use_cases/apply_employee.py` | AGENTS 10, D-15 |
| Резервный канал | `AlertAssignment.fallback_channel`, `SendTask.is_fallback` | `domain/models/`, `application/use_cases/notification_jobs.py` | FR-51 |
| Ссылка реакции | `ReactionLinkStore` (таблица `reaction_links`, хранится `token_hash`), `ReactViaLink` (токен на одну реакцию, следующий шаг — `next_token`), страница `/r/{token}` в консоли | `application/`, `adapters/db/reaction_links.py`, `api/v1/routers/reaction_links.py`, `frontend/src/pages/reaction-link/` | FR-33, FR-34; AGENTS 4, п. 17 |
| Кнопки реакций в мессенджерах | `button_data` / `parse_button` (`r:<реакция>:<назначение>`), `ReactViaMessenger` | `adapters/channels/reaction_buttons.py`, `api/v1/routers/integrations_*.py` | FR-33; AGENTS 4, пп. 17, 21 |
| Клиент API | `ApiClient` (хранится `key_hash`, `scopes`, `identity_system`), `AuthenticateApiClient`, `require_scope` | `application/ports/api_clients.py`, `api/auth.py` | 7.2; AGENTS 4, п. 21 |
| Пользователь консоли | вход по OIDC, роли `viewer`, `operator`, `admin`, `auditor` | `api/`, `frontend/` | AGENTS 1, 4, п. 21 |
| Webhook | `WebhookSubscription` (секрет — `secret_encrypted`), канал `webhook`, `event_id` | `adapters/channels/webhook.py` | 7.1, 7.2; AGENTS 3.8, 4, п. 28 |
| Проверка рейса | `POST /checks/trip`, `CheckTripDocuments` (один сценарий для API, `trip.opened`, `trip.closed` и обхода), `CheckTrigger`, `RecordDocumentFindings` (алерты FR-5/FR-6 или `AuditLog`) | `api/v1/routers/checks.py`, `application/use_cases/check_trip_documents.py`, `record_document_findings.py` | FR-20…FR-22 |
| Документ и его срок | `DocumentRecord` (`warn_days` = TVADOK.DAYEND или `None` для дат TSOTR), `DocumentProblem`, `ProblemKind` (`expired` — FR-5, `expiring` — FR-6) | `domain/models/document.py` | 5.8 |
| Правила документов | `is_document_expired` (FR-5), `is_document_expiring` (FR-6), `find_document_problems`, `WarnDaysPolicy` (справочник `documents_warn_days_*`), `check_date_for` (дата по часовому поясу TMS) | `domain/rules/fr05_document_expired.py`, `fr06_document_expiring.py`, `document_check.py` | FR-5, FR-6 |
| Проверка документов по расписанию | задачи `scheduled_jobs.kind = documents_check` (рейс) и `documents_daily_check` (обход открытых рейсов) | `application/use_cases/documents_jobs.py` | 5.8, FR-22 |
| Хранилище документов | `DocumentsPort` (в production — read-only эндпоинт TmsBridge `GET /documents`, контракт `contracts/tms-documents.schema.json`, таймаут 3 с) | `adapters/documents/tms_bridge.py` | 5.8; AGENTS 4, п. 9 |
| Ключ идемпотентности | `Idempotency-Key`, таблица `idempotency_keys` (PostgreSQL) | `api/`, `adapters/db/` | 7.2, NFR-2; AGENTS 4, п. 25 |
