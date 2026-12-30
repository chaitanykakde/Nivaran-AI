import { test, expect } from "@playwright/test";

test("an explicitly confirmed report recovers its one receipt after a lost response and browser reload", async ({
  page,
}) => {
  let committed = false,
    attempts = 0,
    commits = 0,
    key = "";
  const draft = {
    draft_id: "recovery-draft",
    stream_token: "synthetic-draft-capability",
    status: "AWAITING_CONFIRM",
    policy_version: "V4",
    questions: [],
    citizen_message: "Review this report and confirm when ready.",
    draft_card: {
      category_id: "C001",
      category_label: "Road damage",
      broad_location_taluka: "Loha",
      scrubbed_summary: "A pothole near school",
      privacy_mode: "MASKED_RELAY",
    },
  };
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/submit")) {
      attempts++;
      const data = route.request().postDataJSON();
      if (!committed) {
        commits++;
        key = data.recovery_token;
        committed = true;
        return route.abort("failed");
      }
      expect(data.recovery_token).toBe(key);
      return route.fulfill({
        json: {
          grievance_id: "GRV-2026-000777",
          receipt_token: key,
          status: "SUBMITTED",
          policy_version: "V4",
        },
      });
    }
    if (path.endsWith("/chat/stream"))
      return route.fulfill({
        contentType: "text/event-stream",
        body: `event: done\ndata: ${JSON.stringify(draft)}\n\n`,
      });
    if (path.includes("/reference/"))
      return route.fulfill({ json: { categories: [], talukas: [] } });
    return route.fulfill({ json: draft });
  });
  await page.goto("/report");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .click();
  await page.locator("#message").fill("A pothole near the school in Loha");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await page
    .getByRole("button", { name: "Confirm & submit", exact: true })
    .click();
  await expect
    .poll(() =>
      page.evaluate(() => localStorage.getItem("nivaran-pending-submission")),
    )
    .not.toBeNull();
  const stored = await page.evaluate(() =>
    localStorage.getItem("nivaran-pending-submission"),
  );
  expect(stored).not.toContain("pothole");
  expect(stored).not.toContain("School");
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "GRV-2026-000777", exact: true }),
  ).toBeVisible();
  expect(commits).toBe(1);
  expect(attempts).toBeGreaterThanOrEqual(2);
  expect(
    await page.evaluate(() =>
      localStorage.getItem("nivaran-pending-submission"),
    ),
  ).toBeNull();
});
