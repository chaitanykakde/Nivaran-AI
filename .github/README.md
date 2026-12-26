# GitHub workflows

- `workflows/ci-backend.yml` — services and shared packages
- `workflows/ci-clients.yml` — Flutter citizen intake (`apps/mobile`)
- `workflows/terraform-plan.yml` — fmt and validate for `bootstrap` and `envs/dev`; **apply is manual**

WhatsApp adapter changes must not be required for Part 1 backend or client CI to pass.
