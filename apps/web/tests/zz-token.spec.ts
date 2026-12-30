import { test, expect } from "@playwright/test";
for (const width of [390, 1280])
  test(`token box ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.route("**/api/**", (r) => {
      const url = r.request().url();
      const ok = (r.request().postData() || "").includes("right-token");
      if (url.endsWith("/private-status") && !ok)
        return r.fulfill({
          status: 403,
          json: { detail: "Valid case receipt required" },
        });
      if (url.endsWith("/messages"))
        return r.fulfill({ json: { messages: [] } });
      return r.fulfill({
        json: {
          grievance_id: "GRV-2026-000123",
          status: "IN_REVIEW",
          stages: [],
        },
      });
    });
    await page.goto("/track");
    await page
      .getByRole("textbox", { name: "Grievance ID" })
      .fill("GRV-2026-000123");
    const token = page.locator("#track-receipt");
    await expect(page.getByLabel("Receipt token", { exact: true })).toHaveCount(
      1,
    );
    await token.fill("wrong-token-wrong-token");
    await page.getByRole("button", { name: "Look up", exact: true }).click();
    await expect(
      page.getByText("does not match this grievance ID"),
    ).toBeVisible();
    await token.fill("right-token-right-token");
    await page.getByRole("button", { name: "Show token" }).click();
    await expect(token).toHaveAttribute("type", "text");
    await page.getByRole("button", { name: "Hide token" }).click();
    await page.getByRole("button", { name: "Look up", exact: true }).click();
    await expect(page.locator(".token-verified")).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page
      .locator(".tracking-search")
      .screenshot({ path: `/tmp/nv3/token-${width}.png` });
  });
