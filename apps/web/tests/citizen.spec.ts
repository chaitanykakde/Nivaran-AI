import { test, expect, Page } from "@playwright/test";
test.beforeEach(async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  (page as any).__errors = errors;
});
test.afterEach(async ({ page }) => {
  expect((page as any).__errors).toEqual([]);
});
const gid = "GRV-2026-000123",
  token = "a-synthetic-receipt-token-for-tests";
async function fixtures(page: Page) {
  const state = {
    calls: [] as { url: string; body: any; auth: string | undefined }[],
    status: "RESOLVED_PENDING_ACK",
    failEdit: false,
    dropStream: false,
    confirmed: 0,
    missingLocation: false,
    locationReview: false,
    stages: null as any[] | null,
    officialNotices: [] as { notice_id: string; revision: number; title: string; summary_en: string;
      citizen_next_steps: string[]; source_url: string | null }[],
  };
  await page.addInitScript(() => {
    (window as any).__speechStarts = 0;
    (window as any).__spoken = 0;
    (window as any).SpeechRecognition = class {
      lang = "";
      continuous = false;
      interimResults = false;
      onresult: any;
      onend: any;
      onerror: any;
      start() {
        (window as any).__speechStarts++;
        (window as any).__recognition = this;
      }
      stop() {
        this.onend?.();
      }
      abort() {}
    };
    window.speechSynthesis.speak = () => {
      (window as any).__spoken++;
    };
    navigator.geolocation.getCurrentPosition = (success: any) =>
      success({ coords: { latitude: 19.15, longitude: 77.3, accuracy: 5 } });
  });
  const draft = (extra = {}) => ({
    draft_id: "browser-draft-1",
    stream_token: "synthetic-stream-token",
    status: "NEEDS_INFO",
    citizen_message: "Please share the location.",
    intent: "NEW_GRIEVANCE",
    draft_card: {
      category_id: "C003",
      category_label: "Water supply",
      responsible_department_id: "D002",
      broad_location_taluka: "Nanded",
      broad_location_locality: "Ward 2",
      scrubbed_summary: "Water leak at Ward 2",
      urgency: "MEDIUM",
    },
    attachments: [],
    ...extra,
  });
  await page.route("**/api/**", async (route) => {
    const req = route.request(),
      url = new URL(req.url());
    let body: any;
    try {
      body = req.postDataJSON();
    } catch {
      body = req.postData();
    }
    const streaming = url.pathname === "/api/intake/chat/stream";
    const chat = streaming || url.pathname === "/api/intake/chat";
    const path = chat
      ? body?.draft_id
        ? "/api/intake/session/browser-draft-1/reply"
        : "/api/intake/session/start"
      : url.pathname;
    if (streaming && state.dropStream) {
      await route.fulfill({
        contentType: "text/event-stream",
        body: 'event: delta\ndata: {"text":"partial "}\n\n',
      });
      return;
    }
    state.calls.push({
      url: path,
      body,
      auth: req.headers().authorization,
    });
    let result: any = {};
    if (path === "/api/reference/talukas")
      result = { talukas: ["Nanded", "Hadgaon"] };
    else if (path === "/api/reference/categories")
      result = {
        categories: [
          { category_id: "C003", label: "Water supply", department_id: "D002" },
          { category_id: "C001", label: "Roads", department_id: "D001" },
        ],
      };
    else if (path.endsWith("/session/start"))
      result = draft({
        ui_actions: [{ type: "REQUEST_LOCATION" }],
        ...(state.locationReview
          ? { missing_required_fields: ["location_spot"] }
          : {}),
        ...(state.missingLocation
          ? {
              draft_card: {
                category_id: "C003",
                category_label: "Water supply",
                responsible_department_id: "D002",
                scrubbed_summary: "Water leak",
                urgency: "MEDIUM",
              },
            }
          : {}),
      });
    else if (path.endsWith("/location-review"))
      result = draft({
        status: "AWAITING_CONFIRM",
        needs_location_triage: true,
        citizen_message: "Review your draft and submit it for officer review.",
      });
    else if (path.endsWith("/location"))
      result = draft({
        citizen_message: "You can add photos.",
        ui_actions: [{ type: "REQUEST_IMAGES" }],
      });
    else if (path.endsWith("/attachments") && req.method() === "POST")
      result = draft({
        ui_actions: [{ type: "REQUEST_IMAGES" }],
        attachments: [
          { id: "photo-1", preview_url: "/api/attachments/photo-1" },
        ],
      });
    else if (path.includes("/attachments/photo-1") && req.method() === "DELETE")
      result = draft({ ui_actions: [{ type: "REQUEST_IMAGES" }] });
    else if (path.startsWith("/api/attachments/")) {
      await route.fulfill({
        path: "public/images/impact-water.jpg",
        contentType: "image/jpeg",
      });
      return;
    } else if (/\/attachments\/(done|skip)$/.test(path))
      result = draft({
        status: "AWAITING_CONFIRM",
        citizen_message: "Please review your draft.",
      });
    else if (path.endsWith("/reply")) {
      result = draft({
        status: "AWAITING_CONFIRM",
        citizen_message: "Your corrected draft is ready.",
        draft_card: {
          category_id: "C003",
          broad_location_taluka: "Nanded",
          category_label: "Water supply",
          responsible_department_id: "D002",
          scrubbed_summary: "Water leak at Ward 4",
          broad_location_locality: "Ward 4",
        },
      });
    } else if (path.endsWith("/edit")) {
      if (state.failEdit) {
        state.failEdit = false;
        await route.fulfill({
          status: 503,
          json: { detail: "Temporary service issue" },
        });
        return;
      }
      result = draft({
        status: "AWAITING_CONFIRM",
        draft_card: {
          category_id: "C003",
          category_label: "Water supply",
          responsible_department_id: "D002",
          broad_location_taluka: "Nanded",
          broad_location_locality: "Ward 4",
          urgency: "MEDIUM",
          scrubbed_summary: "Water leak at Ward 4",
          ...body,
        },
      });
    } else if (path.endsWith("/confirm")) {
      state.confirmed++;
      result = { grievance_id: gid, status: "SUBMITTED", receipt_token: token };
    } else if (path.endsWith("/feedback")) {
      state.status = body.decision === "DISPUTE" ? "DISPUTED" : "CLOSED";
      result = { accepted: true, grievance_id: gid, status: state.status };
    } else if (path.endsWith("/messages")) {
      result = { messages: [] };
    } else if (/\/grievances\/GRV-/.test(path) && !path.endsWith("/claim"))
      result = {
        grievance_id: gid,
        status: state.status,
        category_label: "Water supply",
        scrubbed_summary: "Water leak repaired",
        responsible_department_id: "D002",
        resolution_text: "Repair completed.",
        official_notices: state.officialNotices,
        resolution_photos: [
          { id: "proof-1", preview_url: "/api/attachments/proof-1" },
        ],
        stages: state.stages || [
          { key: "submitted", state: "done", at: "2026-12-27T10:00:00Z" },
          { key: "confirmation", state: "current" },
          { key: "closed", state: "pending" },
        ],
      };
    else if (path.endsWith("/login"))
      result = {
        token: "synthetic-account-token",
        email: "citizen@example.test",
      };
    else if (path.endsWith("/me"))
      result = { email: "citizen@example.test", is_verified: false };
    else if (path === "/api/citizen/drafts")
      result = { drafts: [] };
    else if (path === "/api/citizen/grievances")
      result = {
        total: 1,
        grievances: [
          {
            grievance_id: gid,
            status: state.status,
            category_label: "Water supply",
          },
        ],
      };
    if (streaming) {
      await route.fulfill({
        contentType: "text/event-stream",
        body: `event: delta\ndata: ${JSON.stringify({ text: result.citizen_message })}\n\nevent: done\ndata: ${JSON.stringify(result)}\n\n`,
      });
      return;
    }
    await route.fulfill({ json: result });
  });
  return state;
}
for (const width of [320, 390, 1440])
  test(`landing, gating, comparisons and language at ${width}px`, async ({
    page,
  }) => {
    await fixtures(page);
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "Your voice. A better Nanded." }),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    const moreExamples = page.locator(".landing-more-examples");
    await expect(moreExamples).not.toHaveAttribute("open");
    await expect(page.locator(".hero-banner img")).toHaveAttribute(
      "src",
      /nwcmc-official-building/,
    );
    const featured = page.locator(".impact-featured");
    await featured.scrollIntoViewIfNeeded();
    await expect(featured.locator(".before img")).toBeVisible();
    await expect(featured.locator(".after img")).toBeVisible();
    await expect(featured.locator(".before img")).toHaveAttribute(
      "src",
      /impact-water-v2/,
    );
    const slider = featured.getByRole("slider");
    await slider.press("ArrowRight");
    await expect(slider).toHaveValue("51");
    await moreExamples.locator("summary").click();
    await expect(moreExamples.locator(".comparison-pair")).toHaveCount(4);
    await expect(moreExamples.locator(".comparison-pair").first()).toBeVisible();
    await page.goto("/report");
    await expect(
      page.getByRole("heading", { name: "Sign in", exact: true }),
    ).toBeVisible();
    await expect(page.locator("#message")).toHaveCount(0);
    await page
      .getByRole("button", { name: "File anonymously", exact: true })
      .click();
    await expect(page.locator("#message")).toBeVisible();
    expect(await page.evaluate(() => (window as any).__speechStarts)).toBe(0);
    await page.locator(".language select").selectOption("mr");
    await expect(
      page.getByRole("heading", { name: "नागरी समस्येची तक्रार" }),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await page.screenshot({
      path: `/private/tmp/nivaran-react-chat-${width}.png`,
      fullPage: true,
    });
  });
test("anonymous creation, dictation draft, location, photos, correction, receipt and resolution feedback", async ({
  page,
}) => {
  const state = await fixtures(page);
  await page.goto("/");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .first()
    .click();
  await page.getByRole("button", { name: "Dictate a draft" }).click();
  await page.waitForFunction(() => Boolean((window as any).__recognition));
  await page.evaluate(() => {
    (window as any).__recognition.onresult({
      results: [[{ transcript: "Water leak near the school" }]],
    });
  });
  await page.getByRole("button", { name: "Stop dictation" }).click();
  await expect(page.locator("#message")).toHaveValue(
    "Water leak near the school",
  );
  expect(state.calls.filter((c) => c.url.endsWith("/start"))).toHaveLength(0);
  await page.locator("#message").fill("Water leak near the school, Ward 2");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await page.getByRole("button", { name: "Share current location" }).click();
  await expect(page.getByRole("button", { name: "Add photos" })).toBeEnabled();
  await page
    .locator("input[type=file]")
    .setInputFiles("public/images/impact-water.jpg");
  await expect(
    page.getByRole("button", { name: "Remove photo 1" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Remove photo 1" }).click();
  await page.getByRole("button", { name: "Continue without photos" }).click();
  await page.getByRole("button", { name: "Edit details", exact: true }).click();
  const urgency = page
    .getByRole("dialog")
    .getByRole("combobox", { name: "Urgency", exact: true });
  await expect(urgency).toHaveCSS("border-radius", "10px");
  await expect(
    urgency.getByRole("option", { name: "Normal", exact: true }),
  ).toHaveAttribute("value", "MEDIUM");
  await page
    .getByRole("textbox", { name: "Exact address / place", exact: true })
    .fill("Ward 4 school gate");
  state.failEdit = true;
  await page.getByRole("button", { name: "Update draft" }).click();
  await expect(page.getByRole("dialog")).toContainText(
    "Temporary service issue",
  );
  expect(state.confirmed).toBe(0);
  await page.getByRole("button", { name: "Update draft" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.locator(".review-card")).toContainText(
    "Water leak at Ward 4",
  );
  await page.getByRole("button", { name: "Confirm & submit" }).click();
  await expect(page.locator(".receipt-card")).toContainText(gid);
  expect(state.confirmed).toBe(1);
  expect(
    state.calls.find((c) => c.url.endsWith("/start"))?.auth,
  ).toBeUndefined();
  await page
    .locator(".receipt-card")
    .getByRole("link", { name: "Track grievance" })
    .click();
  await expect(page.locator(".timeline")).toContainText("Citizen confirmation");
  await expect(page.locator(".proof-grid img")).toBeVisible();
  await page
    .getByRole("button", { name: "Confirm resolution", exact: true })
    .click();
  await expect(page.locator(".status-panel h2")).toHaveText("Closed");
  await page.getByLabel("Response details").fill("Water is leaking again.");
  await page
    .getByRole("button", { name: "Dispute resolution", exact: true })
    .click();
  await expect(page.locator(".status-panel h2")).toHaveText("Disputed");
  expect(await page.evaluate(() => (window as any).__spoken)).toBe(0);
  await page.screenshot({
    path: "/private/tmp/nivaran-react-tracking.png",
    fullPage: true,
  });
});
test("account signup, authenticated filing, history, verification and logout", async ({
  page,
}) => {
  const state = await fixtures(page);
  await page.goto("/signin");
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .first()
    .click();
  await page.getByLabel("Full name").fill("Sample Citizen");
  await page.getByLabel("Mobile number").fill("9876543210");
  await page.getByLabel("Email", { exact: true }).fill("citizen@example.test");
  await page.getByLabel("Password", { exact: true }).fill("SyntheticPass123");
  await page
    .locator("form")
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(page.locator("#message")).toBeVisible();
  await expect(page.locator(".chat-heading")).toContainText("Citizen account");
  await expect(page.locator(".chat-shell")).not.toContainText(
    "citizen@example.test",
  );
  await page.locator("#message").fill("A broken streetlight in Ward 3");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  expect(state.calls.find((c) => c.url.endsWith("/start"))?.auth).toBe(
    "Bearer synthetic-account-token",
  );
  const workspace = page.getByRole("complementary", {
    name: "Grievance workspace",
  });
  await workspace.getByRole("button", { name: "Workspace" }).click();
  await expect(workspace.getByRole("link", { name: "My cases" })).toHaveCount(
    0,
  );
  await workspace.getByRole("button", { name: "Workspace" }).click();
  await workspace.getByRole("link", { name: "My cases", exact: true }).click();
  await expect(page.locator(".case-row").first()).toContainText(gid);
  await page.getByRole("button", { name: "Send verification email" }).click();
  await expect(page.getByText("Check your inbox", { exact: false })).toBeVisible();
  await page
    .getByRole("link", { name: "File a grievance", exact: true })
    .click();
  await expect(page.locator(".bubble.user")).toContainText(
    "A broken streetlight",
  );
  await workspace
    .getByRole("button", { name: "Sign out", exact: true })
    .click();
  await page.goto("/cases");
  await expect(
    page.getByRole("heading", { name: "Sign in", exact: true }),
  ).toBeVisible();
});
test("invalid tracking ID fails locally and never requests a case", async ({
  page,
}) => {
  const state = await fixtures(page);
  await page.goto("/track");
  await page.getByLabel("Grievance ID", { exact: true }).fill("../officer");
  await page.getByRole("button", { name: "Look up", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Enter a grievance ID");
  expect(
    state.calls.filter((c) => c.url.includes("/grievances/")),
  ).toHaveLength(0);
});

test("comparison images wait until they approach the viewport", async ({
  page,
}) => {
  await fixtures(page);
  await page.setViewportSize({ width: 390, height: 844 });
  const images: string[] = [];
  page.on("request", (request) => {
    if (/impact-.*(?:jpg|webp)/.test(request.url())) images.push(request.url());
  });
  await page.goto("/");
  await expect(page.locator(".hero h1")).toBeVisible();
  expect(images).toHaveLength(0);
  await page.locator(".featured-comparison").scrollIntoViewIfNeeded();
  await expect.poll(() => images.length).toBeGreaterThan(0);
  expect(new Set(images).size).toBeLessThan(5);
});

test("legacy Flutter worker retires its caches and preserves unrelated browser caches", async ({
  page,
}) => {
  await fixtures(page);
  await page.goto("/track");
  await expect(
    page.getByRole("heading", { name: "Track grievance", exact: true }),
  ).toBeVisible();
  await page.evaluate(async () => {
    await (
      await caches.open("flutter-app-cache")
    ).put("/old-flutter-test", new Response("old"));
    await (
      await caches.open("unrelated-app-cache-test")
    ).put("/preserved-test", new Response("keep"));
    await navigator.serviceWorker.register("/flutter_service_worker.js");
  });
  await expect
    .poll(async () =>
      page.evaluate(
        async () => !(await caches.keys()).includes("flutter-app-cache"),
      ),
    )
    .toBe(true);
  await expect
    .poll(async () =>
      page.evaluate(
        async () => (await navigator.serviceWorker.getRegistrations()).length,
      ),
    )
    .toBe(0);
  expect(
    await page.evaluate(async () =>
      (await caches.keys()).includes("unrelated-app-cache-test"),
    ),
  ).toBe(true);
});

test("Edit Details cancels safely and rejects an empty description", async ({
  page,
}) => {
  const state = await fixtures(page);
  await page.goto("/");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .first()
    .click();
  await expect(page.locator(".chat-heading .badge")).toHaveCount(0);
  await page.locator("#message").fill("Water leak at Ward 2");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Share current location" }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "Share current location" }).click();
  await expect(
    page.getByRole("button", { name: "Continue without photos" }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "Continue without photos" }).click();
  await page.getByRole("button", { name: "Edit details", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Update draft" }),
  ).toBeDisabled();
  await page
    .getByRole("textbox", { name: "Issue description", exact: true })
    .fill("   ");
  await expect(
    page.getByRole("button", { name: "Update draft" }),
  ).toBeDisabled();
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.locator(".review-card")).toContainText(
    "Water leak at Ward 2",
  );
  expect(state.confirmed).toBe(0);
  expect(state.calls.filter((c) => c.url.endsWith("/reply"))).toHaveLength(0);
});

test("password reset request and token confirmation stay within existing account APIs", async ({
  page,
}) => {
  const state = await fixtures(page);
  await page.goto("/signin");
  await page.getByRole("button", { name: "Forgot password?" }).click();
  await page.getByLabel("Email", { exact: true }).fill("citizen@example.test");
  await page.getByRole("button", { name: "Send reset instructions" }).click();
  await expect(page.getByRole("status")).toContainText("If an account exists");
  await page.getByRole("button", { name: "I have a reset token" }).click();
  await page
    .getByLabel("Reset token", { exact: true })
    .fill("synthetic-password-reset");
  await page.getByLabel("Password", { exact: true }).fill("SyntheticReset123");
  await page
    .getByRole("button", { name: "Update password", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Sign in", exact: true }),
  ).toBeVisible();
  expect(
    state.calls.find((c) => c.url.endsWith("/password-reset/confirm"))?.body,
  ).toEqual({
    token: "synthetic-password-reset",
    new_password: "SyntheticReset123",
  });
});

test("email verification removes its capability from the URL and past-case linking works", async ({
  page,
}) => {
  const state = await fixtures(page);
  await page.addInitScript(() =>
    sessionStorage.setItem(
      "nivaran-react-account",
      JSON.stringify({
        token: "synthetic-account-token",
        email: "citizen@example.test",
      }),
    ),
  );
  await page.goto("/#verify_email=synthetic-verification-token");
  await expect(
    page.getByRole("status").filter({ hasText: "Email verified" }),
  ).toBeVisible();
  expect(new URL(page.url()).hash).toBe("");
  expect(
    state.calls.find((c) => c.url.endsWith("/verify-email/confirm"))?.body,
  ).toEqual({ token: "synthetic-verification-token" });
  await page.getByRole("link", { name: "My cases", exact: true }).click();
  await page.getByText("Link a past grievance", { exact: true }).click();
  await page.getByLabel("Grievance ID", { exact: true }).fill(gid);
  await page.getByLabel("Receipt token", { exact: true }).fill(token);
  await page.getByRole("button", { name: "Link case", exact: true }).click();
  await expect(page.locator(".workspace").getByRole("status")).toContainText(
    "Case linked",
  );
  expect(
    state.calls.find((c) => c.url.endsWith("/claim"))?.body.receipt_token,
  ).toBe(token);
});

test("unknown pages provide a route back to the portal", async ({ page }) => {
  await fixtures(page);
  await page.goto("/missing-citizen-page");
  await expect(
    page.getByRole("heading", { name: "Page not found" }),
  ).toBeVisible();
  await page
    .locator("main")
    .getByRole("link", { name: "Home", exact: true })
    .click();
  await expect(page.locator(".hero h1")).toBeVisible();
});

test("missing taluka and landmark prompt visibly and block submission until explicitly supplied", async ({
  page,
}) => {
  const state = await fixtures(page);
  state.missingLocation = true;
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .first()
    .click();
  await page.locator("#message").fill("There is a water leak");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  const form = page.locator(".location-details");
  await expect(form).toHaveCount(0);
  await page.getByRole("button", { name: "Enter manually" }).click();
  await expect(form).toBeVisible();
  await expect(
    form.getByRole("combobox", { name: "Taluka", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Confirm & submit" }),
  ).toHaveCount(0);
  await form
    .getByRole("combobox", { name: "Taluka", exact: true })
    .selectOption("Nanded");
  await form
    .getByRole("textbox", { name: "Exact address / place", exact: true })
    .fill("Ward 4 school gate");
  await form
    .getByRole("textbox", { name: "Nearby landmark", exact: true })
    .fill("Central school");
  await form.getByRole("button", { name: "Save location details" }).click();
  await expect(
    page.getByRole("button", { name: "Confirm & submit" }),
  ).toBeEnabled();
  const edit = state.calls.filter((c) => c.url.endsWith("/edit")).at(-1);
  expect(edit?.body).toEqual({
    broad_location_taluka: "Nanded",
    address: "Ward 4 school gate",
    nearby_landmark: "Central school",
  });
  expect(state.confirmed).toBe(0);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "/private/tmp/nivaran-react-report-mobile.png",
    fullPage: true,
  });
});

test("structured editor saves typed fields and optional dictation without confirming", async ({
  page,
}) => {
  const state = await fixtures(page);
  await page.goto("/");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .first()
    .click();
  await page.locator("#message").fill("Water leak near school Nanded");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await page.getByRole("button", { name: "Share current location" }).click();
  await page.getByRole("button", { name: "Continue without photos" }).click();
  await page.getByRole("button", { name: "Edit details", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByRole("textbox", { name: "Issue description", exact: true })
    .fill("Water leak outside Ward 4 school");
  await dialog
    .getByRole("button", { name: "Dictate Issue description", exact: true })
    .click();
  await page.waitForFunction(() => Boolean((window as any).__recognition));
  await page.evaluate(() =>
    (window as any).__recognition.onresult({
      results: [[{ transcript: "since yesterday" }]],
    }),
  );
  await dialog
    .getByRole("button", {
      name: "Stop dictation for Issue description",
      exact: true,
    })
    .click();
  await expect(
    dialog.getByRole("textbox", { name: "Issue description", exact: true }),
  ).toHaveValue("Water leak outside Ward 4 school since yesterday");
  await expect(
    dialog.getByRole("combobox", { name: "Priority", exact: true }),
  ).toHaveCount(0);
  await expect(
    dialog.getByRole("combobox", { name: "Category", exact: true }),
  ).toHaveCount(0);
  await dialog.getByRole("button", { name: "Update draft" }).click();
  await expect(dialog).toHaveCount(0);
  expect(state.calls.find((c) => c.url.endsWith("/edit"))?.body).toEqual({
    scrubbed_summary: "Water leak outside Ward 4 school since yesterday",
  });
  expect(state.confirmed).toBe(0);
  expect(await page.evaluate(() => (window as any).__spoken)).toBe(0);
});

test("mobile loads responsive WebP images and can scroll with hidden scrollbars", async ({
  page,
}) => {
  await fixtures(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const hero = page.locator(".hero-banner img");
  await hero.scrollIntoViewIfNeeded();
  await expect(hero).toBeVisible();
  await expect
    .poll(() =>
      hero.evaluate(
        (img: HTMLImageElement) => img.complete && img.naturalWidth > 0,
      ),
    )
    .toBe(true);
  expect(
    await hero.evaluate((img: HTMLImageElement) => img.currentSrc),
  ).toMatch(/optimized\/.*-640-.*\.webp$/);
  expect(await page.locator(".brand img").getAttribute("srcset")).toContain(
    "64w",
  );
  expect(
    await page.evaluate(
      () => getComputedStyle(document.documentElement).scrollbarWidth,
    ),
  ).toBe("none");
  await page.mouse.wheel(0, 600);
  await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(0);
});

for (const width of [320, 1440])
  test(`tracking status, refresh and private feedback at ${width}px`, async ({
    page,
  }) => {
    const state = await fixtures(page);
    state.status = "IN_REVIEW";
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/track");
    await expect(page.locator(".tracking-empty")).toBeVisible();
    await page
      .getByRole("textbox", { name: "Grievance ID", exact: true })
      .fill(gid);
    await page.getByRole("button", { name: "Look up", exact: true }).click();
    await expect(page.locator(".current-status")).toHaveText("In Review");
    await expect(page.locator(".status-next-step")).toContainText(
      "department is reviewing",
    );
    await expect(page.locator(".tracking-journey")).toContainText(
      "1 / 3 steps complete",
    );
    state.status = "RESOLVED_PENDING_ACK";
    await page.getByRole("button", { name: "Refresh", exact: true }).click();
    await expect(page.locator(".status-next-step")).toContainText(
      "reported a resolution",
    );
    await expect(
      page.getByRole("button", { name: "Confirm resolution", exact: true }),
    ).toBeDisabled();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    expect(state.confirmed).toBe(0);
    await page.screenshot({
      path: `/private/tmp/nivaran-react-status-${width}.png`,
      fullPage: true,
    });
  });

test("tracking displays an officer notice citation without a source link", async ({ page }) => {
  const state = await fixtures(page);
  state.officialNotices = [{
    notice_id: "a3e812f1-4a87-4ef5-9d95-4417d2fea210", revision: 1, title: "Scheduled electricity outage",
    summary_en: "Power is scheduled to return at 4 p.m.",
    citizen_next_steps: ["Check your supply after 4 p.m."], source_url: null,
  }];
  await page.goto("/track?id=" + gid);
  const notice = page.locator(".official-notice");
  await expect(notice.getByRole("heading", { name: "Scheduled electricity outage" })).toBeVisible();
  await expect(notice).toContainText(state.officialNotices[0].notice_id);
  await expect(notice.getByRole("link")).toHaveCount(0);
});

test("Flutter-style timeline shows every supplied step, due dates and pending states", async ({
  page,
}) => {
  const state = await fixtures(page);
  state.status = "IN_REVIEW";
  state.stages = [
    { key: "submitted", state: "done", at: "2026-12-27T10:00:00Z" },
    { key: "assigned", state: "done", at: "2026-12-27T10:05:00Z" },
    { key: "officer_review", state: "done", at: "2026-12-27T10:10:00Z" },
    { key: "inspection", state: "done", at: "2026-12-27T10:20:00Z" },
    {
      key: "work",
      state: "current",
      at: "2026-12-27T10:30:00Z",
      due_at: "2026-12-29T10:00:00Z",
      detail: "scheduled",
    },
    { key: "confirmation", state: "pending" },
    { key: "closed", state: "pending" },
  ];
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/track?id=" + gid);
  const timeline = page.locator(".case-timeline");
  await expect(timeline.locator("li")).toHaveCount(7);
  for (const name of [
    "Submitted",
    "Department assigned",
    "Officer review",
    "Site inspection",
    "Resolution work",
    "Citizen confirmation",
    "Closed",
  ])
    await expect(
      timeline.getByRole("heading", { name, exact: true }),
    ).toBeVisible();
  await expect(timeline.locator('[aria-current="step"]')).toContainText(
    "Due by",
  );
  await expect(timeline.locator(".state-pending")).toHaveCount(2);
  await expect(timeline.locator(".state-pending").first()).toContainText(
    "Not started",
  );
  await expect(page.getByRole("progressbar")).toHaveAttribute("value", "4");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "/private/tmp/nivaran-react-full-timeline.png",
    fullPage: true,
  });
});

test("Deepgram receives audio and keeps the detected Marathi transcript editable", async ({
  page,
}) => {
  const state = await fixtures(page);
  await page.addInitScript(() => {
    Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
      value: async () => ({ getTracks: () => [{ stop() {} }] }),
    });
    window.MediaRecorder = class {
      static isTypeSupported() {
        return true;
      }
      mimeType = "audio/webm;codecs=opus";
      state = "inactive";
      ondataavailable: ((event: { data: Blob }) => void) | undefined;
      onstop: (() => void) | undefined;
      start() {
        this.state = "recording";
      }
      stop() {
        this.state = "inactive";
        this.ondataavailable?.({ data: new Blob(["synthetic audio"]) });
        this.onstop?.();
      }
    } as unknown as typeof MediaRecorder;
  });
  await page.route("**/api/speech/status", (route) =>
    route.fulfill({ json: { available: true } }),
  );
  await page.route("**/api/speech/stt?*", async (route) => {
    expect(route.request().headers()["content-type"]).toBe(
      "audio/webm;codecs=opus",
    );
    expect(route.request().postData()).toBe("synthetic audio");
    expect(
      new URL(route.request().url()).searchParams.get("language_hint"),
    ).toBe("en");
    await route.fulfill({
      json: { transcript: "नांदेडमध्ये पाण्याची गळती", language: "mr" },
    });
  });
  await page.goto("/");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .first()
    .click();
  await page.getByRole("button", { name: "Dictate a draft" }).click();
  await expect(
    page.getByText("Recording with Deepgram", { exact: false }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Stop dictation" }).click();
  await expect(page.locator("#message")).toHaveValue("नांदेडमध्ये पाण्याची गळती");
  expect(state.calls.some((call) => call.url.endsWith("/session/start"))).toBe(
    false,
  );
  await page.locator("#message").press("Enter");
  await expect
    .poll(
      () =>
        state.calls.find((call) => call.url.endsWith("/session/start"))?.body,
    )
    .toMatchObject({
      language_code: "mr",
      transcript_source: "server_stt",
    });
});

test("location and photo controls appear only for explicit agent actions", async ({
  page,
}) => {
  const report = {
    draft_id: "tool-sequence",
    stream_token: "synthetic-stream-token",
    status: "NEEDS_INFO",
    draft_card: {},
  };
  await page.route(/\/api\/intake\/chat\/stream(?:\?.*)?$/, (route) =>
    route.fulfill({
      status: 503,
      json: { detail: "Use non-streaming intake" },
    }),
  );
  await page.route(/\/api\/intake\/chat(?:\?.*)?$/, async (route) => {
    const { text } = route.request().postDataJSON();
    if (text === "Hello") {
      await route.fulfill({
        json: {
          ...report,
          citizen_message: "What civic issue would you like to report?",
          missing_required_fields: ["location_spot"],
          ui_actions: [],
        },
      });
    } else if (text.includes("water")) {
      await route.fulfill({
        json: {
          ...report,
          citizen_message: "Where is the leak?",
          ui_actions: [{ type: "REQUEST_LOCATION", allow_manual: true }],
        },
      });
    } else {
      await route.fulfill({
        json: {
          ...report,
          citizen_message: "Would you like to add a photo?",
          ui_actions: [{ type: "REQUEST_IMAGES", max_files: 3 }],
        },
      });
    }
  });
  await page.goto("/");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .first()
    .click();
  const composer = page.locator("#message");
  await composer.fill("Hello");
  await composer.press("Enter");
  await expect(
    page.getByText("What civic issue would you like to report?"),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Share current location" }),
  ).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Add photos" })).toHaveCount(0);
  await composer.fill("A water pipe is leaking");
  await composer.press("Enter");
  await expect(
    page.getByRole("button", { name: "Share current location" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Add photos" })).toHaveCount(0);
  await composer.fill("Shivaji Chowk, Nanded");
  await composer.press("Enter");
  await expect(
    page.getByRole("button", { name: "Share current location" }),
  ).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Add photos" })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Continue without photos" }),
  ).toBeVisible();
});

test("stop finishes dictation for review before the citizen sends once", async ({
  page,
}) => {
  const state = await fixtures(page);
  await page.goto("/");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .first()
    .click();
  await page.locator("#message").fill("In Nanded");
  await page.getByRole("button", { name: "Dictate a draft" }).click();
  await page.waitForFunction(() => Boolean((window as any).__recognition));
  await page.evaluate(() => {
    const recognition = (window as any).__recognition;
    recognition.onresult({
      results: [[{ transcript: "there is a broken pipe" }]],
    });
    recognition.stop = () => {
      setTimeout(() => {
        recognition.onresult({
          results: [[{ transcript: "there is a leaking water pipe" }]],
        });
        recognition.onend();
      }, 200);
    };
  });
  await expect(page.locator("#message")).toHaveValue(
    "In Nanded there is a broken pipe",
  );
  const send = page.getByRole("button", { name: "Send message" });
  await expect(send).toBeDisabled();
  await page.getByRole("button", { name: "Stop dictation" }).click();
  await expect(page.locator("#message")).toHaveValue(
    "In Nanded there is a leaking water pipe",
  );
  expect(
    state.calls.filter((call) => call.url.endsWith("/session/start")),
  ).toHaveLength(0);
  await expect(send).toBeEnabled();
  await send.click();
  await expect(page.locator(".bubble.user")).toContainText(
    "In Nanded there is a leaking water pipe",
  );
  await expect
    .poll(() =>
      state.calls.filter((call) => call.url.endsWith("/session/start")),
    )
    .toHaveLength(1);
});

test("mobile drawer switches saved receipts and returns to the intact draft", async ({
  page,
}) => {
  const first = "GRV-2026-000124";
  const second = "GRV-2026-000125";
  const receipts = [first, second].map((grievance_id) => ({
    grievance_id,
    status: "IN_REVIEW",
  }));
  await fixtures(page);
  await page.addInitScript((entries) => {
    sessionStorage.setItem("nivaran-react-guest", "true");
    sessionStorage.setItem(
      "nivaran-react-guest-receipts",
      JSON.stringify(entries),
    );
  }, receipts);
  await page.route(/\/api\/grievances\/GRV-2026-00012[45]$/, (route) =>
    route.fulfill({
      json: {
        grievance_id: new URL(route.request().url()).pathname.split("/").at(-1),
        status: "IN_REVIEW",
      },
    }),
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/report");
  await page.locator("#message").fill("An unfinished report");
  await page.getByRole("button", { name: "Workspace" }).click();
  await page
    .getByRole("dialog")
    .getByRole("link", { name: new RegExp(first) })
    .click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.locator(".status-panel")).toContainText(first);
  await page.getByRole("button", { name: "Workspace" }).click();
  await page
    .getByRole("dialog")
    .getByRole("link", { name: new RegExp(second) })
    .click();
  await expect(page.locator(".status-panel")).toContainText(second);
  await page.getByRole("button", { name: "Workspace" }).click();
  await page
    .getByRole("dialog")
    .getByRole("link", { name: "File a grievance" })
    .click();
  await expect(page.locator("#message")).toHaveValue("An unfinished report");
});

test("ask an officer to review an unknown exact location without filing automatically", async ({
  page,
}) => {
  const state = await fixtures(page);
  state.locationReview = true;
  await page.goto("/");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .first()
    .click();
  await page
    .locator("#message")
    .fill(
      "There is a pipeline leak in Nanded taluka, but I don't know the exact place.",
    );
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await page
    .getByRole("button", {
      name: "I don’t know the exact location",
      exact: true,
    })
    .click();
  await expect(
    page.getByRole("button", { name: "Confirm & submit", exact: true }),
  ).toBeEnabled();
  expect(
    state.calls.filter((call) => call.url.endsWith("/location-review")),
  ).toHaveLength(1);
  expect(state.confirmed).toBe(0);
});

test("chat falls back after a partial stream and only shows the final reply once", async ({
  page,
}) => {
  const state = await fixtures(page);
  state.dropStream = true;
  await page.goto("/");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .first()
    .click();
  await page
    .locator("#message")
    .fill("Water leak at the school in Loha taluka");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await expect(
    page.getByText("Please share the location.", { exact: true }),
  ).toHaveCount(1);
  await expect(page.getByText("partial", { exact: true })).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Share current location" }),
  ).toBeVisible();
});

test("blocked location permission keeps the draft and allows a GPS retry", async ({
  page,
}) => {
  const state = await fixtures(page);
  await page.goto("/");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .first()
    .click();
  await page.locator("#message").fill("Water leak near Shivaji Chowk");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await page.evaluate(() => {
    navigator.geolocation.getCurrentPosition = (_success, failure) => {
      failure?.({ code: 1 } as GeolocationPositionError);
    };
  });
  const locationButton = page.getByRole("button", {
    name: "Share current location",
    exact: true,
  });
  await locationButton.click();
  await expect(page.getByRole("alert")).toContainText(
    "Location access is blocked",
  );
  await expect(
    page.getByRole("link", { name: "Open portal in a new tab" }),
  ).toHaveAttribute("target", "_blank");
  expect(
    state.calls.filter((call) => call.url.endsWith("/location")),
  ).toHaveLength(0);
  await page.getByRole("button", { name: "Enter manually" }).click();
  await expect(page.getByRole("combobox", { name: "Taluka" })).toBeVisible();
  await page.evaluate(() => {
    navigator.geolocation.getCurrentPosition = (success) =>
      success({
        coords: { latitude: 19.15, longitude: 77.32, accuracy: 8 },
      } as GeolocationPosition);
  });
  await locationButton.click();
  await expect(page.getByRole("button", { name: "Add photos" })).toBeVisible();
  expect(
    state.calls.filter((call) => call.url.endsWith("/location")),
  ).toHaveLength(1);
  await expect(
    page.getByRole("link", { name: "Open portal in a new tab" }),
  ).toHaveCount(0);
});

test("GPS timeout offers a browser retry without submitting coordinates", async ({
  page,
}) => {
  const state = await fixtures(page);
  await page.goto("/");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .first()
    .click();
  await page.locator("#message").fill("Water leak near Shivaji Chowk");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await page.evaluate(() => {
    navigator.geolocation.getCurrentPosition = (_success, failure) => {
      failure?.({ code: 3 } as GeolocationPositionError);
    };
  });
  await page
    .getByRole("button", { name: "Share current location", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText(
    "Your browser didn’t return a location",
  );
  await expect(
    page.getByRole("link", { name: "Open portal in a new tab" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Enter manually" }),
  ).toBeEnabled();
  await expect(
    page.getByRole("link", { name: "Amazon Location", exact: true }),
  ).toHaveCount(0);
  expect(
    state.calls.filter((call) => call.url.endsWith("/location")),
  ).toHaveLength(0);
});

test("signed-in citizen resumes a reminded draft and retries one submission on reconnect", async ({ page }) => {
  await fixtures(page);
  await page.addInitScript(() => sessionStorage.setItem("nivaran-react-account", JSON.stringify({
    email: "citizen@example.test", citizen_id: "citizen-1", token: "synthetic-account-token",
  })));
  await page.route("**/api/citizen/drafts", route => route.fulfill({ json: { drafts: [{
    draft_id: "pending-web-draft", status: "AWAITING_CONFIRM", category_label: "Water supply",
    updated_at: "2026-12-30T12:00:00Z", reply_requested: true,
  }] } }));
  await page.route("**/api/citizen/drafts/pending-web-draft/resume", route => route.fulfill({ json: {
    draft_id: "pending-web-draft", stream_token: "synthetic-stream-token", status: "AWAITING_CONFIRM",
    intent: "NEW_GRIEVANCE", policy_version: "V4", attachments: [],
    reminders: ["Your report is still saved."],
    draft_card: { category_id: "C003", category_label: "Water supply", scrubbed_summary: "Water leak at Ward 2", broad_location_taluka: "Nanded" },
  } }));
  const attempts: string[] = [];
  await page.route("**/api/intake/session/pending-web-draft/submit", async route => {
    const { recovery_token } = route.request().postDataJSON();
    attempts.push(recovery_token);
    if (attempts.length === 1) await route.abort("internetdisconnected");
    else await route.fulfill({ json: { grievance_id: gid, status: "SUBMITTED", receipt_token: token } });
  });
  await page.goto("/cases");
  const saved = page.getByRole("region", { name: "Unfinished reports" });
  await expect(saved).toContainText("Your reply is needed");
  await saved.getByRole("link").click();
  await expect(page.getByText("Your report is still saved.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Confirm & submit" }).click();
  await expect(page.getByText(/Submission pending/)).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect(page.locator(".receipt-card")).toContainText(gid);
  expect(attempts).toHaveLength(2);
  expect(attempts[1]).toBe(attempts[0]);
});
