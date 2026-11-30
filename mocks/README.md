# Заглушки для локального запуска и тестов (NFR-11, NFR-12)

Здесь лежат лёгкие Python-сервисы, которые изображают внешние системы. Это **не** рабочий код Alert Hub:
заглушки и упрощения разрешены только здесь и в `tests/` (AGENTS 8.2).

| Сервис | Что изображает | Порт |
| --- | --- | --- |
| `pft_mock` | PFT: публикует телеметрию и heartbeat в `pft.telemetry`, отдаёт REST `GET /units`, `/units/state`, `/units/{id}/telemetry`; сценарий приёмки этапа 1 — `POST /scenarios/acceptance`, журнал дозапросов — `GET /scenarios/telemetry-requests?unit_id=` | 8081 |
| `tms_mock` | TmsBridge: публикует `trip.*` / `order.*` в `tms.events`, отдаёт `GET /documents` | 8082 |
| `channels_mock` | Каналы доставки (Telegram, Viber, TruckOffice, webhooks): принимает и складывает сообщения | 8083 |
| `oidc_mock` | Корпоративный SSO для входа в консоль (OIDC, Authorization Code + PKCE) | 8090 |

Сообщения заглушек проверяются по `contracts/` тестами `tests/contract/`.
