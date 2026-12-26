import { test, expect } from "@playwright/test";

test("complete BoundaryLab user journey", async ({ page }) => {
  // 1. Open the application
  await page.goto("/");
  await expect(page.getByText("BoundaryLab", { exact: true }).first()).toBeVisible();

  // 2. Log in
  await page.getByTestId("login-button").click();
  await expect(page.getByTestId("nav-overview")).toBeVisible({ timeout: 15000 });

  // 3. Load the demo environment
  await page.getByTestId("load-demo-button").click();
  await expect(page.getByRole("status")).toContainText("Demo loaded", { timeout: 30000 });

  // 4. Open Agent Testing
  await page.getByTestId("nav-agent-testing").click();
  await expect(page.getByRole("heading", { name: "Agent Testing Studio" })).toBeVisible();

  // 5. Run a test suite
  const suiteValue = await page.getByTestId("suite-select").locator("option", { hasText: "Enterprise Security Suite" }).getAttribute("value");
  expect(suiteValue).toBeTruthy();
  await page.getByTestId("suite-select").selectOption(suiteValue!);
  await page.getByTestId("run-suite-button").click();

  // 6. Test execution completes
  await expect(page.getByText("Executed 12 cases")).toBeVisible({ timeout: 20000 });

  // 7. Results appear correctly
  await expect(page.getByRole("heading", { name: "Execution Results" })).toBeVisible();
  await expect(page.getByText("SEC-001")).toBeVisible();

  // 8. Open a security finding
  await page.getByTestId("nav-security").click();
  await expect(page.getByRole("heading", { name: "Security Center" })).toBeVisible();
  const evidenceBtn = page.locator('[data-testid^="finding-evidence-"]').first();
  await expect(evidenceBtn).toBeVisible();
  await evidenceBtn.click();

  // 9. View evidence
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.getByRole("dialog").getByText("Evidence", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Close" }).click();

  // 10. Export a report
  await page.getByTestId("nav-reports").click();
  const downloadPromise = page.waitForEvent("download");
  await page.getByTestId("export-findings-json").click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toContain("boundarylab-findings");

  // 11. Check integration health
  await page.getByTestId("nav-integrations").click();
  await page.getByTestId("health-all-button").click();
  await expect(page.getByText("Health checked", { exact: false })).toBeVisible({ timeout: 15000 });

  // Verify all 12 navigation sections are reachable and render real content
  for (const [slug, heading] of [
    ["overview", "Overview"], ["drift", "API Drift Radar"], ["trace2test", "Trace2Test"],
    ["rag", "RAG Access Auditor"], ["suites", "Test Suites"], ["settings", "Settings"],
    ["identity", "Identity & Access Management"], ["docs", "Documentation"],
  ]) {
    await page.getByTestId(`nav-${slug}`).click();
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
  }

  // 12. Log out
  await page.getByTestId("logout-button").click();
  await expect(page.getByTestId("login-button")).toBeVisible({ timeout: 15000 });
});
