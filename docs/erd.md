# ER-диаграмма FitnessClub

Ниже приведена актуальная логическая ER-диаграмма. Журнал действий намеренно не имеет внешнего ключа к объектам предметной области: история должна оставаться доступной после удаления бизнес-записи.

```mermaid
erDiagram
    CLIENT o|--o| EMPLOYEE : account_for
    CLIENT ||--o| CLIENT_ARCHIVE : archived_as
    TRAINER o|--o| EMPLOYEE : account_for
    EMPLOYEE ||--o{ NOTIFICATION : receives
    CLIENT ||--o{ SUBSCRIPTION : owns
    CLIENT ||--o{ BOOKING : makes
    TRAINER ||--o{ TRAINING : leads
    SUBSCRIPTION ||--o{ SUBSCRIPTION_FREEZE : has
    SUBSCRIPTION ||--o{ BOOKING : used_for
    TRAINING ||--o{ BOOKING : includes
    BOOKING ||--o| ATTENDANCE : has
    EMPLOYEE ||--o{ ATTENDANCE : records

    CLIENT {
        int id PK
        string full_name
        string phone UK
        string email UK
    }
    CLIENT_ARCHIVE {
        int id PK
        int client_id FK_UK
        datetime archived_at
        string archived_by
    }
    EMPLOYEE {
        int id PK
        string username UK
        string password_hash
        boolean is_active
        string role
        int client_id FK
        int trainer_id FK
    }
    TRAINER {
        int id PK
        string full_name
        string specialization
    }
    SUBSCRIPTION {
        int id PK
        int client_id FK
        string plan_name
        date start_date
        date end_date
        string status
        int visit_limit
        int visits_used
    }
    SUBSCRIPTION_FREEZE {
        int id PK
        int subscription_id FK
        date start_date
        date end_date
        string status
    }
    TRAINING {
        int id PK
        int trainer_id FK
        string title
        date training_date
        time start_time
        int duration_minutes
        int capacity
    }
    BOOKING {
        int id PK
        int client_id FK
        int subscription_id FK
        int training_id FK
        string status
    }
    ATTENDANCE {
        int id PK
        int booking_id FK
        int recorded_by FK
        string status
        datetime recorded_at
    }
    NOTIFICATION {
        int id PK
        int recipient_id FK
        string event_type
        string title
        string message
        boolean is_read
        datetime created_at
    }
    ACTION_LOG {
        int id PK
        datetime occurred_at
        string action
        string entity_type
        int entity_id
        string result
        string actor
        text old_values
        text new_values
    }
```

ACTION_LOG.entity_id — идентификатор объекта для аудита, не внешний ключ. Это позволяет сохранить историю после удаления объекта.


Учетная запись Employee может быть связана с одной карточкой CLIENT (посетитель) или TRAINER (тренер). Поля связи допускают NULL, чтобы учётные записи можно было создать до назначения карточки. NOTIFICATION хранит личные события, адресованные конкретному Employee; статус прочтения индивидуален.


CLIENT_ARCHIVE — отдельная запись-маркер архивного состояния клиентской карточки. Удаление маркера восстанавливает клиента; связанные абонементы, записи и посещаемость не удаляются.