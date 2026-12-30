# Immediate publication

Published implementation commit `17d84af` on `phase5ui` to GitHub and deployed
its backend API and prepared officer interface. Citizen website assets were also
republished at the existing origin. Both CloudFront distributions report
Deployed and both frontend invalidations completed.

- Citizen: https://dq8boqvd8dkmu.cloudfront.net
- Officer: https://d397u3xd8kh7nq.cloudfront.net
- API origin: parallel port 8010, release `17d84af`.

The notice screen uses readable department/category/area selections and reflects
whether a registered official source permits department publication. The earlier
API stays running for rollback; existing background agents are preserved because
this release changes the notice API projection and UI.

The user explicitly paused MCP testing and additional acceptance work and asked
for deployment without portal checks. No new live portal/browser checks were
performed for this publication. Candidate startup readiness and deployment status
were used to publish safely. Prior UI build/focused checks had already passed.
MCP prepared anonymous-first changes remain uncommitted and were excluded from
this release. Existing MCP, email and Telegram processes were not restarted.
