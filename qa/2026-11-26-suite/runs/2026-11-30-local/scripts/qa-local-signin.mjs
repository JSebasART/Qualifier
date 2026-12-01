// Signs a persistent Chromium profile in to the LOCAL web (localhost:3000),
// the same kind of profile qa/2026-11-26-suite/run_suite.mjs `auth` makes by
// hand. The password comes from TEST_ACCOUNTS_PASSWORD (--env-file) and is
// never printed.
//   node --env-file=<workspace>/.env qa-local-signin.mjs <profile dir> <email>
import { createRequire } from "node:module";

const require = createRequire("C:/Users/Sebas/Documents/projects/Qualifier/web/package.json");
const { chromium } = require("@playwright/test");

const BASE = "http://localhost:3000";
const [dir, email] = process.argv.slice(2);
const password = process.env.TEST_ACCOUNTS_PASSWORD;
if (!dir || !email || !password) {
  console.log("usage: node --env-file=.env qa-local-signin.mjs <profile dir> <email>");
  process.exit(2);
}

const context = await chromium.launchPersistentContext(dir, {
  headless: true,
  viewport: { width: 1360, height: 900 },
  locale: "es-SV",
  timezoneId: "America/El_Salvador",
});
const page = context.pages()[0] ?? (await context.newPage());
await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
await page.getByLabel("Correo", { exact: true }).fill(email);
await page.getByLabel("Contraseña", { exact: true }).fill(password);
await page.getByRole("button", { name: "Iniciar sesión" }).click();
try {
  await page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 60_000 });
} catch {
  const said = await page.locator('[role="alert"], [aria-live]').allInnerTexts().catch(() => []);
  console.log(`still on the sign-in page: ${said.join(" | ")}`);
}
await page.waitForTimeout(3000);
const cookies = await context.cookies(BASE);
console.log(
  `signed in: ${cookies.some((c) => /^sb-.*-auth-token/.test(c.name))}; at ${new URL(page.url()).pathname}; ` +
    `heading: ${(await page.locator("h1").first().innerText().catch(() => "-")).trim()}`
);
await context.close();
