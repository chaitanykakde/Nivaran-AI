import { test, expect } from "@playwright/test";
for (const width of [390, 1440])
  for (const lang of ["en", "hi", "mr"]) {
    test(`citizen hierarchy and private example at ${width}px in ${lang}`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript(
        (lang) =>
          sessionStorage.setItem(
            "nivaran-react-language",
            JSON.stringify(lang),
          ),
        lang,
      );
      await page.goto("/");
      await expect(page.locator("h1")).toHaveCount(1);
      await expect(page.locator(".hero .button.primary")).toHaveCount(1);
      await expect(page.locator(".landing-detail[open]")).toHaveCount(0);
      await page.locator(".hero-actions button").click();
      await expect(page.locator(".composer")).toBeVisible();
      const composer = await page.locator(".composer").boundingBox();
      expect(composer!.y + composer!.height).toBeLessThan(900);
      const examples = page.locator(".intake-examples");
      await expect(examples.locator("button").first()).not.toBeVisible();
      await examples.locator("summary").focus();
      await page.keyboard.press("Enter");
      await examples.locator("button").last().click();
      await expect(page.locator("#message")).toBeFocused();
      await expect(page.locator(".privacy-control input")).toBeChecked();
      await expect(page.locator("#message")).not.toHaveValue("");
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBeTruthy();
    });
  }
