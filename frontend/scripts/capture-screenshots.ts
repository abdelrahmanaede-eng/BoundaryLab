// Capture real screenshots from the running BoundaryLab application.
import { chromium } from "@playwright/test";
import path from "path";

const BASE = process.env.E2E_BASE_URL || "http://127.0.0.1:3000";
const OUT = path.resolve(__dirname, "../../docs/screenshots");

async function main() {
  const browser = await chromium.launch({ channel: "chrome" });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
  const page = await context.newPage();

  await page.goto(BASE);
  await page.getByTestId("login-button").click();
  await page.getByTestId("nav-overview").waitFor();
  await page.getByTestId("load-demo-button").click();
  await page.getByText("Demo loaded:", { exact: false }).waitFor();
  await page.screenshot({ path: path.join(OUT, "01-overview-dark.png"), fullPage: true });

  await page.getByTestId("theme-toggle").click();
  await page.screenshot({ path: path.join(OUT, "02-overview-light.png"), fullPage: true });
  await page.getByTestId("theme-toggle").click();

  await page.getByTestId("nav-agent-testing").click();
  await page.getByRole("heading", { name: "Agent Testing Studio" }).waitFor();
  await page.getByRole("heading", { name: "Execution Results" }).waitFor();
  await page.screenshot({ path: path.join(OUT, "03-agent-testing.png"), fullPage: true });

  await page.getByTestId("nav-security").click();
  await page.locator('[data-testid^="finding-evidence-"]').first().click();
  await page.getByRole("dialog").waitFor();
  await page.screenshot({ path: path.join(OUT, "04-security-evidence.png"), fullPage: false });

  await page.getByRole("button", { name: "Close" }).click();
  await page.getByTestId("nav-integrations").click();
  await page.getByRole("heading", { name: "Enterprise Integration Hub" }).waitFor();
  await page.screenshot({ path: path.join(OUT, "05-integrations.png"), fullPage: true });

  await page.getByTestId("nav-drift").click();
  await page.getByRole("heading", { name: "Detected Changes" }).waitFor();
  await page.screenshot({ path: path.join(OUT, "06-api-drift.png"), fullPage: true });

  await browser.close();
  console.log("Screenshots saved to", OUT);
}

main().catch((e) => { console.error(e); process.exit(1); });
