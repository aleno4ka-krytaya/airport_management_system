# Архитектура

Система построена по клиент-серверной модели. Браузерный клиент обращается к FastAPI по REST/JSON. FastAPI выполняет валидацию, проверку JWT и RBAC, бизнес-операции и транзакции SQLAlchemy. PostgreSQL хранит нормализованные данные. Микросервис уведомлений выделен в отдельное приложение FastAPI.

## Безопасность
- Пароли хранятся только в виде хеша Argon2.
- JWT подписывается секретом из окружения.
- Ролевые проверки выполняются серверными зависимостями.
- Персональные данные пассажира доступны только уполномоченным ролям и владельцу.
- Операции изменения записываются в audit_log.

## Основные связи
Airport 1:M Terminal; Terminal 1:M Gate; Airline 1:M Aircraft; Airline 1:M Flight; Aircraft 1:M Flight; Passenger 1:M Ticket; Flight 1:M Ticket; Ticket 1:0..1 BoardingPass; Ticket 1:M Baggage; Baggage 1:M Claim; Passenger/Flight/User 1:M Inspection. Связь Passenger M:N Flight реализована через Ticket.
