import { test, expect } from "@playwright/test";
const base = process.env.ADMIN_TEST_URL || "http://127.0.0.1:4176";
async function apiFixtures(page: any) {
  await page.route("**/api/**", async (route: any) => {
    const path = new URL(route.request().url()).pathname;
    if (path.includes("/reference/"))
      return route.fulfill({
        json: { categories: [], departments: [], talukas: [] },
      });
    if (path.includes("/public/"))
      return route.fulfill({ json: { grievances: [] } });
    if (
      path.includes("/incidents/") ||
      path.includes("/department/work-orders")
    )
      return route.fulfill({ json: { incidents: [], orders: [] } });
    return route.fulfill({
      status: 503,
      json: { detail: "Synthetic preview data unavailable" },
    });
  });
}
test("officer login and public logs share green palette", async ({ page }) => {
  await apiFixtures(page);
  await page.goto(base);
  await expect(page.locator(".desk-signin")).toBeVisible();
  await expect(page.locator(".desk-signin .btn-primary")).toHaveCSS(
    "background-color",
    "rgb(35, 99, 84)",
  );
  await page.screenshot({
    path: "/private/tmp/nivaran-react-officer-login.png",
    fullPage: true,
  });
  await page.getByRole("link", { name: "Public AI Transparency" }).click();
  await expect(
    page.getByRole("heading", { name: "Public AI Transparency" }),
  ).toBeVisible();
  await expect(page.locator(".public-transparency")).toHaveCSS(
    "background-color",
    "rgb(250, 251, 252)",
  );
  await expect(page.getByRole("button", { name: "Find trace" })).toHaveCSS(
    "background-color",
    "rgb(35, 99, 84)",
  );
  await page.screenshot({
    path: "/private/tmp/nivaran-react-public-logs.png",
    fullPage: true,
  });
});
for (const role of ["RESOLVING_OFFICER", "OFFICER", "SUPER_ADMIN"])
  test(`consistent ${role} dashboard shell`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await apiFixtures(page);
    await page.addInitScript((role) => {
      sessionStorage.setItem(
        "nivaran-officer-session",
        JSON.stringify({
          token: "synthetic-dashboard-token",
          role,
          username: "synthetic",
          department_id: role === "OFFICER" ? "D002" : null,
          taluka_scope: null,
        }),
      );
    }, role);
    await page.goto(
      base +
        (role === "RESOLVING_OFFICER"
          ? "/addressal/queue"
          : role === "OFFICER"
            ? "/resolver/work-orders"
            : "/dashboard"),
    );
    if (role !== "SUPER_ADMIN") {
      await expect(page.locator(".desk-shell")).toBeVisible();
      expect(
        await page
          .locator(".desk-shell")
          .evaluate((e) =>
            getComputedStyle(e).getPropertyValue("--desk-accent").trim(),
          ),
      ).toBe("#236354");
    } else {
      await expect(page.locator("body")).toHaveCSS(
        "background-color",
        "rgb(250, 251, 252)",
      );
    }
    await page.screenshot({
      path: `/private/tmp/nivaran-react-${role}.png`,
      fullPage: true,
    });
    expect(errors).toEqual([]);
  });

for (const [level,label] of [['DUTY','Duty Officer'],['SUPERVISOR','Supervisor'],['SENIOR','Senior Officer']]) {
  test(`department workspace displays ${label} exactly`, async ({page})=>{
    await apiFixtures(page);
    await page.addInitScript(({level})=>sessionStorage.setItem('nivaran-officer-session',JSON.stringify({token:'synthetic-role',role:'OFFICER',department_level:level,username:level.toLowerCase()+'.d002',department_id:'D002',taluka_scope:null})),{level});
    await page.goto(base+'/resolver/work-orders');
    await expect(page.locator('.desk-role strong')).toHaveText(label);
    await expect(page.locator('body')).not.toContainText(/Department (Resolver )?Officer/i);
    await page.getByRole('link',{name:'Switch account',exact:true}).click();
    const account=page.getByLabel('Role or department');
    for(const name of ['Duty Officer','Supervisor','Senior Officer']) {
      // The reference fixture has no departments; verify role groups still exist.
      await expect(account.locator(`optgroup[label="${name}"]`)).toHaveCount(1);
    }
  });
}
