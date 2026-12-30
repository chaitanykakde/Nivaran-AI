# Synthetic policy fixtures

Copied from the user-supplied `HackFusion_Policy_Updates.zip`, with line endings
normalized to LF for Git. CSV content and BOMs are retained.
V2/V3/V4 contain only the four configuration CSVs. `invalid_V3` contains
the four independently invalid master replacements.

The original V1 configuration and 800-row historical dataset stay in
`packages/seed-data/csv/`. No `policy_cases.csv` file is included or ingested.
All contacts and webhook IDs are fictional and must remain mock-only.

The fixtures make validation and PostgreSQL tests reproducible without Desktop
paths, model calls or real department actions. Tests replace masters in memory;
they do not edit the supplied fixture folders.
