#!/usr/bin/env node
// Drives the deployed staff workspace with the suite's manifest: registers
// each persona's client, opens the application, fills the product's form,
// attaches the files and sends it to scoring, the way staff would.
//
// It only does what a person does on the screens. What the pipeline then
// concludes is read from the database afterwards and compared with
// MATRIX.md; this script records the ids and whatever the screens said.
//
//   node run_suite.mjs auth seguros --auth DIR          # a window opens: sign in yourself
//   node run_suite.mjs testing-mode seguros on --auth DIR
//   node run_suite.mjs personas --run runs/2026-11-27 --codes L01,L02 --auth DIR
//   node run_suite.mjs file-cases --run runs/2026-11-27 --cases 0-45 --auth DIR
//
// DIR holds one Chromium profile per tenant, with that account's session.
// Keep it outside the repository. A persistent profile refreshes its own
// tokens, and only one process can open it at a time, so runs are serial.
// Playwright comes from ../../web/node_modules.

import { createRequire } from "node:module";
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(HERE, "..", "..", "web", "package.json"));
const { chromium } = require("@playwright/test");

const BASE = (process.env.QA_BASE_URL ?? "https://qualifier-web.onrender.com").replace(/\/$/, "");
const ACCOUNTS = { seguros: "admin-seguros@claude.test", medico: "admin-medico@claude.test" };
const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";

// ---------------------------------------------------------------------------
// Arguments
// ---------------------------------------------------------------------------

const argv = process.argv.slice(2);
const command = argv[0];
const positional = [];
const opts = {};
for (let i = 1; i < argv.length; i++) {
  if (argv[i].startsWith("--")) {
    const key = argv[i].slice(2);
    const next = argv[i + 1];
    if (next === undefined || next.startsWith("--")) opts[key] = true;
    else {
      opts[key] = next;
      i++;
    }
  } else positional.push(argv[i]);
}
if (!opts.auth) fail("--auth DIR is required (a folder outside the repository for the browser profiles)");
const AUTH_DIR = path.resolve(opts.auth);
const RUN_DIR = opts.run ? path.resolve(HERE, opts.run) : null;

function fail(message) {
  console.error(message);
  process.exit(2);
}

// ---------------------------------------------------------------------------
// Browser
// ---------------------------------------------------------------------------

async function openProfile(tenant, { headed = false } = {}) {
  if (!ACCOUNTS[tenant]) fail(`unknown tenant ${tenant}`);
  const dir = path.join(AUTH_DIR, tenant);
  mkdirSync(dir, { recursive: true });
  const settings = {
    headless: !headed,
    viewport: { width: 1360, height: 900 },
    locale: "es-SV",
    timezoneId: "America/El_Salvador",
  };
  // Playwright's own Chromium when it is installed, else the machine's Chrome
  // (QA_BROWSER_CHANNEL picks another, such as msedge).
  let context;
  try {
    if (process.env.QA_BROWSER_CHANNEL) throw new Error("channel requested");
    context = await chromium.launchPersistentContext(dir, settings);
  } catch (err) {
    if (!process.env.QA_BROWSER_CHANNEL && !/Executable doesn't exist/.test(String(err?.message))) throw err;
    context = await chromium.launchPersistentContext(dir, { ...settings, channel: process.env.QA_BROWSER_CHANNEL ?? "chrome" });
  }
  context.setDefaultTimeout(30_000);
  const page = context.pages()[0] ?? (await context.newPage());
  return { context, page };
}

async function signedIn(context) {
  const cookies = await context.cookies(BASE);
  return cookies.some((c) => /^sb-.*-auth-token/.test(c.name));
}

/** Everything the screen is saying right now: toasts, alerts, live regions. */
async function screenMessages(page) {
  const texts = await page
    .locator('[role="alert"], [role="status"], [aria-live] , div.fixed ol > li')
    .allInnerTexts()
    .catch(() => []);
  return [...new Set(texts.map((t) => t.replace(/\s+/g, " ").trim()).filter(Boolean))];
}

async function shot(page, name) {
  if (!RUN_DIR) return null;
  const dir = path.join(RUN_DIR, "files", "shots");
  mkdirSync(dir, { recursive: true });
  const file = path.join(dir, `${name}.png`);
  await page.screenshot({ path: file, fullPage: true }).catch(() => {});
  return path.relative(RUN_DIR, file).replaceAll("\\", "/");
}

// ---------------------------------------------------------------------------
// Run log: runs/DAY/ui-log.json, one entry per persona or file case
// ---------------------------------------------------------------------------

function logPath() {
  if (!RUN_DIR) fail("--run DIR is required");
  return path.join(RUN_DIR, "ui-log.json");
}

function readLog() {
  const file = logPath();
  return existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : { base_url: BASE, entries: {} };
}

function writeEntry(key, entry) {
  const log = readLog();
  log.entries[key] = entry;
  writeFileSync(logPath(), JSON.stringify(log, null, 2) + "\n");
}

function manifest() {
  if (!RUN_DIR) fail("--run DIR is required");
  return JSON.parse(readFileSync(path.join(RUN_DIR, "files", "manifest.json"), "utf8"));
}

// ---------------------------------------------------------------------------
// Steps a person takes
// ---------------------------------------------------------------------------

async function registerClient(page, record, entry, label) {
  await page.goto(`${BASE}/clients/new`, { waitUntil: "domcontentloaded" });
  await page.locator("#full_name").fill(record.full_name);
  if (record.national_id) await page.locator("#national_id").fill(record.national_id);
  if (record.date_of_birth) await page.locator("#date_of_birth").fill(record.date_of_birth);
  if (record.email) await page.locator("#email").fill(record.email);
  if (record.phone) await page.locator("#phone").fill(record.phone);
  if (record.address) await page.locator("#address_line1").fill(record.address);
  // The duplicate-DUI notice looks the number up after 300 ms.
  await page.waitForTimeout(1500);
  entry.client_form_said = await screenMessages(page);
  entry.client_form_invalid = await page
    .locator('[aria-invalid="true"]')
    .evaluateAll((els) => els.map((e) => e.id || e.getAttribute("name") || e.tagName));
  await page.getByRole("button", { name: "Registrar cliente" }).click();
  try {
    await page.waitForURL(new RegExp(`/clients/${UUID}$`), { timeout: 45_000 });
  } catch {
    entry.client_refused = await screenMessages(page);
    entry.shots.push(await shot(page, `${label}-client-refused`));
    return null;
  }
  return page.url().match(new RegExp(UUID))[0];
}

async function fillField(page, key, value, entry) {
  const el = page.locator(`#field-${key}`);
  if ((await el.count()) === 0) {
    entry.notes.push(`form has no field ${key}`);
    return;
  }
  const tag = await el.evaluate((e) => e.tagName.toLowerCase());
  if (tag === "select") {
    const options = await el.locator("option").evaluateAll((os) => os.map((o) => ({ v: o.value, t: o.textContent.trim() })));
    const wanted =
      typeof value === "boolean"
        ? options.find((o) => o.v === String(value)) ?? options.find((o) => o.t === (value ? "Sí" : "No"))
        : options.find((o) => o.t === String(value) || o.v === String(value));
    if (!wanted) {
      entry.notes.push(`field ${key}: no option ${JSON.stringify(value)}`);
      return;
    }
    await el.selectOption(wanted.v);
  } else if (tag === "div") {
    const list = Array.isArray(value) ? value : [value];
    if (list.length === 0) await el.getByRole("checkbox", { name: "Ninguno", exact: true }).check();
    else for (const option of list) await el.getByRole("checkbox", { name: option, exact: true }).check();
  } else {
    await el.fill(typeof value === "boolean" ? (value ? "Sí" : "No") : String(value));
  }
}

/** The files a persona hands in, grouped by the row they go into, in order. */
function fileGroups(files, root) {
  const groups = new Map();
  for (const f of files) {
    if (f.alternative) continue;
    const type = f.upload_as ?? "other";
    if (!groups.has(type)) groups.set(type, []);
    groups.get(type).push(path.join(root, f.file));
  }
  return groups;
}

async function attach(page, type, files, entry) {
  let input = page.locator(`input[type="file"][data-doc-type="${type}"]`);
  let row = type;
  if ((await input.count()) === 0) {
    input = page.locator('input[type="file"][data-doc-type="other"]');
    row = "other";
    entry.notes.push(`${type}: the product names no such document, filed under «Otro documento»`);
  }
  await input.setInputFiles(files);
  // Two DUI sides are joined in the browser first.
  await page.waitForTimeout(files.length > 1 ? 5000 : 2000);
  const item = page.locator("li", { has: page.locator(`input[data-doc-type="${row}"]`) });
  const listed = await item.locator("ul li").allInnerTexts().catch(() => []);
  entry.attached.push({
    row,
    files: files.map((f) => path.basename(f)),
    listed: listed.map((t) => t.replace(/\s+/g, " ").trim()),
    said: await screenMessages(page),
  });
}

async function openApplication(page, product, clientId) {
  await page.goto(`${BASE}/applications/new${clientId ? `?client=${clientId}` : ""}`, { waitUntil: "domcontentloaded" });
  await page.locator("#productId").selectOption({ label: product });
  // The rows appear once the product's playbook is loaded.
  await page.locator('input[type="file"][data-doc-type="other"]').waitFor({ state: "attached", timeout: 45_000 });
}

async function submit(page, entry, label) {
  const send = page.getByRole("button", { name: "Enviar a puntuación" });
  entry.shots.push(await shot(page, `${label}-form`));
  if (await send.isDisabled()) {
    entry.send_disabled = (await page.getByText(/Para enviarla falta|no tiene un playbook/).allInnerTexts().catch(() => [])).join(" ");
    await page.getByRole("button", { name: "Guardar borrador" }).click();
    entry.saved_as = "draft";
  } else {
    await send.click();
    entry.saved_as = "sent";
  }
  try {
    await page.waitForURL(new RegExp(`/applications/${UUID}$`), { timeout: 240_000 });
  } catch {
    entry.submit_failed = await screenMessages(page);
    entry.shots.push(await shot(page, `${label}-submit-failed`));
    return null;
  }
  const id = page.url().match(new RegExp(UUID))[0];
  await page.waitForTimeout(2500);
  entry.after_submit_said = await screenMessages(page);
  return id;
}

// ---------------------------------------------------------------------------
// One persona
// ---------------------------------------------------------------------------

async function runPersona(page, persona, root) {
  const entry = {
    kind: "persona",
    code: persona.code,
    tenant: persona.tenant,
    product: persona.product,
    started_at: new Date().toISOString(),
    client_id: null,
    application_id: null,
    attached: [],
    notes: [],
    shots: [],
  };
  try {
    if (persona.plan5_only && persona.files.every((f) => f.upload_as == null)) {
      entry.skipped = "Plan 5 only: production has no intake area that sorts one file into documents";
      return entry;
    }
    if (persona.code === "F03") return await runF03(page, persona, root, entry);

    entry.client_id = await registerClient(page, persona.client_record, entry, persona.code);
    if (!entry.client_id) return entry;

    await openApplication(page, persona.product_name, entry.client_id);
    for (const [key, value] of Object.entries(persona.form)) await fillField(page, key, value, entry);
    for (const [type, files] of fileGroups(persona.files, root)) await attach(page, type, files, entry);
    entry.application_id = await submit(page, entry, persona.code);
  } catch (err) {
    entry.error = String(err?.message ?? err).split("\n")[0];
    entry.shots.push(await shot(page, `${persona.code}-error`));
  } finally {
    entry.finished_at = new Date().toISOString();
  }
  return entry;
}

// F03: a DUI whose check digit fails. Typed, it should be refused; read from
// the card, the number should come back empty, with the rest of the card.
async function runF03(page, persona, root, entry) {
  const typed = { ...entry, notes: [], shots: [], attached: [] };
  typed.client_id = await registerClient(page, persona.client_record, typed, "F03-typed");
  entry.typed_attempt = {
    created_client: typed.client_id,
    said: typed.client_form_said,
    invalid: typed.client_form_invalid,
    refused: typed.client_refused ?? null,
  };
  entry.shots.push(...typed.shots);
  if (typed.client_id) {
    entry.notes.push("the typed DUI with a failing check digit was accepted; the application continues under that client");
    entry.client_id = typed.client_id;
    await openApplication(page, persona.product_name, entry.client_id);
  } else {
    await openApplication(page, persona.product_name, null);
    const sides = fileGroups(persona.files, root).get("national_id");
    await page.locator('input[type="file"][data-role="dui-reader"]').setInputFiles(sides);
    // Reading calls the orchestrator, which may be waking up.
    await page.waitForFunction(() => !document.body.innerText.includes("Leyendo"), null, { timeout: 120_000 }).catch(() => {});
    await page.waitForTimeout(3000);
    entry.dui_read = {
      said: await screenMessages(page),
      fields: await page
        .locator('input[id^="new-"], textarea[id^="new-"]')
        .evaluateAll((els) => Object.fromEntries(els.map((e) => [e.id, e.value]))),
    };
    entry.shots.push(await shot(page, "F03-dui-read"));
    const record = persona.client_record;
    for (const [id, value] of [
      ["#new-phone", record.phone],
      ["#new-email", record.email],
    ]) {
      const el = page.locator(id);
      if ((await el.count()) && !(await el.inputValue())) await el.fill(value);
    }
  }
  for (const [key, value] of Object.entries(persona.form)) await fillField(page, key, value, entry);
  // The card read for the client is already the application's DUI; attach it
  // again only when the client was typed.
  if (entry.client_id) await attach(page, "national_id", fileGroups(persona.files, root).get("national_id"), entry);
  entry.application_id = await submit(page, entry, "F03");
  if (!entry.client_id && entry.application_id) entry.notes.push("client registered by the application form from the card read");
  entry.finished_at = new Date().toISOString();
  return entry;
}

// ---------------------------------------------------------------------------
// One file case: a spare L01-like application in VIDA-STD with the file in
// the row the case names. The application is saved as a draft unless every
// required document is there, so a rejected file costs no model call.
// ---------------------------------------------------------------------------

async function runFileCase(page, fileCase, index, root, spare) {
  const label = `file-${String(index).padStart(2, "0")}`;
  const entry = {
    kind: "file_case",
    index,
    file: fileCase.file,
    upload_as: fileCase.upload_as,
    started_at: new Date().toISOString(),
    application_id: null,
    attached: [],
    notes: [],
    shots: [],
  };
  try {
    await openApplication(page, spare.product_name, spare.client_id);
    for (const [key, value] of Object.entries(spare.form)) await fillField(page, key, value, entry);
    // A folder is one drop of every file in it (the 21-photo batch).
    const target = path.join(root, fileCase.file);
    const files = fileCase.file.endsWith("/")
      ? (existsSync(target) ? readdirSync(target).sort().map((f) => path.join(target, f)) : [target])
      : [target];
    const missing = files.filter((f) => !existsSync(f));
    if (missing.length) {
      entry.skipped = `not generated: ${missing.map((f) => path.basename(f)).join(", ")}`;
      return entry;
    }
    await attach(page, fileCase.upload_as ?? "other", files, entry);
    // The other required document, so a file the form accepts is also read.
    for (const [type, filesOf] of spare.fill_in) {
      if (type !== (fileCase.upload_as ?? "other")) await attach(page, type, filesOf, entry);
    }
    entry.application_id = await submit(page, entry, label);
  } catch (err) {
    entry.error = String(err?.message ?? err).split("\n")[0];
    entry.shots.push(await shot(page, `${label}-error`));
  } finally {
    entry.finished_at = new Date().toISOString();
  }
  return entry;
}

// ---------------------------------------------------------------------------
// Commands
// ---------------------------------------------------------------------------

async function cmdAuth(tenant) {
  // A terminal that starts slowly can be sent a Ctrl-C just as the browser
  // opens, which closes it: wait that out, and open it again if it went.
  await new Promise((resolve) => setTimeout(resolve, 3000));
  let context;
  let page;
  for (let attempt = 1; ; attempt++) {
    try {
      ({ context, page } = await openProfile(tenant, { headed: true }));
      await page.goto(`${BASE}/`, { waitUntil: "domcontentloaded", timeout: 120_000 });
      break;
    } catch (err) {
      await context?.close().catch(() => {});
      if (attempt >= 3) throw err;
      console.log(`The window closed while opening (${String(err?.message ?? err).split("\n")[0]}); opening it again…`);
    }
  }
  console.log(`Sign in as ${ACCOUNTS[tenant]} in the window that opened. Waiting up to 15 minutes…`);
  const deadline = Date.now() + 15 * 60_000;
  while (!(await signedIn(context))) {
    if (Date.now() > deadline) fail("no session after 15 minutes");
    await page.waitForTimeout(2000);
  }
  await page.waitForTimeout(4000);
  console.log(`Signed in (${tenant}). The session is kept in ${path.join(AUTH_DIR, tenant)}.`);
  await context.close();
}

async function cmdTestingMode(tenant, want) {
  const on = want === "on";
  const { context, page } = await openProfile(tenant, { headed: !!opts.headed });
  if (!(await signedIn(context))) fail(`not signed in for ${tenant}: run auth first`);
  await page.goto(`${BASE}/privacy`, { waitUntil: "domcontentloaded" });
  const heading = page.locator("#testing-mode-h");
  await heading.waitFor({ timeout: 60_000 });
  const isOn = (await heading.innerText()).includes("modo de pruebas)");
  if (isOn !== on) {
    const label = on ? "Desactivar privacidad" : "Reactivar privacidad";
    await page.locator('section[aria-labelledby="testing-mode-h"]').getByRole("button", { name: label }).click();
    await page.getByRole("dialog").getByRole("button", { name: label }).click();
    await page.waitForFunction(
      (expectOn) => document.querySelector("#testing-mode-h")?.textContent?.includes("modo de pruebas)") === expectOn,
      on,
      { timeout: 30_000 }
    );
  }
  const text = (await heading.innerText()).trim();
  console.log(`${tenant}: ${text}`);
  await context.close();
}

async function cmdPersonas() {
  const m = manifest();
  const root = path.join(RUN_DIR, "files");
  const wanted = opts.codes ? String(opts.codes).split(",").map((c) => c.trim()) : m.personas.map((p) => p.code);
  const byTenant = new Map();
  for (const code of wanted) {
    const persona = m.personas.find((p) => p.code === code);
    if (!persona) fail(`no persona ${code}`);
    if (!byTenant.has(persona.tenant)) byTenant.set(persona.tenant, []);
    byTenant.get(persona.tenant).push(persona);
  }
  for (const [tenant, personas] of byTenant) {
    const { context, page } = await openProfile(tenant, { headed: !!opts.headed });
    if (!(await signedIn(context))) fail(`not signed in for ${tenant}: run auth first`);
    for (const persona of personas) {
      const entry = await runPersona(page, persona, root);
      writeEntry(persona.code, entry);
      console.log(
        `${persona.code}: client ${entry.client_id ?? "-"} application ${entry.application_id ?? "-"} ${entry.saved_as ?? ""}` +
          `${entry.skipped ? ` skipped (${entry.skipped})` : ""}${entry.error ? ` ERROR ${entry.error}` : ""}` +
          `${entry.client_refused ? ` client refused: ${entry.client_refused.join(" | ")}` : ""}`
      );
    }
    await context.close();
  }
}

function parseRange(spec, max) {
  const out = new Set();
  for (const part of String(spec).split(",")) {
    const [a, b] = part.split("-").map(Number);
    for (let i = a; i <= (Number.isFinite(b) ? b : a); i++) if (i >= 0 && i < max) out.add(i);
  }
  return [...out].sort((x, y) => x - y);
}

async function cmdFileCases() {
  const m = manifest();
  const root = path.join(RUN_DIR, "files");
  const log = readLog();
  const owner = log.entries[opts.spare ?? "L01"];
  if (!owner?.client_id) fail("the spare client (L01 by default) must have been run first");
  const l01 = m.personas.find((p) => p.code === (opts.spare ?? "L01"));
  const spare = {
    client_id: owner.client_id,
    product_name: l01.product_name,
    form: l01.form,
    fill_in: [...fileGroups(l01.files, root)].filter(([type]) => type === "national_id" || type === "proof_of_income"),
  };
  const indexes = opts.cases ? parseRange(opts.cases, m.file_cases.length) : m.file_cases.map((_, i) => i);
  const { context, page } = await openProfile("seguros", { headed: !!opts.headed });
  if (!(await signedIn(context))) fail("not signed in for seguros: run auth first");
  for (const i of indexes) {
    const entry = await runFileCase(page, m.file_cases[i], i, root, spare);
    writeEntry(`file-${String(i).padStart(2, "0")}`, entry);
    console.log(
      `file ${i} ${m.file_cases[i].file}: ${entry.saved_as ?? "-"} ${entry.application_id ?? ""}` +
        `${entry.skipped ? ` skipped (${entry.skipped})` : ""}${entry.error ? ` ERROR ${entry.error}` : ""}`
    );
  }
  await context.close();
}

const commands = {
  auth: () => cmdAuth(positional[0]),
  "testing-mode": () => cmdTestingMode(positional[0], positional[1]),
  personas: cmdPersonas,
  "file-cases": cmdFileCases,
};
if (!commands[command]) fail(`usage: node run_suite.mjs ${Object.keys(commands).join("|")} … --auth DIR`);
await commands[command]();
