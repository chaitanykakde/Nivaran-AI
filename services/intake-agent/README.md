# Intake agent (LangGraph)

Single Part 1 intake agent.

## Catalog grounding

`app/catalog.py` exposes `CatalogProvider`, which reads `category_master`, `department_directory`, and `talukas` from PostgreSQL, caches them in memory, and reloads on demand.

Routing and policy gates use the live catalog:

- unknown departments fall back to `D020`
- `C010`, `C017`, `C018`, `C026`, `C030` stay locked from auto-close
- `sensitive` or `identity_hiding` forces masked relay

## Boundaries

- Consumes transcript and structured metadata from `services/api`
- Does not receive or store raw Web/App audio
- Does not depend on the WhatsApp adapter
