import { test, expect } from "@playwright/test";

test("policy questions preserve false, integer and exact enum answers before confirmation", async ({
  page,
}) => {
  const answers: Record<string, unknown> = {};
  let saved = false;
  const draft = () => ({
    draft_id: "policy-browser-draft",
    stream_token: "synthetic-policy-stream-token",
    policy_version: "V4",
    status: saved ? "AWAITING_CONFIRM" : "NEEDS_INFO",
    questions: [],
    citizen_message: saved
      ? "Please review this report."
      : "Please answer the current policy questions.",
    draft_card: {
      category_id: "C001",
      category_label: "Road damage",
      responsible_department_id: "D021",
      broad_location_taluka: "Loha",
      scrubbed_summary: "Road damage near the school",
    },
    field_definitions: [
      {
        field_id: "access_blocked",
        prompt: "Is access blocked?",
        type: "boolean",
        constraint: "",
      },
      {
        field_id: "days_seen",
        prompt: "How many days?",
        type: "integer",
        constraint: "0..365",
      },
      {
        field_id: "channel",
        prompt: "Which channel?",
        type: "enum",
        constraint: "road|drain",
      },
    ],
    policy_answers: saved ? answers : {},
    field_errors: saved
      ? []
      : [{ field_id: "access_blocked", code: "missing" }],
  });
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.includes("/reference/"))
      return route.fulfill({ json: { categories: [], talukas: [] } });
    if (path.endsWith("/policy-answers")) {
      Object.assign(answers, route.request().postDataJSON().policy_answers);
      saved = true;
      return route.fulfill({ json: draft() });
    }
    if (path.endsWith("/chat/stream"))
      return route.fulfill({
        contentType: "text/event-stream",
        body: `event: done\ndata: ${JSON.stringify(draft())}\n\n`,
      });
    return route.fulfill({ json: draft() });
  });
  await page.goto("/report");
  await page
    .getByRole("button", { name: "File anonymously", exact: true })
    .click();
  await page
    .locator("#message")
    .fill("There is road damage near the school in Loha");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await expect(
    page.getByRole("form", { name: "Policy questions" }),
  ).toBeVisible();
  await page.getByLabel("Is access blocked?").selectOption("false");
  await page.getByLabel("How many days?").fill("0");
  await page.getByLabel("Which channel?").selectOption("drain");
  await page.getByRole("button", { name: "Save details", exact: true }).click();
  await expect(page.getByLabel("Is access blocked?")).toHaveValue("false");
  expect(answers).toEqual({
    access_blocked: false,
    days_seen: 0,
    channel: "drain",
  });
  await expect(
    page.getByRole("button", { name: "Confirm", exact: false }).first(),
  ).toBeVisible();
});

test('known reply preference is shown without a source question and can be changed', async ({ page }) => {
  let selected = 'portal';
  const draft = () => ({
    draft_id:'reply-default',stream_token:'synthetic-token',policy_version:'V4',status:'NEEDS_INFO',
    questions:[],citizen_message:'Please review the report.',
    draft_card:{category_id:'C003',category_label:'Pipeline leakage',responsible_department_id:'D022',broad_location_taluka:'Nanded',scrubbed_summary:'Pipeline leakage near school'},
    field_definitions:[{field_id:'channel',prompt:'Preferred reply channel',type:'enum',constraint:'portal|sms|email'}],
    policy_answers:{channel:selected},field_errors:[],
  });
  await page.route('**/api/**', route => {
    const path = new URL(route.request().url()).pathname;
    if(path.includes('/reference/')) return route.fulfill({json:{categories:[],talukas:[]}});
    if(path.endsWith('/policy-answers')) selected=route.request().postDataJSON().policy_answers.channel;
    if(path.endsWith('/chat/stream')) return route.fulfill({contentType:'text/event-stream',body:`event: done\ndata: ${JSON.stringify(draft())}\n\n`});
    return route.fulfill({json:draft()});
  });
  await page.goto('/report');
  await page.getByRole('button',{name:'File anonymously',exact:true}).click();
  await page.locator('#message').fill('A pipeline is leaking near school in Nanded');
  await page.getByRole('button',{name:'Send message',exact:true}).click();
  await expect(page.locator('.policy-reply-preference')).toContainText('Citizen portal');
  await expect(page.getByLabel('Preferred reply channel')).toHaveCount(0);
  await page.getByRole('button',{name:'Change reply preference',exact:true}).click();
  await page.getByLabel('Preferred reply channel').selectOption('email');
  await page.getByRole('button',{name:'Save details',exact:true}).click();
  await expect.poll(()=>selected).toBe('email');
});
