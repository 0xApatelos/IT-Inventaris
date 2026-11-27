# Entity-relationship diagram

Mermaid ER diagram of the full MVP schema (milestone 2). GitHub renders
Mermaid natively; the SQLite schema is the source of truth
(`backend/migrations/versions/0001_initial_inventory.py`,
`0002_operational_workflows.py`).

```mermaid
erDiagram
    LOCATIONS ||--o{ ASSETS : "hosts"
    CUSTODIANS ||--o{ ASSETS : "is responsible for (nullable)"
    ASSETS ||--o{ ASSIGNMENT_HISTORY : "changes hands"
    ASSETS ||--o{ ASSET_STATUS_HISTORY : "transitions through"
    ASSETS ||--o{ MAINTENANCE_RECORDS : "is serviced by"
    CUSTODIANS ||--o{ ASSIGNMENT_HISTORY : "previous/new party"
    AUDIT_EVENTS {
        int id PK
        string entity_type
        int entity_id
        string action
        text before
        text after
        string actor_label
        datetime occurred_at
        string request_id
    }
    IDEMPOTENCY_KEYS {
        int id PK
        string key
        string endpoint
        string payload_hash
        int response_status
        text response_body
    }

    LOCATIONS {
        int id PK
        string name UK "COLLATE NOCASE"
        string description
        datetime created_at
        datetime updated_at
    }
    CUSTODIANS {
        int id PK
        string display_name
        string department
        bool active
        datetime created_at
        datetime updated_at
    }
    ASSETS {
        int id PK
        string asset_tag UK "normalized, immutable, never reused"
        string name
        string category
        string manufacturer
        string model
        string serial_number "blank -> NULL, duplicates allowed"
        string specifications
        int location_id FK
        int custodian_id FK "nullable"
        string status "available|in_use|under_maintenance|retired"
        string condition "good|fair|poor|unknown"
        date purchase_date
        date warranty_expires_on ">= purchase_date (CHECK)"
        date next_maintenance_due_on
        string notes
        int version "optimistic locking token"
        datetime created_at
        datetime updated_at
    }
    ASSIGNMENT_HISTORY {
        int id PK
        int asset_id FK
        string operation "assign|transfer|return"
        int previous_custodian_id FK "nullable"
        int new_custodian_id FK "nullable"
        string reason
        datetime changed_at
    }
    ASSET_STATUS_HISTORY {
        int id PK
        int asset_id FK
        string previous_status
        string new_status
        string reason
        datetime changed_at
    }
    MAINTENANCE_RECORDS {
        int id PK
        int asset_id FK
        string type "inspection|preventive|repair"
        string summary
        string reported_issue
        string diagnosis
        string action_taken
        string outcome
        string status "open|in_progress|completed|cancelled"
        datetime opened_at
        datetime completed_at ">= opened_at (CHECK)"
        date follow_up_due_on
        int cost_minor_units ">= 0 (CHECK)"
        string currency "3 letters (CHECK)"
        string notes
        string status_before_downtime "set when downtime applied"
    }
```

Notes:

- There are no DELETE endpoints; history tables are append-only. Retirement
  keeps every history row.
- One active maintenance per asset is enforced by the partial unique index
  `ux_maintenance_one_active_per_asset` (`asset_id` WHERE status IN
  ('open','in_progress')) — an implementation detail not expressible in this
  diagram.
- `audit_events` references entities by `(entity_type, entity_id)` rather
  than FKs: the trail must survive even for rows that could someday be
  archived, and it spans multiple entity types.
- `idempotency_keys` is infrastructure state, not business history.
