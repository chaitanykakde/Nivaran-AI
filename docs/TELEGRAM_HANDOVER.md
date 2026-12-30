# Telegram handover without exporting draft tokens

The live predecessor keeps draft capabilities in memory. Copying the new source
file does not update that process. Restarting while an unfinished draft exists
would lose its stream capability; backend hashes cannot recover the raw token.
Do not export those capabilities or save them to a handover file.

A read-only cloud inspection found six historical Telegram-prefix drafts, all
SUBMITTED. Four still had an unexpired draft window, but there were no live
unsubmitted drafts and no matching draft updated in the last 180 seconds. This
is favorable preparation, not by itself permission to kill a process: it may be
waiting for an in-flight backend request to finish.

`services/telegram-bot/handover.py` provides the application-database gate. It
reads only aggregate counts from the exact legacy `APP:telegram-%` and current
`TELEGRAM:telegram-%` idempotency prefixes. It prints no chat IDs, message IDs,
draft IDs, complaint text, stream/receipt capabilities, or database connection.
The CLI does not send messages, fetch Telegram updates, or control processes.

Root/operator cutover sequence:

1. Confirm the exact predecessor PID and source-aware target API. Preserve its
   service configuration, source and private environment for rollback. Ensure
   the fallback is empty or source-aware; an old HTTP API is not a valid fallback.
2. Freeze that PID with SIGSTOP and verify actual `/proc/<pid>/status` state `T`.
   Record the monotonic freeze time. The new poller must not start yet.
3. Wait at least 75 seconds for bounded backend requests already sent by the old
   process to settle. Recheck the same PID remains frozen. The freeze is temporary;
   incoming Telegram updates remain queued on Telegram, not discarded.
4. Execute the read-only gate against the actual application database, passing
   `--predecessor-frozen --frozen-seconds <measured-seconds>`. These arguments are
   operator attestations; the CLI cannot inspect a different container's host PID.
   Require `ready: true`: no live unsubmitted draft and no draft updated in 180s.
   Invalid/missing counts or grace times fail closed.
5. If blocked, resume the predecessor with SIGCONT and preserve its in-memory
   sessions. Do not reset a draft or alter its database status to pass this gate.
6. If ready, stop the frozen predecessor without allowing it to consume another
   update, then start exactly one new poller with the reviewed source/config.
   Retain `deleteWebhook(drop_pending_updates=False)` behavior. Never run two
   long pollers for one bot token. Verify source generation, process health,
   correct backend and fresh incoming sender-scoped traffic.

SUBMITTED records do not block cutover once quiet: the old bot already treats
new text after submission as a new complaint. GRV/status commands remain available
from the citizen's existing Telegram conversation. Existing bot responses never
exposed stream/receipt tokens, and the handover does not change that contract.
An unresolved or awaiting-confirm draft always blocks while it is unexpired.

The readiness proof does not establish a phone/audio test, actual new Telegram
turn, or production activation. Tests use fixtures. After the new poller starts,
observe a sender's next normal incoming conversation; replies go only to that
chat/session, with no fixed test recipient and no unsolicited test message.
