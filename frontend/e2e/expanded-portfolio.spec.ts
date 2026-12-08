import { expect, test, type Page } from "@playwright/test";

const fixtureRun = "RUN-35746fe8e1ca724987fe";
const screenshots = process.env.CORVO_EXPANDED_SCREENSHOTS;

async function signIn(page: Page, route: string, role: "buyer" | "admin") {
  await page.goto("/");
  await page.getByLabel("Role", { exact: true }).selectOption(role);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  if (route === "/policy-reactor") {
    await page
      .getByRole("navigation", { name: "Primary" })
      .getByRole("link", { name: "Policy Reactor", exact: true })
      .click();
  }
}

test.describe("Banyan Forge Standard workspace", () => {
  test.describe.configure({ timeout: 90_000 });
  const eventually = expect.configure({ timeout: 20_000 });
  test.skip(
    process.env.CORVO_EXPANDED_E2E !== "true",
    "Requires the Standard fixture",
  );

  test("shows older requests and paginates the saved buyer investigations", async ({
    page,
  }) => {
    await signIn(page, "/", "buyer");
    await expect(
      page.getByRole("heading", { name: "Purchase requests", exact: true }),
    ).toBeVisible();
    await page.getByLabel("Search purchase requests").fill("DEMO-PR-BFS-00001");
    await eventually(
      page.getByRole("row").filter({ hasText: "DEMO-PR-BFS-00001" }).first(),
    ).toBeVisible();
    await page
      .getByRole("navigation", { name: "Primary" })
      .getByRole("link", { name: "Investigations", exact: true })
      .click();
    const saved = page.getByRole("complementary", { name: "Saved cases" });
    await expect(saved.getByRole("link")).toHaveCount(40);
    const firstCase = await saved
      .getByRole("link")
      .first()
      .getAttribute("href");
    await saved.getByRole("button", { name: "Next cases" }).click();
    await expect(saved.getByRole("link")).toHaveCount(5);
    await expect(
      saved.getByRole("button", { name: "Next cases" }),
    ).toBeDisabled();
    await saved.getByRole("button", { name: "Previous cases" }).click();
    await expect(saved.getByRole("link").first()).toHaveAttribute(
      "href",
      firstCase!,
    );
  });

  test("simulates the saved run and retains real before and after amounts", async ({
    page,
  }) => {
    await signIn(page, "/policy-reactor", "admin");
    const versions = page.getByRole("region", { name: "Policy versions" });
    await versions.getByRole("button", { name: /^BFS-01 / }).click();
    await page
      .getByLabel("Processing run", { exact: true })
      .selectOption(fixtureRun);
    await page.getByLabel("Simulation mode").selectOption("pinned");
    const response = page.waitForResponse(
      (result) =>
        result.url().includes("/api/policies/BFS-01/simulate") && result.ok(),
    );
    await page
      .getByRole("button", { name: "Simulate selected policy" })
      .click();
    const simulation = await (await response).json();
    expect(simulation.comparison.affected_lines).toBe(134);
    await eventually(page.getByText(/134 of \d+ lines changed/)).toBeVisible();
    await expect(
      page.getByRole("list", { name: "Route transitions" }),
    ).toContainText("RFQ → RFP");
    await expect(
      page.getByRole("table", { name: "Requirement value by route (INR)" }),
    ).toBeVisible();
    if (screenshots) {
      const impact = page.getByRole("heading", {
        name: "Policy impact",
        exact: true,
      });
      await impact.scrollIntoViewIfNeeded();
      await page.screenshot({
        path: `${screenshots}/banyan-policy-desktop.png`,
      });
    }
  });

  test("renders request history on a narrow mobile viewport", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await signIn(page, "/", "buyer");
    const search = page.getByLabel("Search purchase requests");
    await search.fill("DEMO-PR-BFS-00001");
    await eventually(
      page.getByRole("row").filter({ hasText: "DEMO-PR-BFS-00001" }).first(),
    ).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(390);
    if (screenshots) {
      await search.scrollIntoViewIfNeeded();
      await page.screenshot({
        path: `${screenshots}/banyan-overview-mobile.png`,
      });
    }
  });
});
