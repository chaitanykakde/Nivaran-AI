# Nivaran AI — RAG Data Store & Implementation Guide

How grievance data is stored in a **RAG-usable format** in Postgres, and how the
next team can build Retrieval-Augmented Generation (RAG) and later processing on
top of it. Nothing here needs to run during intake — RAG is a **read/enrich** layer
over the data that already lands in the database.

> Scope: this documents the data and the recommended approach. The RAG retrieval +
> generation layer is **yours to implement** — the data is already in the right
> shape (text + metadata + pgvector embeddings).

---

## 1. Where the data lives
- **Engine:** AWS **RDS PostgreSQL** with the **`pgvector` 0.8.0** extension.
- **Instance:** `nivaran-ai-dev-pg.cdaykymke89i.ap-south-1.rds.amazonaws.com:5432`
- **Database:** `nivaran` · schema `public`
- **Access:** via the `DATABASE_URL` env var on the backend EC2 (API + worker
  containers). The password lives in the instance `/opt/nivaran/.env` and in AWS
  Secrets Manager (`nivaran-ai/dev/rds`) — never in the repo. RDS is in a private
  posture; reach it from the app tier (EC2) or a bastion/SSM session, not the public internet.

Two tables carry vectors (both `embedding vector(1536)`):

| Table | Rows (now) | Role in RAG |
|---|---|---|
| **`grievance_history`** | 800 | The **retrieval corpus** — historical, resolved cases used as *precedents*. This is what you query. |
| **`grievances`** | 18 (grows) | Live submitted grievances; each confirmed one gets an embedding so it can be the *query* (and later a precedent). |

### `grievance_history` columns (the RAG corpus)
`grievance_id, complaint_text, category_id, category, subcategory, department_id,
broad_location_taluka, broad_location_locality, submission_date, resolution_date,
status, resolution_text, citizen_feedback, priority, sla_days, sensitive,
identity_hiding, resolution_actor, ai_auto_closed, data_origin, embedding, updated_at`

The useful RAG payload per row: **`complaint_text`** (what happened),
**`resolution_text`** + **`resolution_actor`** + **`citizen_feedback`** (how it was
resolved and whether it worked), plus routing/metadata (`category_id`,
`department_id`, `broad_location_taluka`, `priority`, `sla_days`). This is exactly
what a RAG step needs: *"here are k similar past cases and how they were resolved."*

---

## 2. The embedding format (how text becomes a vector)
- **Dimension:** 1536 (`vector(1536)`), set by `EMBEDDING_DIM` (default 1536).
- **Provider (operational today):** `mock` = a **deterministic signed feature-hashing**
  embedder (`services/workers/embeddings.py` → `MockEmbeddingProvider`). Properties:
  - pure function of the text (same text → identical vector; reproducible, no API key);
  - **L2-normalized**, so dot product == cosine similarity;
  - word overlap → high cosine similarity (good enough for near-duplicate / precedent
    matching, which is what powers clustering + precedent lookup).
- **Real-model provider (placeholder):** `gemini` raises `NotImplementedError` — the
  current Gemini key has **no embedding model**. To use real semantic embeddings, plug a
  provider here (see §5).
- Selected by env `EMBEDDING_PROVIDER` (default `mock`). Embeddings are produced in
  **one place only** (the worker), never during Part 1 intake.

**Critical rule:** the query vector and the corpus vectors MUST be produced by the
**same provider/model** (same vector space), or similarity is meaningless. The corpus
(`grievance_history.embedding`) and live grievances were both embedded with `mock`.

---

## 3. How a vector gets written (the write path)
Code: `services/workers/rag.py`, `pipeline.py`, `backfill_embeddings.py`.
1. Citizen confirms → API persists the grievance (`NIVARAN_DB_PERSIST=1`) and publishes
   `grievance.submitted` to SQS.
2. The worker consumes it and runs the pipeline; the RAG stage calls
   `rag.backfill_and_retrieve(...)`: it embeds the grievance's **PII-scrubbed summary**
   and writes it with `UPDATE grievances SET embedding = %s::vector WHERE grievance_id=%s`.
3. `grievance_history` was populated once by the backfill script
   (`services/workers/backfill_embeddings.py`) over the seed corpus.

So **new grievances are embedded into `grievances.embedding`**; the **`grievance_history`
corpus is the precedent source**. (If you want live grievances to also become future
precedents, your pipeline should INSERT resolved grievances into `grievance_history`
— that's a deliberate product decision, left to your team.)

---

## 4. How to retrieve (the read path you implement)
pgvector operators: `<=>` cosine distance, `<->` L2, `<#>` negative inner product.
The code uses **cosine** (`<=>`); similarity = `1 - distance`.

**Top-k precedents for a query vector (SQL):**
```sql
SELECT grievance_id,
       complaint_text,
       category_id, department_id, broad_location_taluka,
       resolution_text, citizen_feedback,
       1 - (embedding <=> :query_vec::vector) AS similarity
FROM grievance_history
WHERE embedding IS NOT NULL
ORDER BY embedding <=> :query_vec::vector
LIMIT 5;
```
`:query_vec` is the pgvector literal `[v1,v2,...,v1536]` of the embedded query text
(see `rag.to_pgvector_literal`). You can pre-filter by metadata for better precedents,
e.g. `AND category_id = :cat` or `AND broad_location_taluka = :taluka`.

**Python (psycopg) sketch:**
```python
from embeddings import get_embedding_provider          # services/workers
prov = get_embedding_provider("mock", dim=1536)
qvec = prov.embed(scrubbed_query_text)                  # SAME provider as the corpus
lit = "[" + ",".join(f"{x:.8f}" for x in qvec) + "]"
rows = cur.execute(SQL_ABOVE, {"query_vec": lit, "cat": category_id}).fetchall()
```
Reference impl: `rag.retrieve_precedents(conn, vector, k=5)` already returns the top-k.

---

## 5. Making it production-grade RAG (recommended next steps for your team)
1. **Swap in a real embedding model** (semantic quality): implement a provider in
   `services/workers/embeddings.py` (e.g. a hosted embeddings API or a local model like
   `bge`/`e5`/`text-embedding-3`), set `EMBEDDING_PROVIDER` to it. If its dimension ≠ 1536,
   `ALTER` the `embedding` columns to the new `vector(D)` and **re-embed BOTH** the
   `grievance_history` corpus (re-run the backfill) and all live grievances — query and
   corpus must share the model/space.
2. **Add a vector (ANN) index** for scale — today retrieval is a sequential scan (fine at
   818 rows, not at 100k+). With pgvector 0.8.0, HNSW with the cosine opclass matches the
   `<=>` operator:
   ```sql
   CREATE INDEX idx_history_embedding_hnsw
     ON grievance_history USING hnsw (embedding vector_cosine_ops);
   ```
   (We deliberately did NOT create this on your DB — add it when you adopt the final model,
   since an index is tied to the opclass/dimension you settle on.)
3. **Generation step:** feed the retrieved top-k (`complaint_text` + `resolution_text` +
   outcome) as context to an LLM to produce an officer-facing triage suggestion
   ("similar past cases were resolved by …, typical SLA N days"), with citations to the
   `grievance_id`s. Keep it PII-free (only scrubbed fields are stored, so this is safe).
4. **Metadata-hybrid retrieval:** combine vector similarity with filters
   (`category_id`, `department_id`, `broad_location_taluka`, recency) for sharper precedents.
5. **Serving:** expose it behind the planned admin endpoint
   `GET /api/admin/grievances/{grv}/precedents` (see `docs/ADMIN_DASHBOARD_ARCHITECTURE.md`
   §5b.8) so the officer console can show precedents per case.

---

## 6. Later processing already riding on these vectors
The worker (`services/workers/`) also uses the same embeddings for:
- **Incident clustering** (`clustering.py`) — groups near-duplicate grievances in a
  taluka into an `#INC` incident via cosine similarity.
- **SLA scoring** (`sla.py`) — uses `grievance_history` resolution times per category.
Your RAG layer can reuse the same corpus/vectors without re-embedding.

## 7. Quick reference
- Corpus to query: **`grievance_history`** (800 rows, `embedding vector(1536)`, all populated).
- Live queries: **`grievances.embedding`** (populated on confirm).
- Distance: **cosine** (`<=>`), similarity = `1 - distance`.
- Provider: `mock` deterministic hashing now (L2-normalized, 1536-d); swap to a real model for semantics (re-embed both sides).
- Code: `services/workers/embeddings.py` (vectors), `rag.py` (retrieve/store), `backfill_embeddings.py` (corpus load), `pipeline.py` (wiring).
- No vector index yet — add HNSW cosine when you finalize the model/dimension.

*Related: `docs/ADMIN_DASHBOARD_ARCHITECTURE.md` (precedents endpoint), `docs/PROJECT_STATUS.md`.*
