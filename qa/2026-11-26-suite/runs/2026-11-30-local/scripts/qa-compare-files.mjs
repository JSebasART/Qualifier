// File cases of a QA suite run against the LOCAL database: what the screen
// said, what the file became, and whether it was read, next to MATRIX's
// Plan 5 expectation.   node qa-compare-files.mjs <run dir> <out.md>
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

const [runDir, outMd] = process.argv.slice(2);
const manifest = JSON.parse(readFileSync(path.join(runDir, "files", "manifest.json"), "utf8"));
const log = JSON.parse(readFileSync(path.join(runDir, "ui-log.json"), "utf8"));
const entries = Object.entries(log.entries).filter(([k]) => k.startsWith("file-"));
const ids = entries.map(([, e]) => e.application_id).filter(Boolean);
const sql = `
select coalesce(json_agg(x), '[]') from (
  select a.id, a.status,
    (select json_agg(json_build_object(
        'type', d.doc_type, 'status', d.status, 'outcome', d.acceptance ->> 'outcome',
        'failed', (select json_agg(r ->> 'rule_id') from jsonb_array_elements(coalesce(d.acceptance -> 'results', '[]')) r where (r ->> 'passed')::boolean is false),
        'ext', regexp_replace(d.storage_path, '^.*\\.', ''),
        'pages', d.validation -> 'page_count',
        'origin', (select json_agg(o ->> 'mime' || coalesce('>' || (o ->> 'converted_to'), '') || coalesce(' p' || (o ->> 'page'), '')) from jsonb_array_elements(coalesce(d.origin, '[]')) o),
        'name', d.extracted_data #>> '{fields,full_name,value}',
        'dui', d.extracted_data #>> '{fields,national_id,value}',
        'income', d.extracted_data #>> '{fields,monthly_income,value}',
        'tamper', d.extracted_data -> 'tamper_flags'
      ) order by d.uploaded_at) from documents d where d.application_id = a.id) as docs
  from applications a where a.id = any(array[${ids.map((i) => `'${i}'::uuid`).join(",") || "null::uuid"}])
) x`;
const raw = execFileSync("docker", ["exec", "-i", "supabase_db_qualifier", "psql", "-U", "postgres", "-tA"], { input: sql, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
const byId = new Map(JSON.parse(raw.trim()).map((r) => [r.id, r]));
const clip = (s, n) => String(s ?? "").replace(/\s+/g, " ").replace(/\|/g, "/").slice(0, n);

const rows = [];
const details = [];
for (const [key, e] of entries.sort()) {
  const fc = manifest.file_cases[e.index];
  const got = e.application_id ? byId.get(e.application_id) : null;
  const row = e.attached?.[0];
  const tested = (got?.docs ?? []).filter((d) => d.type === (row?.row ?? fc.upload_as ?? "other"));
  const said = [...new Set([...(row?.said ?? []), ...(e.after_submit_said ?? [])])].join(" / ");
  const docs = tested
    .map((d) => `${d.type}:${d.outcome ?? d.status} ${d.ext}${d.pages ? ` ${d.pages}p` : ""} [${(d.origin ?? []).join(",")}]${d.failed?.length ? ` failed=${d.failed.join(",")}` : ""}${d.dui ? ` dui=${d.dui}` : ""}${d.income ? ` income=${d.income}` : ""}`)
    .join("; ");
  const listed = (row?.listed ?? []).join(" / ");
  rows.push(`| ${e.index} | ${fc.file} | ${clip(fc.expect_plan5, 90)} | ${e.saved_as ?? e.skipped ?? e.error ?? "–"} | ${clip(listed, 60) || "–"} | ${clip(said, 140) || "–"} | ${clip(docs, 200) || "–"} |`);
  details.push({ index: e.index, file: fc.file, what: fc.what, expect_plan5: fc.expect_plan5, check: fc.check, ui: { saved_as: e.saved_as, skipped: e.skipped, error: e.error, listed: row?.listed, said, send_disabled: e.send_disabled }, application: got ? { id: got.id, status: got.status } : null, tested_docs: tested });
}
writeFileSync(
  outMd,
  `# QA file cases against the local stack\n\n| # | File | Plan 5 expects | UI | Listed | Screen said | Stored document |\n| --- | --- | --- | --- | --- | --- | --- |\n${rows.join("\n")}\n`
);
writeFileSync(outMd.replace(/\.md$/, ".json"), JSON.stringify(details, null, 2));
console.log(`${rows.length} file cases`);
