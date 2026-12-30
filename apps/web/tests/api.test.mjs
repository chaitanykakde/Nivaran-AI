import assert from "node:assert/strict";
import { build } from "esbuild";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
const directory = await mkdtemp(join(tmpdir(), "nivaran-web-tests-"));
try {
  await build({
    entryPoints: ["src/api.ts"],
    bundle: true,
    platform: "node",
    format: "esm",
    outfile: join(directory, "api.mjs"),
  });
  const { CitizenApi, ApiError, caseId } = await import(
    pathToFileURL(join(directory, "api.mjs"))
  );
  const calls = [];
  let failure = false;
  const transport = async (url, options) => {
    calls.push({ url, options });
    return new Response(
      JSON.stringify(
        failure
          ? { detail: "Draft session expired" }
          : url.endsWith("/login")
            ? { token: "test-session", email: "citizen@example.test" }
            : {
                draft_id: "draft-1",
                stream_token: "draft-secret",
                status: "AWAITING_CONFIRM",
                draft_card: {},
              },
      ),
      {
        status: failure ? 410 : 200,
        headers: { "Content-Type": "application/json" },
      },
    );
  };
  const api = new CitizenApi(
    "https://example.test",
    "account-secret",
    transport,
  );
  await api.start("Water leak near the school", "mr", true, true);
  assert.equal(calls[0].options.headers.get("Authorization"), null);
  assert.deepEqual(
    { ...JSON.parse(calls[0].options.body), message_id: "id" },
    {
      channel: "WEB",
      message_id: "id",
      text: "Water leak near the school",
      transcript_source: "client_stt",
      language_code: "mr",
      privacy_requested: true,
    },
  );
  console.log(
    "PASS anonymous confidential reports do not carry account credentials",
  );
  await api.start("Water leak", "en", false, false);
  assert.equal(
    calls.at(-1).options.headers.get("Authorization"),
    "Bearer account-secret",
  );
  console.log("PASS signed-in filing carries the account bearer token");
  const draft = {
    draft_id: "draft/one",
    stream_token: "secret +?",
    status: "AWAITING_CONFIRM",
    draft_card: {},
  };
  await api.reply(draft, "Correct the location to Ward 4");
  assert.ok(
    calls.at(-1).url.includes("/draft%2Fone/reply?stream_token=secret+%2B%3F"),
  );
  assert.equal(
    JSON.parse(calls.at(-1).options.body).text,
    "Correct the location to Ward 4",
  );
  assert.equal(calls.filter((c) => c.url.includes("/confirm")).length, 0);
  console.log(
    "PASS corrections use the same draft and never implicitly confirm",
  );
  await api.confirm(draft);
  assert.equal(JSON.parse(calls.at(-1).options.body).constructor, Object);
  assert.ok(calls.at(-1).url.includes("/confirm?"));
  console.log("PASS explicit confirmation uses the existing commit endpoint");
  assert.equal(caseId(" #grv-2026-000123 "), "GRV-2026-000123");
  for (const id of ["../admin", "INC-1", "GRV-2026-<script>"])
    assert.throws(() => caseId(id));
  console.log("PASS grievance IDs normalize safely and reject invalid paths");
  await api.status("GRV-2026-000123", "private-receipt");
  assert.ok(calls.at(-1).url.endsWith("/private-status"));
  assert.equal(
    JSON.parse(calls.at(-1).options.body).receipt_token,
    "private-receipt",
  );
  assert.ok(!calls.at(-1).url.includes("private-receipt"));
  console.log("PASS private receipt goes in the request body rather than URLs");
  failure = true;
  await assert.rejects(
    api.reply(draft, "Correction"),
    (e) =>
      e instanceof ApiError &&
      e.status === 410 &&
      e.message === "Draft session expired",
  );
  failure = false;
  console.log("PASS API errors retain actionable status and messages");
  const contact = { full_name: "Sample Citizen", mobile_number: "+919876543210" };
  await api.login("citizen@example.test", "test-password", contact);
  assert.ok(calls.at(-2).url.endsWith("/signup/web"));
  assert.deepEqual(JSON.parse(calls.at(-2).options.body), {
    email: "citizen@example.test", password: "test-password", ...contact,
  });
  assert.ok(calls.at(-1).url.endsWith("/login"));
  assert.equal(api.token, "test-session");
  console.log("PASS signup and login reuse the existing citizen API");
  assert.equal(
    api.attachment("https://external.test/api/attachments/id", draft),
    "",
  );
  assert.equal(api.attachment("/api/officer/export", draft), "");
  assert.ok(
    api
      .attachment("/api/attachments/id", draft)
      .startsWith("https://example.test/api/attachments/id?"),
  );
  console.log(
    "PASS image capabilities are restricted to trusted attachment paths",
  );
  for (const [policy_version, category_id] of [
    ["V2", "C040"],
    ["V3", "C050"],
    ["V4", "C060"],
  ]) {
    const expected = {
      draft_id: "policy-draft",
      status: "NEEDS_INFO",
      policy_version,
      draft_card: { category_id, responsible_department_id: "D028" },
      field_definitions: [
        {
          field_id: "access_blocked",
          prompt: "Is access blocked?",
          type: "boolean",
          constraint: "",
        },
      ],
      policy_answers: { access_blocked: false, affected_sites: 0 },
      field_errors: [{ field_id: "affected_sites", code: "invalid" }],
    };
    const policyApi = new CitizenApi(
      "https://example.test",
      "",
      async () =>
        new Response(JSON.stringify(expected), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
    );
    assert.deepEqual(
      await policyApi.start("Water leak", "en", false, false),
      expected,
    );
  }
  console.log(
    "PASS V2-V4 IDs and optional policy metadata retain JSON answer types",
  );
  console.log("10 API contract tests passed");
} finally {
  await rm(directory, { recursive: true, force: true });
}
