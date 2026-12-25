# Component 2 & Component 3: Production Architecture Blueprint
**System:** Government-Compliant Citizen Grievance Processing Platform  
**Core Stack:** PostgreSQL 16 + `pgvector` + `pg_trgm` | PgBouncer | Amazon SQS (+ DLQ) | Redis (optional short-TTL catalog cache)  
**Design Principle:** Deterministic code over agentic improvisation. No LLM decides policy locks, routing, merges, or silent closures.

---

## 1. End-to-End Pipeline Boundary

```text
[Component 1: Intake]
       │  (validates catalog/taluka, creates receipt, enqueues message)
       ▼
[SQS: grievance.submitted] ──► [DLQ: grievance.submitted.dlq]
       │
       ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ COMPONENT 2: Deterministic Enrichment & Incident Clustering Worker           │
│ (Stateless SQS Worker — NO LLM Agent)                                        │
│  1. Claim & Idempotency Check (dedupe key + advisory lock)                   │
│  2. DB Policy & Catalog Re-Verification (never trust intake tags blindly)    │
│  3. PII Scrub & Idempotent Query Embedding (model + version + content_hash)  │
│  4. Tiered Hybrid RAG Lookup (RESOLVED cases only, privacy-isolated)         │
│  5. Active #INC Matching / Creation (3-factor + grace-window overlap flag)   │
│  6. Single Atomic DB Transaction:                                            │
│     #GRV + #INC link + RAG snapshot + audit_logs(AI_SYSTEM) + outbox_events  │
└──────────────────────────────────────┬───────────────────────────────────────┘
                                       │  (outbox relay → SQS: route.ready)
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ COMPONENT 3: Deterministic Routing, Execution & Handoff Layer                │
│  A. Deterministic Policy Gate (code only):                                   │
│     • Hard Lock → HUMAN_QUEUE (sensitive, identity_hiding, D020, DISPUTE,    │
│       auto_resolution_allowed=FALSE, DEGRADED_* context)                     │
│     • Unlocked & Eligible → AI_LANE (bounded single-pass draft/action)       │
│  B. One-Way Escalation Rule:                                                 │
│     • Low confidence / proof required / ambiguity → direct to HUMAN_QUEUE    │
│       with draft + reason_code (NO bounce-back agent loops)                  │
│  C. Officer Queue & Read-Only Super Admin Dashboards                         │
│  D. Transactional Outbox (deduped sends, is_real_contact guard, ANON-* relay)│
│  E. Immutable Audit Trail + SLA Watchdog + Citizen Confirm / Dispute Loop    │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Database Architecture (PostgreSQL 16 + `pgvector`)

### Core Rules
* **Single Database:** Active grievances, resolved grievances, incidents, and historical RAG rows live in **one PostgreSQL 16 + `pgvector` instance** behind **PgBouncer (transaction pooling)**.
* **Single `grievances` Table:** Do **not** split active vs. closed tickets into separate tables. Use a `status` column + **partial indexes** to keep queries fast and preserve foreign keys on `DISPUTE` reopens.
* **Text + Embeddings Co-Located:** Keep scrubbed `complaint_text` and `resolution_text` on the same row as `embedding` so citations stay in one join without orphan rows.

### 2.1 Reference & Auth Tables

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 16 Talukas
CREATE TABLE talukas (
    taluka_id       TEXT PRIMARY KEY,               -- e.g. 'T001'
    taluka_name     TEXT NOT NULL UNIQUE,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE
);

-- 20 Departments (D001 - D020; D020 = fallback / unmapped / multi-dept)
CREATE TABLE department_directory (
    department_id        TEXT PRIMARY KEY,          -- 'D001'..'D020'
    department_name      TEXT NOT NULL,
    service_scope        TEXT NOT NULL,
    jurisdiction_mapping TEXT NOT NULL DEFAULT 'District-wide',
    contact_endpoint     TEXT,
    is_real_contact      BOOLEAN NOT NULL DEFAULT FALSE,  -- Sandbox guard
    is_active            BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 30 Categories (C001 - C030; sensitive categories: C010, C017, C018, C026, C030)
CREATE TABLE category_master (
    category_id             TEXT PRIMARY KEY,       -- 'C001'..'C030'
    category_name           TEXT NOT NULL,
    responsible_dept_id     TEXT NOT NULL REFERENCES department_directory(department_id),
    sla_days                INT NOT NULL CHECK (sla_days > 0),
    is_sensitive            BOOLEAN NOT NULL DEFAULT FALSE,
    identity_hiding         BOOLEAN NOT NULL DEFAULT FALSE,
    auto_resolution_allowed BOOLEAN NOT NULL DEFAULT FALSE,
    is_active               BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Officer & Super Admin Logins
-- Start with 21 logins (20 dept with taluka_scope=NULL + 1 SUPER_ADMIN_READONLY).
-- Scales seamlessly to 321 logins (20 x 16 talukas + 1) by populating taluka_scope.
CREATE TABLE officer_accounts (
    user_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username       TEXT NOT NULL UNIQUE,
    password_hash  TEXT NOT NULL,
    role           TEXT NOT NULL CHECK (role IN ('OFFICER', 'SUPER_ADMIN_READONLY')),
    department_id  TEXT REFERENCES department_directory(department_id),
    taluka_scope   TEXT REFERENCES talukas(taluka_id),    -- NULL = all 16 talukas
    can_view_sensitive BOOLEAN NOT NULL DEFAULT FALSE,
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_super_admin_scope CHECK (
        (role = 'SUPER_ADMIN_READONLY' AND department_id IS NULL AND taluka_scope IS NULL)
        OR (role = 'OFFICER' AND department_id IS NOT NULL)
    )
);
```

### 2.2 Core Operational Tables (`incidents`, `grievances`, `incident_links`)

```sql
-- Root Event / Cluster (#INC)
-- Every grievance creates or joins an #INC (1-member start by default).
CREATE TABLE incidents (
    incident_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_code       TEXT NOT NULL UNIQUE,       -- e.g. 'INC-2026-000142'
    status              TEXT NOT NULL CHECK (status IN (
                            'OPEN', 'IN_REVIEW', 'PARTIALLY_RESOLVED',
                            'RESOLVED', 'REOPENED'
                        )),
    category_id         TEXT NOT NULL REFERENCES category_master(category_id),
    department_id       TEXT NOT NULL REFERENCES department_directory(department_id),
    taluka_id           TEXT NOT NULL REFERENCES talukas(taluka_id),
    is_private_isolated BOOLEAN NOT NULL DEFAULT FALSE, -- TRUE for sensitive/identity_hiding
    joint_work_order    BOOLEAN NOT NULL DEFAULT FALSE,
    severity            SMALLINT NOT NULL DEFAULT 2 CHECK (severity BETWEEN 1 AND 5),
    member_count        INT NOT NULL DEFAULT 1 CHECK (member_count >= 0),
    centroid_embedding  vector(1536),               -- Adjust dimension to your embedding model
    prior_incident_id   UUID REFERENCES incidents(incident_id), -- POST_CLOSURE_SPIKE link
    sla_deadline        TIMESTAMPTZ NOT NULL,
    resolved_at         TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Individual Citizen Ticket & RAG Precedent Row (#GRV)
CREATE TABLE grievances (
    grievance_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    grievance_code      TEXT NOT NULL UNIQUE,       -- e.g. 'GRV-2026-000981'
    incident_id         UUID REFERENCES incidents(incident_id),
    category_id         TEXT NOT NULL REFERENCES category_master(category_id),
    department_id       TEXT NOT NULL REFERENCES department_directory(department_id),
    taluka_id           TEXT NOT NULL REFERENCES talukas(taluka_id),

    -- Content & Privacy
    complaint_text      TEXT NOT NULL,              -- Scrubbed of PII if sensitive/identity_hiding
    resolution_text     TEXT,
    blind_relay_token   TEXT UNIQUE,                -- 'ANON-*' when identity_hiding = TRUE
    is_sensitive        BOOLEAN NOT NULL DEFAULT FALSE,
    identity_hiding     BOOLEAN NOT NULL DEFAULT FALSE,
    is_historical       BOOLEAN NOT NULL DEFAULT FALSE, -- Seeded 800 historical rows

    -- Embedding Metadata (idempotent re-embed & drift detection)
    embedding           vector(1536),
    embedding_model     TEXT,
    embedding_version   TEXT,
    content_hash        TEXT,

    -- Lifecycle & SLA
    status              TEXT NOT NULL CHECK (status IN (
                            'OPEN', 'IN_REVIEW', 'WAITING_ON_DEPT',
                            'PARTIALLY_RESOLVED', 'RESOLVED', 'REOPENED'
                        )),
    occurred_at         TIMESTAMPTZ,                -- Event time (fallback: created_at)
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at         TIMESTAMPTZ,
    sla_deadline        TIMESTAMPTZ NOT NULL,

    -- Component 2 RAG Snapshot (immutable decision-time evidence)
    precedent_ids       UUID[] NOT NULL DEFAULT '{}',
    precedent_scores    JSONB NOT NULL DEFAULT '[]'::jsonb,
    context_health      TEXT NOT NULL DEFAULT 'OK' CHECK (context_health IN (
                            'OK', 'NOVEL_CASE', 'DEGRADED_VECTOR', 'DEGRADED_POLICY'
                        )),

    -- Component 3 Routing State
    routing_lane        TEXT CHECK (routing_lane IN ('HUMAN_QUEUE', 'AI_LANE')),
    routing_reason_code TEXT,
    dispute_count       INT NOT NULL DEFAULT 0,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Non-merge Incident Relationships (prevents silent corruption of clusters)
CREATE TABLE incident_links (
    link_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    src_incident_id  UUID NOT NULL REFERENCES incidents(incident_id),
    dst_incident_id  UUID NOT NULL REFERENCES incidents(incident_id),
    link_type        TEXT NOT NULL CHECK (link_type IN (
                         'CANDIDATE_RELATED', 'NEAR_CLOSE_OVERLAP',
                         'POST_CLOSURE_SPIKE', 'JOINT_WORK_ORDER'
                     )),
    confidence_score NUMERIC(5,4),
    reason_code      TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (src_incident_id, dst_incident_id, link_type)
);
```

### 2.3 Governance, Idempotency & Outbox Tables

```sql
-- Immutable Accountability Log (NO raw PII allowed in metadata)
CREATE TABLE audit_logs (
    audit_id      BIGSERIAL PRIMARY KEY,
    grievance_id  UUID REFERENCES grievances(grievance_id),
    incident_id   UUID REFERENCES incidents(incident_id),
    actor_type    TEXT NOT NULL CHECK (actor_type IN ('AI_SYSTEM', 'HUMAN_OFFICER', 'SYSTEM_WORKER')),
    actor_id      TEXT NOT NULL,                    -- e.g. 'comp2-worker' or user_id
    action        TEXT NOT NULL,
    reason_code   TEXT,
    trace_id      TEXT,
    metadata      JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Transactional Outbox (guarantees zero lost/duplicate events or notifications)
CREATE TABLE outbox_events (
    event_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    idempotency_key  TEXT NOT NULL UNIQUE,
    event_type       TEXT NOT NULL,                 -- 'ROUTE_READY', 'NOTIFY_CITIZEN', 'REEMBED_RESOLVED'
    aggregate_type   TEXT NOT NULL,                 -- 'GRIEVANCE' | 'INCIDENT' | 'WORK_ORDER'
    aggregate_id     UUID NOT NULL,
    payload          JSONB NOT NULL,
    status           TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'SENT', 'FAILED')),
    retry_count      INT NOT NULL DEFAULT 0,
    next_attempt_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    sent_at          TIMESTAMPTZ
);

-- SQS Consumer Deduplication Table
CREATE TABLE processed_messages (
    message_id       TEXT PRIMARY KEY,
    idempotency_key  TEXT NOT NULL UNIQUE,
    worker_name      TEXT NOT NULL,
    processed_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

---

## 3. High-Speed Indexing Strategy

```sql
-- 1. RAG Precedent Pre-Filter (Resolved Only, Privacy-Safe)
CREATE INDEX idx_grv_rag_resolved
    ON grievances (category_id, taluka_id)
    WHERE status = 'RESOLVED'
      AND embedding IS NOT NULL
      AND identity_hiding = FALSE
      AND is_sensitive = FALSE;

-- 2. HNSW Vector Index for Cosine Similarity (<=>) on Grievances
CREATE INDEX idx_grv_embedding_hnsw
    ON grievances USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64)
    WHERE status = 'RESOLVED' AND embedding IS NOT NULL;

-- 3. Lexical Safety-Net Index (pg_trgm) for equipment/scheme/error codes
CREATE INDEX idx_grv_complaint_trgm
    ON grievances USING gin (complaint_text gin_trgm_ops)
    WHERE status = 'RESOLVED';

-- 4. Active #INC Blocking Index (Unresolved Public Clusters Only)
CREATE INDEX idx_inc_active_blocking
    ON incidents (taluka_id, category_id, status)
    WHERE status IN ('OPEN', 'IN_REVIEW', 'PARTIALLY_RESOLVED', 'REOPENED')
      AND is_private_isolated = FALSE;

-- 5. HNSW Vector Index for Incident Centroids
CREATE INDEX idx_inc_centroid_hnsw
    ON incidents USING hnsw (centroid_embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64)
    WHERE status IN ('OPEN', 'IN_REVIEW', 'PARTIALLY_RESOLVED', 'REOPENED')
      AND is_private_isolated = FALSE
      AND centroid_embedding IS NOT NULL;

-- 6. Grace-Window Overlap Check (Near-Close Race Detection)
CREATE INDEX idx_inc_resolved_grace
    ON incidents (taluka_id, category_id, resolved_at DESC)
    WHERE status = 'RESOLVED' AND resolved_at IS NOT NULL;

-- 7. Officer Dashboard Queue Index (Fast Dept + Taluka + SLA Sorting)
CREATE INDEX idx_grv_officer_queue
    ON grievances (department_id, taluka_id, status, sla_deadline ASC)
    WHERE status != 'RESOLVED';

-- 8. Outbox Poller Index
CREATE INDEX idx_outbox_pending
    ON outbox_events (next_attempt_at ASC)
    WHERE status = 'PENDING';
```

---

## 4. Component 2 Execution Flow (Step-by-Step)

1. **Claim & Dedupe:** Insert `(message_id, idempotency_key)` into `processed_messages` (`ON CONFLICT DO NOTHING`). If duplicate, ACK SQS immediately.
2. **Re-Verify Policy Lock:** Fetch `category_master` and `department_directory` (Redis short-TTL cache backed by DB). Recompute `is_sensitive`, `identity_hiding`, `auto_resolution_allowed`, and `department_id` (`D020` fallback).
3. **Scrub & Embed (Idempotent):**
   * If `is_sensitive = TRUE` or `identity_hiding = TRUE`, redact PII before embedding and generate `blind_relay_token = 'ANON-*'`.
   * Compute `content_hash`. Skip embedding API call if `embedding` is already populated for the same `content_hash` + `embedding_version`.
   * On embedding timeout/error: **do not NACK-loop**. Set `context_health = 'DEGRADED_VECTOR'` and continue.
4. **Tiered Hybrid RAG Lookup (`RESOLVED` Only):**
   * **Tier 1:** Exact `category_id` + `taluka_id` + `status = 'RESOLVED'` + `is_sensitive = FALSE` + `identity_hiding = FALSE`, ranked by cosine similarity (`<=>`).
   * **Tier 2:** Same `category_id` + `department_id` across all talukas if Tier 1 returns `< k`.
   * **Tier 3:** `pg_trgm` lexical fallback when embeddings miss or degrade.
   * Enforce similarity floor. If empty, store `precedent_ids = '{}'`, `context_health = 'NOVEL_CASE'`.
5. **Active `#INC` Match or Create (Concurrency-Safe):**
   * Acquire short-lived **PostgreSQL transaction-level advisory lock** on `hashtext(taluka_id || ':' || category_id)` so concurrent workers never race-mint duplicate `#INC` rows.
   * **Privacy Isolation Rule:** If `is_sensitive = TRUE` or `identity_hiding = TRUE`, **never** search/merge into public incidents. Mint an isolated `#INC` with `is_private_isolated = TRUE`.
   * **3-Factor Match Score** against active public `#INC` rows (`OPEN`, `IN_REVIEW`, `PARTIALLY_RESOLVED`, `REOPENED`):
     1. Location: Same `taluka_id` (hard gate)
     2. Time: `COALESCE(occurred_at, created_at)` within active window
     3. Meaning: Cosine similarity to `centroid_embedding`
   * **Deterministic Decision:**
     * **High match on active `#INC`:** Link `#GRV`, increment `member_count`, update `centroid_embedding`.
     * **High match on recently `RESOLVED` `#INC` (within grace window):** Create new `#INC` and record `NEAR_CLOSE_OVERLAP` / `POST_CLOSURE_SPIKE` in `incident_links` (never silently re-close).
     * **No / borderline match:** Mint new `#INC` (1-member start); optionally record `CANDIDATE_RELATED`.
6. **Single Atomic DB Commit:** Save `grievances`, `incidents` link, `audit_logs` (`actor_type = 'AI_SYSTEM'`), and `outbox_events` (`event_type = 'ROUTE_READY'`).
7. **Re-Embed on Resolution (Async Hook):** When an officer later marks a `#GRV` as `RESOLVED` with new `resolution_text`, emit `REEMBED_RESOLVED` to `outbox_events`. The ticket remains immediately queryable via `status = 'RESOLVED'` while its vector updates asynchronously.

---

## 5. Component 3 Routing & Handoff Contract

### 5.1 Standardized Payload (`ROUTE_READY`)

```json
{
  "schema_version": "1.0",
  "idempotency_key": "route:GRV-2026-000981:v1",
  "grievance_id": "uuid",
  "grievance_code": "GRV-2026-000981",
  "incident_id": "uuid",
  "incident_code": "INC-2026-000142",
  "link_type": "CREATED_NEW | ATTACHED_ACTIVE | POST_CLOSURE_SPIKE",
  "policy_lock": {
    "category_id": "C004",
    "department_id": "D002",
    "taluka_id": "T001",
    "is_sensitive": false,
    "identity_hiding": false,
    "auto_resolution_allowed": true,
    "sla_deadline": "2026-12-30T07:35:00Z"
  },
  "evidence": {
    "precedent_ids": ["uuid-1", "uuid-2"],
    "precedent_scores": [0.91, 0.84],
    "context_health": "OK"
  },
  "routing": {
    "lane": "HUMAN_QUEUE | AI_LANE",
    "reason_code": "POLICY_LOCK_SENSITIVE | D020_FALLBACK | DISPUTE_REOPEN | DEGRADED_VECTOR | ELIGIBLE_AUTO"
  }
}
```

### 5.2 Deterministic Policy Gate (Code, Never LLM)

Route straight to **`HUMAN_QUEUE`** if **any** condition is true:
1. `is_sensitive == TRUE` (e.g., `C010`, `C017`, `C018`, `C026`, `C030`)
2. `identity_hiding == TRUE`
3. `auto_resolution_allowed == FALSE`
4. `department_id == 'D020'` (unmapped / multi-department fallback)
5. `status == 'REOPENED'` (citizen `DISPUTE` always goes to Humans)
6. `context_health IN ('DEGRADED_VECTOR', 'DEGRADED_POLICY')`

Otherwise route to **`AI_LANE`** (single bounded LLM call / action layer with **one-way escalation** straight to `HUMAN_QUEUE` on low confidence or field-proof requirement).

### 5.3 Role-Based Views & Security Matrix

| Role | Scope Filter | Primary UI Views | Allowed Actions |
| :--- | :--- | :--- | :--- |
| **Department Officer** (`D001–D020`) | `department_id = user.dept` AND (`user.taluka_scope IS NULL` OR `taluka_id = user.taluka_scope`) | **1. Incident-First (`#INC`) Queue** (expandable `#GRV` rows)<br>**2. Sensitive / Direct `#GRV` Tab** (`identity_hiding`, `DISPUTE`s) | Execute authorized department actions, attach proof, send `ANON-*` blind relay messages, guarded bulk `#INC` close (auto-skips locked/disputed rows). |
| **Super Admin (Read-Only)** | District-wide (`20` departments × `16` talukas) | Cross-dept & taluka-wise analytics, SLA breach risk, `POST_CLOSURE_SPIKE`, `DISPUTE` reopen rate, `AI_SYSTEM` vs. `HUMAN_OFFICER` audit traces | **Read & filter only** (DB read-only role; zero mutations; `identity_hiding` PII remains masked). |

---

## 6. Reliability, Scalability & Security Checklist

* **Connection Pooling:** Place **PgBouncer** (transaction mode) in front of PostgreSQL 16 so SQS worker autoscaling never exhausts DB connections.
* **Lock Discipline:** Advisory lock `(taluka_id, category_id)` is held **only** during the short `#INC` match/insert SQL block—never across external embedding or LLM API calls.
* **Circuit Breakers & DLQ:** Strict timeouts (e.g., 2–3s for embeddings, 8–10s for AI drafting) with exponential backoff + jitter, `maxReceiveCount` to DLQ, and CloudWatch/alerting on DLQ depth.
* **Sandbox Safety:** Outbox dispatcher must check `department_directory.is_real_contact = TRUE` before firing real external webhooks/emails/SMS.
* **Future Action Layer Hook:** Component 3 cleanly isolates the `AI_LANE` consumer so upcoming action tools (`open_department_case`, `open_joint_work_order`, `send_authority_request`, `request_clarification`, `set_case_status`) can be plugged in behind RBAC and `outbox_events` with zero schema refactoring.