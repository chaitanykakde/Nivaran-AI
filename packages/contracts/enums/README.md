# Enums

Legacy Part 1 enum exports stay stable. Live-policy API and event fields use the
validated string types in `nivaran_contracts.policy` instead of these closed enums.

| Enum | Range / values |
| --- | --- |
| Category | `C001`–`C030` |
| Department | `D001`–`D020` |
| Status | Intake and grievance lifecycle states |
| `privacy_mode` | Guest vs identified handling |

The policy-aware types support the supplied V1–V4 vocabulary (C001–C060 and
D001–D028), with trusted snapshot membership context for version-specific checks.
See the parent README for compatibility rules. Do not reuse IDs or widen lifecycle
status enums merely to add policy categories.
