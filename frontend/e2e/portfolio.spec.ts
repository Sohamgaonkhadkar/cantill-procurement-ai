import { expect, test } from "@playwright/test";

test("buyer investigates, reloads a paused case, inspects evidence and reviews", async ({
  page,
}, info) => {
  test.skip(
    !info.config.configFile?.includes(".portfolio."),
    "Run with playwright.portfolio.config.ts",
  );
  await page.goto("/investigations");
  const accountType = page.getByLabel("Account type");
  const role = page.getByLabel("Role", { exact: true });
  const password = page.getByLabel("Password", { exact: true });
  await expect(password).toHaveValue("corvo-portfolio-requester");
  await role.selectOption("admin");
  await expect(password).toHaveValue("corvo-portfolio-admin");
  await accountType.selectOption("individual");
  await expect(password).toHaveValue("");
  await accountType.selectOption("role");
  await expect(password).toHaveValue("corvo-portfolio-admin");
  await role.selectOption("buyer");
  await expect(password).toHaveValue("corvo-portfolio-buyer");
  await page.getByRole("button", { name: /sign in/i }).click();
  await page
    .getByRole("link", { name: "Investigations", exact: true })
    .first()
    .click();
  await page
    .getByRole("textbox", { name: "Buyer question" })
    .fill(
      "We need 500 industrial pumps by 30 September 2027. Investigate the eligible sourcing options.",
    );
  await page.getByRole("button", { name: "Start pump investigation" }).click();
  await expect(
    page.getByText(/Does the service fluid require 316L/),
  ).toBeVisible();
  await page.getByRole("button", { name: "Cast iron pump CP-500" }).click();
  await page.getByRole("button", { name: "Gather evidence" }).click();
  await page.getByRole("button", { name: "Pause investigation" }).click();
  const caseUrl = page.url();
  await page.reload();
  await role.selectOption("buyer");
  await expect(password).toHaveValue("corvo-portfolio-buyer");
  await page.getByRole("button", { name: /sign in/i }).click();
  await page
    .getByRole("link", { name: "Investigations", exact: true })
    .first()
    .click();
  await page
    .locator(`a[href="${new URL(caseUrl).pathname + new URL(caseUrl).search}"]`)
    .click();
  await page.getByRole("button", { name: "Resume investigation" }).click();
  await page.getByRole("button", { name: "Verify and build brief" }).click();
  await expect(
    page.getByRole("heading", { name: "Investigation brief" }),
  ).toBeVisible();
  await expect(page.getByText("RFP", { exact: true })).toBeVisible();
  await expect(page.getByText(/Supplier is Blocked/)).toBeVisible();
  await page.getByRole("button", { name: /Clause 5.6/ }).click();
  await expect(page.locator("#investigation-evidence")).toContainText(
    "Formal sourcing at or above INR 850000",
  );
  await page.getByRole("button", { name: "Prepare buyer review" }).click();
  await page.getByRole("link", { name: "Open buyer review" }).click();
  await expect(
    page.getByRole("heading", { name: "Review before committing" }),
  ).toBeVisible();
  await page
    .getByRole("textbox", { name: "Buyer reason" })
    .fill("Verified the cited fictional pump evidence");
  await page.getByRole("checkbox", { name: /I reviewed the evidence/ }).check();
  await page.getByRole("button", { name: "Approve recommendation" }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: /Recorded SRC-|Current status: approved/ })
      .first(),
  ).toBeVisible();
});

test("unified intake repairs a file and shows requests from both runs", async ({
  page,
}, info) => {
  test.skip(
    !info.config.configFile?.includes(".portfolio."),
    "Run with playwright.portfolio.config.ts",
  );
  await page.goto("/");
  await page.getByLabel("Role", { exact: true }).selectOption("buyer");
  await expect(page.getByLabel("Password", { exact: true })).toHaveValue(
    "corvo-portfolio-buyer",
  );
  await page.getByRole("button", { name: /sign in/i }).click();
  const primary = page.getByRole("navigation", { name: "Primary" });
  await primary
    .getByRole("link", { name: "Request Studio", exact: true })
    .click();
  await page.getByRole("link", { name: "Files and multiple items" }).click();
  const reference = "PORT-BROWSER-" + Date.now();
  const source =
    "Procurement export from a different schema\n" +
    "Request ID;Request Date;Site;SKU;Qty;Unit of Measure;Delivery Date;Priority\n" +
    reference +
    ";2027/09/15;PORT-PLANT;PORT-PUMP-CI;bad;ea;30 September 2027;routine\n";
  await page.getByLabel("Request file", { exact: true }).setInputFiles({
    name: "irregular-export.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(source),
  });
  await expect(
    page.getByRole("heading", { name: "Review 1 extracted lines" }),
  ).toBeVisible();
  await page
    .getByRole("region", { name: "Review extracted rows" })
    .getByRole("textbox", { name: "quantity", exact: true })
    .fill("500");
  const saved = page.waitForResponse(
    (res) => res.url().endsWith("/api/intake/process") && res.status() === 200,
  );
  await page.getByRole("button", { name: "Process reviewed lines" }).click();
  await saved;
  await page.getByText("Describe several items", { exact: true }).click();
  await page
    .getByRole("textbox", { name: "Item details" })
    .fill(
      "Need 12 units PORT-PUMP-CI and 15 units PORT-PUMP-SS at PORT-PLANT by 2027-09-30",
    );
  await page.getByRole("button", { name: "Extract items" }).click();
  await expect(
    page.getByRole("heading", { name: "Review 2 extracted lines" }),
  ).toBeVisible();
  // The real request date controls the policy; set the fictional fixture date for both lines.
  const dates = page
    .getByRole("region", { name: "Review extracted rows" })
    .getByRole("textbox", {
      name: "created at",
      exact: true,
    });
  await dates.nth(0).fill("2027-09-15");
  await dates.nth(1).fill("2027-09-15");
  const another = page.waitForResponse(
    (res) => res.url().endsWith("/api/intake/process") && res.status() === 200,
  );
  await page.getByRole("button", { name: "Process reviewed lines" }).click();
  const second = await (await another).json();
  await primary.getByRole("link", { name: "Buyer Inbox", exact: true }).click();
  await expect(page.getByLabel("Processing run", { exact: true })).toHaveValue(
    "",
  );
  await page.getByRole("textbox", { name: /Search item/ }).fill(reference);
  await expect(
    page.getByRole("row").filter({ hasText: reference }),
  ).toBeVisible();
  await page
    .getByRole("textbox", { name: /Search item/ })
    .fill(second.input[0].pr_no);
  await expect(
    page.getByRole("row").filter({ hasText: second.input[0].pr_no }),
  ).toHaveCount(2);
  await primary.getByRole("link", { name: "Overview", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Purchase requests", exact: true }),
  ).toBeVisible();
  await page.getByLabel("Search purchase requests").fill(reference);
  await expect(
    page.getByRole("row").filter({ hasText: reference }),
  ).toBeVisible({ timeout: 15000 });
});
