# Module: compute_ec2

Optional single low-cost EC2/Docker host for Part 1.

Disabled by default (`enable_compute_ec2 = false`). Swap later for ECS, App Runner, or another runtime without changing `part1_core`.

No NAT Gateway. Keep the instance size and disk small. Implementation lands in a later pass.
