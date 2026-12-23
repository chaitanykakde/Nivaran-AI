# Synthetic seed fixtures

These CSV files are **synthetic development/test fixtures** for Nivaran AI. They are not official government records.

| File | Contents |
| --- | --- |
| `grievance_category_master.csv` | 30 categories, `C001`–`C030` |
| `department_directory.csv` | 20 departments, `D001`–`D020` (`D020` is the routing fallback) |
| `mock_grievance_history.csv` | 800 historical records across 16 sample talukas |

## Sandbox guards

- Every department row has `is_real_contact = False`.
- Demo emails use `@example.invalid` and mock webhook IDs. Do not treat them as real contacts.
- Sensitive / identity-hiding categories (`C010`, `C017`, `C018`, `C026`, `C030`) keep `auto_resolution_allowed = False`.

The seeder defaults to this folder. Override with `--csv-dir` or `SEED_DATA_DIR` to hot-swap another CSV directory later. An S3 snapshot URI can be added behind the same override.
