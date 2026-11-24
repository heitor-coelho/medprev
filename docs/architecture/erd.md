# ERD (Fase 0)

Fonte: seção 6 do documento de arquitetura. Todas as tabelas usam UUID v7, `created_at` e `updated_at`.
Dados operacionais carregam `organization_id`. `market_source`/`establishment` não têm relação com `lead`.

```mermaid
erDiagram
    ORGANIZATION ||--o{ MEMBERSHIP : tem
    USER ||--o{ MEMBERSHIP : participa
    ORGANIZATION ||--o{ LEAD : opera
    ORGANIZATION ||--o{ CAMPAIGN : publica
    CAMPAIGN |o--o{ LEAD : origina
    USER |o--o{ LEAD : "responsável"
    LEAD ||--o{ LEAD_CONTACT : contatos
    LEAD ||--|| LEAD_ATTRIBUTION : origem
    LEAD ||--o{ CONSENT_RECORD : autoriza
    CONSENT_TEXT_VERSION ||--o{ CONSENT_RECORD : "texto aceito"
    LEAD ||--o| ASSESSMENT : responde
    ASSESSMENT ||--o{ ASSESSMENT_ANSWER : respostas
    LEAD ||--o{ DOCUMENT : envia
    DOCUMENT ||--o{ DOCUMENT_ACCESS_LOG : acessos
    LEAD ||--o{ COMMUNICATION : recebe
    CONSENT_RECORD ||--o{ COMMUNICATION : "autoriza (NOT NULL)"
    LEAD ||--o{ LEAD_ACTIVITY : "histórico"
    LEAD ||--o| LEGAL_CASE : encaminhado
    ORGANIZATION ||--o{ LEGAL_CASE : "escritório"
    MARKET_SOURCE ||--o{ ESTABLISHMENT : importa

    LEAD {
        uuid id PK
        uuid organization_id FK
        string full_name
        string uf
        string stage
        uuid owner_id FK
    }
    CONSENT_RECORD {
        uuid id PK
        uuid lead_id FK
        string purpose
        string channel
        uuid text_version_id FK
        datetime granted_at
        datetime revoked_at
    }
    COMMUNICATION {
        uuid id PK
        uuid lead_id FK
        uuid consent_record_id FK
        string channel
        string status
    }
    DOCUMENT {
        uuid id PK
        uuid lead_id FK
        string type
        string storage_key
        string sha256
        string scan_status
        date retention_until
    }
```

Tabelas de plataforma sem relação de negócio: `audit_log` (append-only), `outbox_event`,
`processed_event`, `idempotency_key`.
