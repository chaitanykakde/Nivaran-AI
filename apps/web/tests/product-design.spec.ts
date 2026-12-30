import { test, expect } from "@playwright/test";

for (const width of [320, 390, 768, 1440]) {
  test(`report controls stay readable and unobstructed with collapsed navigation at ${width}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.addInitScript(() => {
      sessionStorage.setItem("nivaran-react-guest", "true");
      sessionStorage.setItem("nivaran-workspace-expanded", "false");
    });
    await page.goto("/report");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Report a civic issue",
    );
    await expect(
      page.getByLabel("Describe the issue", { exact: true }),
    ).toBeVisible();
    const microphone = page.getByRole("button", {
      name: "Dictate a draft",
      exact: true,
    });
    await microphone.scrollIntoViewIfNeeded();
    const button = await microphone.boundingBox();
    const icon = await microphone.locator("svg").boundingBox();
    const label = await microphone.locator("span").boundingBox();
    expect(button!.width).toBeGreaterThanOrEqual(96);
    expect(button!.height).toBeGreaterThanOrEqual(44);
    expect(
      Math.abs(icon!.y + icon!.height / 2 - (label!.y + label!.height / 2)),
    ).toBeLessThan(2);
    expect(
      await microphone.evaluate((element) => {
        const bounds = element.getBoundingClientRect();
        return element.contains(
          document.elementFromPoint(
            bounds.x + bounds.width / 2,
            bounds.y + bounds.height / 2,
          ),
        );
      }),
    ).toBe(true);
    await page
      .locator("#message")
      .fill("A water pipe is leaking near the municipal school.");
    await expect(page.locator(".composer-send")).toBeEnabled();
    await expect(page.locator(".composer-send")).toContainText("Continue");
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  });
}

test("sign-in preserves entered values when revealing the password and switching form modes", async ({
  page,
}) => {
  await page.goto("/signin");
  await page.getByLabel("Email", { exact: true }).fill("citizen@example.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill("SyntheticPassword123");
  await page
    .getByRole("button", { name: "Show password", exact: true })
    .click();
  await expect(page.locator("#citizen-password")).toHaveAttribute(
    "type",
    "text",
  );
  await page
    .getByRole("button", { name: "Hide password", exact: true })
    .click();
  await expect(page.locator("#citizen-password")).toHaveValue(
    "SyntheticPassword123",
  );
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(page.getByLabel("Email", { exact: true })).toHaveValue(
    "citizen@example.test",
  );
  await expect(page.getByLabel("Full name", { exact: true })).toBeEmpty();
  await expect(page.locator(".site-header nav a.active")).toHaveCount(1);
});

test("tracking keeps the displayed case during refresh and recovers after a temporary failure", async ({
  page,
}) => {
  const id = "GRV-2026-000123";
  let reads = 0;
  let release: () => void = () => {};
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(`**/api/grievances/${id}`, async (route) => {
    reads += 1;
    if (reads === 2) {
      await held;
      return route.fulfill({
        status: 503,
        json: { detail: "Temporarily unavailable" },
      });
    }
    return route.fulfill({
      json: {
        grievance_id: id,
        status: "IN_REVIEW",
        scrubbed_summary: "Water leak near the school",
        stages: [],
      },
    });
  });
  await page.goto(`/track?id=${id}`);
  await expect(page.locator(".status-panel")).toContainText(
    "Water leak near the school",
  );
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Refreshing");
  await expect(page.locator(".status-panel")).toBeVisible();
  release();
  await expect(page.getByRole("alert")).toContainText(
    "Temporarily unavailable",
  );
  await expect(page.locator(".status-panel")).toContainText(id);
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(reads).toBe(3);
});

test("admin mobile navigation traps keyboard focus and Escape returns to the menu button", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() =>
    sessionStorage.setItem(
      "nivaran-officer-session",
      JSON.stringify({
        token: "synthetic-design-session",
        username: "preview",
        role: "SUPER_ADMIN",
        department_id: null,
        taluka_scope: null,
      }),
    ),
  );
  await page.route("**/api/**", (route) =>
    route.fulfill({
      status: 503,
      json: { detail: "Synthetic offline preview" },
    }),
  );
  await page.goto(
    (process.env.ADMIN_TEST_URL || "http://127.0.0.1:5174") + "/dashboard",
  );
  const menu = page.getByRole("button", { name: "Menu", exact: true });
  await menu.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Navigation", exact: true });
  await expect(dialog).toBeVisible();
  await expect(menu).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("Shift+Tab");
  expect(
    await dialog.evaluate((element) =>
      element.contains(document.activeElement),
    ),
  ).toBe(true);
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(menu).toBeFocused();
});

test("reduced motion keeps the local portal immediately usable", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/signin");
  await expect(page.locator(".auth-layout .panel")).toBeVisible();
  expect(
    await page
      .locator(".auth-layout .panel")
      .evaluate((element) => getComputedStyle(element).animationName),
  ).toBe("none");
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(page.getByLabel("Full name", { exact: true })).toBeVisible();
});

