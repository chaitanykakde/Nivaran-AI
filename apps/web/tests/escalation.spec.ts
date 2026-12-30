import { test, expect } from "@playwright/test";
const gid = "GRV-2026-000123";
const event = {
  event_id: "demo-event",
  kind: "ADVANCED",
  to_level: "SENIOR",
  occurred_at: "2026-12-29T15:30:00Z",
  level_due_at: "2026-12-29T21:30:00Z",
};

test("private citizen tracking shows service and owner deadlines with escalation history", async ({
  page,
}) => {
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.includes("/reference/"))
      return route.fulfill({ json: { talukas: [], categories: [] } });
    return route.fulfill({
      json: {
        grievance_id: gid,
        status: "DISPUTED",
        category_label: "Road damage",
        submitted_at: "2026-12-25T04:00:00Z",
        escalation: {
          level: "SENIOR",
          service_due_at: "2026-12-28T18:30:00Z",
          level_due_at: event.level_due_at,
          policy_version: "V4",
          intervention_required: true,
          history: [event],
          notifications: [
            {
              kind: "ADVANCED",
              level: "SENIOR",
              delivered_at: event.occurred_at,
            },
          ],
        },
      },
    });
  });
  await page.goto("/track");
  await page
    .getByRole("textbox", { name: "Grievance ID", exact: true })
    .fill(gid);
  await page.getByRole("button", { name: "Look up", exact: true }).click();
  const panel = page.getByRole("region", { name: "Escalation ownership" });
  await expect(panel).toContainText("Addressal Officer");
  await expect(panel).toContainText("Service deadline");
  await expect(panel).toContainText("Officer’s response due");
  await expect(panel).toContainText("Addressal Officer needs to review this now");
  await expect(panel).toContainText("1 updates are available");
});

test("officer inbox shows delivered notifications and failed delivery without inventing success", async ({
  page,
}) => {
  await page.addInitScript(() =>
    sessionStorage.setItem(
      "nivaran-officer-session",
      JSON.stringify({
        token: "synthetic-officer-token",
        username: "synthetic",
        role: "RESOLVING_OFFICER",
        department_id: null,
        taluka_scope: null,
      }),
    ),
  );
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/sla-notifications")) return route.fulfill({json:{reminders:[{event_id:"sla-test",incident_code:"INC-2026-000001",tier:"BREACHED",due_at:event.level_due_at,recorded_at:event.occurred_at,audience_key:"ADDRESSAL"}]}});
    if (path.endsWith("/notifications"))
      return route.fulfill({
        json: {
          notifications: [
            {
              notification_id: "demo-inbox",
              grievance_id: gid,
              department_id: "D021",
              level: "SENIOR",
              kind: "ADVANCED",
              level_due_at: event.level_due_at,
              delivered_at: event.occurred_at,
            },
          ],
        },
      });
    if (path.endsWith("/sla-delivery-status")) return route.fulfill({json:{deliveries:[]}});
    if (path.endsWith("/delivery-status"))
      return route.fulfill({
        json: {
          deliveries: [
            {
              event_id: "failed-event",
              grievance_id: gid,
              status: "FAILED",
              retry_count: 5,
            },
          ],
        },
      });
    if (path.endsWith("/" + gid))
      return route.fulfill({
        json: {
          grievance_id: gid,
          display_name: "Demo senior officer — Road Inspection Cell",
          level: "SENIOR",
          service_due_at: "2026-12-28T18:30:00Z",
          level_due_at: event.level_due_at,
          policy_version: "V4",
          intervention_required: true,
          history: [event],
        },
      });
    return route.fulfill({
      json: {
        incidents: [],
        orders: [],
        categories: [],
        departments: [],
        talukas: [],
      },
    });
  });
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(
    (process.env.ADMIN_TEST_URL || "http://127.0.0.1:5174") +
      "/addressal/escalations",
  );
  await expect(
    page.getByRole("heading", {
      name: "Responsibility and deadlines",
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page.getByText("Needs attention", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: gid, exact: true }).click();
  await expect(
    page.getByText("Sample senior officer — Road Inspection Cell"),
  ).toBeVisible();
  await expect(
    page.getByText("The Senior Officer’s deadline has passed.", {
      exact: false,
    }),
  ).toBeVisible();
  await expect(page.getByRole("heading",{name:"Work deadline reminders"})).toBeVisible();
  await expect(page.getByText("Work is overdue",{exact:true})).toBeVisible();
  expect(errors).toEqual([]);
});

for (const level of ["DUTY", "SUPERVISOR", "SENIOR"]) {
  test(`${level} uses the department portal and forwards without mobile overflow`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 900 });
    await page.addInitScript((department_level) => sessionStorage.setItem("nivaran-officer-session", JSON.stringify({
      token: "synthetic-role-session", role: "OFFICER", department_level,
      department_id: "D002", taluka_scope: null, username: department_level.toLowerCase()+".d002",
    })), level);
    let forwarded: any = null;
    await page.route("**/api/**", async route => {
      const path = new URL(route.request().url()).pathname;
      if(path.endsWith("/forward")) { forwarded=route.request().postDataJSON(); return route.fulfill({json:{forwarded:true}}); }
      if(path.includes("/reference/")) return route.fulfill({json:{categories:[],departments:[],talukas:[]}});
      if(path.endsWith("/sla-notifications")) return route.fulfill({json:{reminders:[]}});
      if(path.endsWith("/notifications")) return route.fulfill({json:{notifications:[{
        notification_id:"notice",grievance_id:gid,department_id:"D002",level,
        kind:"ADVANCED",level_due_at:event.level_due_at,delivered_at:event.occurred_at,
      }]}});
      if(path.includes("/escalations/")) return route.fulfill({json:{
        grievance_id:gid,display_name:level.toLowerCase()+".d002",level,
        service_due_at:event.level_due_at,level_due_at:event.level_due_at,
        policy_version:"V4",intervention_required:false,history:[],
      }});
      return route.fulfill({json:{incidents:[],orders:[]}});
    });
    await page.goto((process.env.ADMIN_TEST_URL || "http://127.0.0.1:5174")+"/resolver/escalations");
    await page.getByRole("button",{name:gid,exact:true}).click();
    const label=level==="SENIOR"?"Request Addressal Officer intervention":"Forward to "+(level==="DUTY"?"Supervisor":"Senior Officer");
    await expect(page.getByRole("button",{name:label,exact:true})).toBeVisible();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    page.once("dialog",dialog=>dialog.accept("Need the next officer to coordinate pending field repairs"));
    await page.getByRole("button",{name:label,exact:true}).click();
    await expect.poll(()=>forwarded?.from_level).toBe(level);
    expect(forwarded.request_id).toMatch(/^[0-9a-f-]{36}$/);
  });
}
