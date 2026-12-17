# Database design
Users come from Django's `auth_user`.
```mermaid
erDiagram
  USER ||--|| PROFILE : has
  USER ||--o{ SKILL : owns
  USER ||--o{ EXCHANGE_REQUEST : sends
  SKILL ||--o{ EXCHANGE_REQUEST : receives
  USER ||--o{ MESSAGE : sends
  USER ||--o{ MESSAGE : gets
  USER { bigint id PK
    string username
    string email }
  PROFILE { bigint id PK
    bigint user_id FK
    string location
    text bio }
  SKILL { bigint id PK
    bigint owner_id FK
    string title
    string category
    string level
    text description }
  EXCHANGE_REQUEST { bigint id PK
    bigint sender_id FK
    bigint skill_id FK
    string note
    string status }
  MESSAGE { bigint id PK
    bigint sender_id FK
    bigint receiver_id FK
    text body
    datetime created }
```
