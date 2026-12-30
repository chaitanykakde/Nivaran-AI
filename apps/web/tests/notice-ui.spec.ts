import { test, expect, type Page } from "@playwright/test";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
const shots = fileURLToPath(
  new URL("../../../.local/notice-ui-review/", import.meta.url),
);

const base = process.env.ADMIN_TEST_URL || "http://127.0.0.1:5174";
const categories = [
  {
    category_id: "C004",
    label: "Water supply",
    department_id: "D002",
    sensitive: false,
    identity_hiding: false,
  },
  {
    category_id: "C001",
    label: "Road damage",
    department_id: "D001",
    sensitive: false,
    identity_hiding: false,
  },
  {
    category_id: "C060",
    label: "New V4 public service",
    department_id: "D028",
    sensitive: false,
    identity_hiding: false,
  },
];
const departments = [
  { department_id: "D002", department_name: "Water Supply" },
  { department_id: "D001", department_name: "Roads" },
  { department_id: "D028", department_name: "New Public Services" },
];
const talukas = [
  { taluka_id: "T015", taluka_name: "Nanded" },
  { taluka_id: "T001", taluka_name: "Ardhapur" },
];
const pending = {
  notice_id: "synthetic-notice",
  run_id: "synthetic-run",
  title: "Water supply schedule",
  status: "PENDING_REVIEW",
  notice_type: "SCHEDULE_ROUTINE",
  summary_en: "Supply follows the published schedule.",
  citizen_next_steps: ["Check the schedule."],
  department_ids: ["D002"],
  category_ids: ["C004"],
  taluka_scope: ["T015"],
  effective_from: "2027-01-01T00:00:00+05:30",
  valid_until: "2027-02-01T00:00:00+05:30",
};
async function fixture(
  page: Page,
  {
    role = "OFFICER",
    ready = true,
    area = null,
    notices = [] as any[],
    referenceFails = false,
    publicationAreas = null,
  }: {
    role?: string;
    ready?: boolean | null;
    area?: string | null;
    notices?: any[];
    referenceFails?: boolean;
    publicationAreas?: string[] | null;
  } = {},
) {
  await page.addInitScript(
    ({ role, area }) =>
      sessionStorage.setItem(
        "nivaran-officer-session",
        JSON.stringify({
          token: "synthetic-notice-ui-token",
          username: role === "OFFICER" ? "officer.d002" : "resolver",
          role,
          department_level: "DUTY",
          department_id: role === "OFFICER" ? "D002" : null,
          taluka_scope: area,
        }),
      ),
    { role, area },
  );
  const sent: any[] = [];
  const state = { referenceFails };
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.includes("/reference/")) {
      if (state.referenceFails)
        return route.fulfill({
          status: 503,
          json: { detail: "Reference choices unavailable" },
        });
      return route.fulfill({
        json: path.endsWith("/categories")
          ? { categories }
          : path.endsWith("/departments")
            ? { departments }
            : {
                taluka_ids: talukas,
                talukas: talukas.map((t) => t.taluka_name),
              },
      });
    }
    if (route.request().method() === "POST") {
      sent.push({ path, body: route.request().postDataJSON() });
      return route.fulfill({
        json: { notice_id: "synthetic-notice", status: "ACTIVE" },
      });
    }
    if (path.endsWith("/official-notices"))
      return route.fulfill({
        json: {
          notices,
          runs: [],
          sources: [],
          department_publication_areas: publicationAreas,
          ...(ready === null
            ? {}
            : { department_publication_available: ready }),
        },
      });
    return route.fulfill({
      json: { orders: [], incidents: [], notifications: [] },
    });
  });
  return { sent, state };
}
async function fillPublication(page: Page) {
  await page
    .getByLabel("Title", { exact: true })
    .fill("Planned service interruption");
  await page
    .getByLabel(/^Official notice link/)
    .fill("https://nanded.gov.in/notice/synthetic-water");
  await page
    .getByLabel("Summary", { exact: true })
    .fill("The published maintenance affects the selected area.");
  await page
    .getByLabel("Citizen next steps, one per line")
    .fill("Use the published supply hours.");
  await page.getByRole("listbox", { name: /^Categories/ }).selectOption("C004");
  await page
    .getByLabel("Matching phrases, separated by commas")
    .fill("water supply hours");
  await page.getByLabel("Effective date", { exact: true }).fill("2027-01-01");
  await page.getByLabel("Last valid date", { exact: true }).fill("2027-01-31");
}
for (const width of [1440, 390]) {
  test(`department scope uses readable names and keeps assigned area at ${width}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    const { sent } = await fixture(page, { area: "T015" });
    await page.goto(base + "/resolver/official-notices");
    await expect(
      page.getByRole("main").getByText("Water Supply", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("main").getByText("Nanded", { exact: true }),
    ).toBeVisible();
    const choices = page.getByRole("listbox", { name: /^Categories/ });
    await expect(choices.locator("option")).toHaveText(["Water supply"]);
    await expect(page.getByRole("listbox", { name: /^Areas/ })).toHaveCount(0);
    await expect(
      page.getByText(/Category IDs|Taluka IDs|Department IDs/),
    ).toHaveCount(0);
    await fillPublication(page);
    await page.screenshot({
      path: resolve(shots, `department-${width}.png`),
      fullPage: true,
    });
    await page
      .getByRole("button", { name: "Publish notice", exact: true })
      .click();
    await expect.poll(() => sent.length).toBe(1);
    expect(sent[0].body.summary).toMatchObject({
      department_ids: ["D002"],
      category_ids: ["C004"],
      taluka_scope: ["T015"],
    });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  });
  test(`department without a registered source shows an honest empty state at ${width}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await fixture(page, { ready: false });
    await page.goto(base + "/resolver/official-notices");
    await expect(
      page.getByText(/Publishing is unavailable/),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Publish notice", exact: true }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: "Check again", exact: true }),
    ).toBeVisible();
    await page.screenshot({
      path: resolve(shots, `no-source-${width}.png`),
      fullPage: true,
    });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  });
  test(`Addressal review supports new V4 choices and sends exact arrays at ${width}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    const { sent } = await fixture(page, {
      role: "RESOLVING_OFFICER",
      notices: [pending],
    });
    await page.goto(base + "/addressal/official-notices");
    await expect(
      page.getByText(
        "No official feeds are registered. You can upload a circular for review.",
      ),
    ).toBeVisible();
    await page.getByRole("button", { name: "Review", exact: true }).click();
    await expect(
      page.getByRole("listbox", { name: /^Categories/ }),
    ).toHaveValues(["C004"]);
    await page
      .getByRole("listbox", { name: /^Departments/ })
      .selectOption("D028");
    const choices = page.getByRole("listbox", { name: /^Categories/ });
    await expect(choices.locator("option")).toHaveText([
      "New V4 public service",
    ]);
    await expect(choices).toHaveValues([]);
    await choices.selectOption("C060");
    const areas = page.getByRole("listbox", { name: /^Areas/ });
    await areas.selectOption("ALL");
    await expect(areas).toHaveValues(["ALL"]);
    await areas.selectOption(["ALL", "T015", "T001"]);
    await expect(areas).toHaveValues(["T015", "T001"]);
    await page
      .getByLabel("Decision reason", { exact: true })
      .fill("Verified dates and service scope.");
    await expect(page.locator("button.desk-primary:enabled")).toHaveCount(1);
    await page.screenshot({
      path: resolve(shots, `addressal-review-${width}.png`),
      fullPage: true,
    });
    await page
      .getByRole("button", { name: "Approve notice", exact: true })
      .click();
    await expect.poll(() => sent.length).toBe(1);
    expect(sent[0].body.summary).toMatchObject({
      department_ids: ["D028"],
      category_ids: ["C060"],
      taluka_scope: ["T015", "T001"],
    });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  });
}

test("older notice response remains compatible while reference choices require a successful load", async ({
  page,
}) => {
  const { state } = await fixture(page, { ready: null, referenceFails: true });
  await page.goto(base + "/resolver/official-notices");
  await expect(
    page.getByRole("heading", { name: "Publish a department notice" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Publish notice", exact: true }),
  ).toBeDisabled();
  await expect(page.getByRole("alert")).toContainText(
    "Department and area choices are unavailable.",
  );
  state.referenceFails = false;
  await page
    .getByRole("button", { name: "Retry choices", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Publish notice", exact: true }),
  ).toBeEnabled();
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("Duty Officer opens the department publisher from a shared Addressal link", async ({ page }) => {
  const { sent } = await fixture(page, {
    publicationAreas: ["T015"],
    notices: [{ ...pending, status: "ACTIVE", source_url: "https://nwcmc.gov.in/circular" }],
  });
  await page.goto(base + "/addressal/official-notices");
  await expect(page).toHaveURL(/\/resolver\/official-notices$/);
  await expect(page.getByRole("heading", { name: "Department notices", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Upload a circular" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "View official notice" })).toHaveAttribute("href", "https://nwcmc.gov.in/circular");
  await expect(page.getByRole("listbox", { name: /^Areas/ })).toHaveCount(0);
  await fillPublication(page);
  await page.getByLabel(/^Official notice link/).clear();
  await page.getByRole("button", { name: "Publish notice", exact: true }).click();
  await expect.poll(() => sent.length).toBe(1);
  expect(sent[0].path).toBe("/api/officer/official-notices/department");
  expect(sent[0].body.source_url).toBeNull();
  expect(sent[0].body.summary.taluka_scope).toEqual(["T015"]);
});

test("Duty Officer can withdraw an owned notice after confirmation", async ({ page }) => {
  const owned = { ...pending, status: "ACTIVE", can_delete: true };
  const { sent } = await fixture(page, {
    notices: [owned, { ...pending, title: "Addressal circular", notice_id: "central", status: "ACTIVE" }],
  });
  await page.route("**/api/officer/official-notices/department/synthetic-notice", async route => {
    sent.push({ method: route.request().method() });
    Object.assign(owned, { status: "REVOKED", can_delete: false });
    await route.fulfill({ json: { notice_id: owned.notice_id, status: "REVOKED" } });
  });
  await page.goto(base + "/resolver/official-notices");
  const button = page.getByRole("button", { name: "Delete Water supply schedule" });
  await expect(page.getByRole("button", { name: "Delete Addressal circular" })).toHaveCount(0);
  page.once("dialog", dialog => dialog.dismiss());
  await button.click();
  expect(sent).toEqual([]);
  page.once("dialog", dialog => dialog.accept());
  await button.click();
  await expect(page.getByText("Notice deleted.")).toBeVisible();
  await expect(page.getByText("withdrawn", { exact: true })).toBeVisible();
  await expect(button).toHaveCount(0);
  expect(sent).toEqual([{ method: "DELETE" }]);
});
