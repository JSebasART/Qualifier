// QA persona B01 against the LOCAL web, the Plan 5 way run_suite.mjs skips:
// register the client, fill the form, save a draft, drop the one PDF into
// «Subir documentos» with «Detectar automáticamente», wait for the
// classifier, then «Enviar a puntuación». Records the result in ui-log.json.
//   node qa-local-b01.mjs <profile dir> <run dir>
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import path from "node:path";

const require = createRequire("C:/Users/Sebas/Documents/projects/Qualifier/web/package.json");
const { chromium } = require("@playwright/test");

const BASE = "http://localhost:3000";
const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
const [profile, runDir] = process.argv.slice(2);
const manifest = JSON.parse(readFileSync(path.join(runDir, "files", "manifest.json"), "utf8"));
const persona = manifest.personas.find((p) => p.code === "B01");
const rec = persona.client_record;
const psql = (q) => execFileSync("docker", ["exec", "supabase_db_qualifier", "psql", "-U", "postgres", "-tAc", q], { encoding: "utf8" }).trim();

const entry = { kind: "persona", code: "B01", tenant: "seguros", product: persona.product, started_at: new Date().toISOString(), notes: [], attached: [], shots: [] };
const context = await chromium.launchPersistentContext(profile, { headless: true, viewport: { width: 1360, height: 900 }, locale: "es-SV", timezoneId: "America/El_Salvador" });
context.setDefaultTimeout(45_000);
const page = context.pages()[0] ?? (await context.newPage());
try {
  await page.goto(`${BASE}/clients/new`, { waitUntil: "domcontentloaded" });
  await page.locator("#full_name").fill(rec.full_name);
  await page.locator("#national_id").fill(rec.national_id);
  await page.locator("#date_of_birth").fill(rec.date_of_birth);
  await page.locator("#email").fill(rec.email);
  await page.locator("#phone").fill(rec.phone);
  await page.locator("#address_line1").fill(rec.address);
  await page.waitForTimeout(1500);
  await page.getByRole("button", { name: "Registrar cliente" }).click();
  await page.waitForURL(new RegExp(`/clients/${UUID}$`), { timeout: 45_000 });
  entry.client_id = page.url().match(new RegExp(UUID))[0];

  await page.goto(`${BASE}/applications/new?client=${entry.client_id}`, { waitUntil: "domcontentloaded" });
  await page.locator("#productId").selectOption({ label: persona.product_name });
  await page.locator('input[type="file"][data-doc-type="other"]').waitFor({ state: "attached" });
  for (const [key, value] of Object.entries(persona.form)) await page.locator(`#field-${key}`).fill(String(value));
  await page.getByRole("button", { name: "Guardar borrador" }).click();
  await page.waitForURL(new RegExp(`/applications/${UUID}$`), { timeout: 120_000 });
  entry.application_id = page.url().match(new RegExp(UUID))[0];

  const zone = page.locator('[aria-label="Subir documentos"]').first();
  await zone.waitFor();
  await zone.locator('input[type="file"]').setInputFiles(path.join(runDir, "files", persona.files[0].file));
  entry.attached.push({ row: "intake (auto)", files: [path.basename(persona.files[0].file)] });

  // Wait until the batch is sorted and every resulting document is read.
  const deadline = Date.now() + 6 * 60_000;
  let docs = "";
  while (Date.now() < deadline) {
    await page.waitForTimeout(5000);
    docs = psql(`select coalesce(string_agg(doc_type || ':' || status, ',' order by doc_type), '') from documents where application_id = '${entry.application_id}'`);
    if (docs && !/classifying|uploaded|extracting|pending/.test(docs)) break;
  }
  entry.classified_as = docs;

  await page.reload({ waitUntil: "domcontentloaded" });
  const send = page.getByRole("button", { name: "Enviar a puntuación" });
  await send.waitFor();
  if (await send.isDisabled()) {
    entry.send_disabled = true;
    entry.saved_as = "draft";
  } else {
    await send.click();
    const confirm = page.getByRole("dialog").getByRole("button", { name: /Enviar/ });
    if (await confirm.count()) await confirm.first().click();
    await page.waitForTimeout(4000);
    entry.saved_as = "sent";
  }
  entry.after_submit_said = await page.locator('[role="alert"], [role="status"], [aria-live]').allInnerTexts().catch(() => []);
} catch (err) {
  entry.error = String(err?.message ?? err).split("\n")[0];
} finally {
  entry.finished_at = new Date().toISOString();
  await context.close();
}
const logFile = path.join(runDir, "ui-log.json");
const log = existsSync(logFile) ? JSON.parse(readFileSync(logFile, "utf8")) : { base_url: BASE, entries: {} };
log.entries.B01 = entry;
writeFileSync(logFile, JSON.stringify(log, null, 2) + "\n");
console.log(`B01: client ${entry.client_id ?? "-"} application ${entry.application_id ?? "-"} ${entry.saved_as ?? ""} classified ${entry.classified_as ?? "-"}${entry.error ? ` ERROR ${entry.error}` : ""}`);
