# Security and privacy

These rules apply to Part 1 Web/App intake and to the AWS bootstrap stack.

## Audio

- Raw Web/App microphone audio stays on the device.
- Clients run Deepgram or on-device speech-to-text.
- The API accepts transcript and metadata.
- Do not add database columns, S3 prefixes, or logs for raw Web/App audio.

WhatsApp server-side STT is deferred. The parked adapter must not change this Part 1 rule.

## Tokens

`stream_token` and `receipt_token` are bearer secrets.

- Issue the raw token once to the client.
- Persist only `stream_token_hash` and `receipt_token_hash`.
- Hash with SHA-256 and store the 64-character hex digest.
- Compare inbound tokens by hashing, then matching the stored digest.
- Never log raw tokens.

Check the hash shape locally:

```bash
./scripts/test_token_hash.sh
```

## Media bucket

The bootstrap bucket is private:

- public access blocked
- AES256 default encryption
- TLS-only bucket policy
- `drafts/` objects expire after 1 day

Use the bucket for optional non-audio draft/grievance media only.

## Secrets

- Copy `.env.example` to `.env`. Never commit `.env`.
- Prefer `AWS_PROFILE` over `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`.
- Do not commit `*.tfvars`, Terraform state, or plan files.
- Do not put the AWS profile name inside shared `.tf` files.

## PII

The API will include a PII scrubber before later processing. Until that lands, treat transcripts, phone numbers, and precise location as sensitive and keep them out of logs and public docs.
