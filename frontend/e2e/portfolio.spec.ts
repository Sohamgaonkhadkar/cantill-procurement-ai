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
