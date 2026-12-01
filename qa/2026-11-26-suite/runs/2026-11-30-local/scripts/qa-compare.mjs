// Compares a QA suite run against the LOCAL database: for each persona in
// ui-log.json, what the pipeline concluded (score, decision, rule trace,
// documents, signals) next to what manifest.json expects.
//   node qa-compare.mjs <run dir> <out.md>
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

const [runDir, outMd] = process.argv.slice(2);
const manifest = JSON.parse(readFileSync(path.join(runDir, "files", "manifest.json"), "utf8"));
const log = JSON.parse(readFileSync(path.join(runDir, "ui-log.json"), "utf8"));

const ids = Object.values(log.entries).map((e) => e.application_id).filter(Boolean);
const sql = `
select coalesce(json_agg(x), '[]') from (
  select a.id, a.status, a.consent_enforced,
    (select to_jsonb(s) - 'inputs' - 'engine' - 'ai_summary' from scores s where s.application_id = a.id order by s.created_at desc limit 1) as score,
    (select json_agg(json_build_object(
        'type', d.doc_type, 'status', d.status,
        'outcome', d.acceptance ->> 'outcome',
        'failed', (select json_agg(r ->> 'rule_id') from jsonb_array_elements(coalesce(d.acceptance -> 'results', '[]')) r where (r ->> 'passed')::boolean is false),
        'extraction_flags', d.extracted_data -> 'flags',
        'tamper', d.extracted_data -> 'tamper'
      ) order by d.uploaded_at) from documents d where d.application_id = a.id) as docs,
    (select c.status from cases c where c.application_id = a.id) as case_status
  from applications a where a.id = any(array[${ids.map((i) => `'${i}'::uuid`).join(",") || "null::uuid"}])
) x`;
const raw = execFileSync("docker", ["exec", "-i", "supabase_db_qualifier", "psql", "-U", "postgres", "-tA"], {
  input: sql,
  encoding: "utf8",
  maxBuffer: 64 * 1024 * 1024,
});
const byId = new Map(JSON.parse(raw.trim()).map((r) => [r.id, r]));

const word = (s) => String(s ?? "").split(/[ (]/)[0];
const num = (v) => (v === null || v === undefined || v === "" ? null : Number(v));
const fmt = (v) => (v === null || v === undefined ? "–" : typeof v === "number" ? (Math.round(v * 10) / 10).toString() : String(v));

function traceOf(score) {
  const out = {};
  const trace = Array.isArray(score?.rule_trace) ? score.rule_trace : [];
  for (const r of trace) out[r.rule_id ?? r.id] = r;
  return out;
}

const rows = [];
const details = [];
for (const persona of manifest.personas) {
  const entry = log.entries[persona.code];
  if (!entry) continue;
  const exp = persona.expected ?? {};
  const got = entry.application_id ? byId.get(entry.application_id) : null;
  const score = got?.score ?? null;
  const r = score?.rationale ?? {};

  // Rule trace: the deterministic part. Compare evaluated/passed per rule.
  const gotTrace = traceOf(score);
  const traceDiffs = [];
  const blocked = r.blocked === true;
  for (const e of blocked ? [] : exp.rule_trace ?? []) {
    const g = gotTrace[e.rule_id];
    if (!g) { traceDiffs.push(`${e.rule_id}: missing`); continue; }
    const gEval = g.evaluated ?? !(g.indeterminate || g.status === "indeterminate");
    if (e.evaluated === false && gEval !== false) traceDiffs.push(`${e.rule_id}: evaluated (expected not)`);
    if (e.evaluated !== false && gEval === false) traceDiffs.push(`${e.rule_id}: not evaluated`);
    if (e.passed !== undefined && g.passed !== undefined && e.passed !== g.passed) traceDiffs.push(`${e.rule_id}: passed=${g.passed}`);
  }

  const expDecision = word(exp.expected_decision ?? exp.decision);
  const gotDecision = score?.decision ?? null;
  const ruleScoreOk = score ? Math.abs(num(score.rule_score) - num(exp.rule_score)) <= 0.6 : false;
  const decisionOk = gotDecision === expDecision;
  const tierOk = score ? String(score.tier) === String(exp.tier_label) : false;

  const signals = [
    ...(r.fraud_signals ?? []).map((s) => `signal:${s.type ?? s.kind ?? s.code ?? JSON.stringify(s).slice(0, 40)}${s.severity ? `(${s.severity})` : ""}`),
    ...(r.mismatches ?? []).map((m) => `mismatch:${m.field ?? m.key ?? "?"}${m.severity ? `(${m.severity})` : ""}`),
    ...(r.flags ?? []).map((f) => `flag:${typeof f === "string" ? f : f.rule_id ?? f.id ?? JSON.stringify(f).slice(0, 40)}`),
    ...(r.fraud_links ?? []).map((l) => `link:${l.kind ?? l.type ?? JSON.stringify(l).slice(0, 40)}`),
  ];
  if (r.identity_check?.status && r.identity_check.status !== "match") signals.push(`identity:${r.identity_check.status}`);
  if (blocked) signals.unshift(`BLOCKED:${r.blocked_reason}[${[...(r.missing_required_documents ?? []), ...(r.pending_required_documents ?? []), ...(r.stale_required_documents ?? [])].join(",")}]`);
  const docs = (got?.docs ?? []).map((d) => `${d.type}:${d.outcome ?? d.status}${d.failed?.length ? `[${d.failed.join(",")}]` : ""}`);

  let verdict;
  if (entry.skipped) verdict = "skipped";
  else if (entry.error || !entry.application_id) verdict = "UI-FAIL";
  else if (!score) verdict = got?.status === "draft" ? "draft" : "NO-SCORE";
  else if (blocked) verdict = decisionOk ? "ok-blocked" : "DIFF-blocked";
  else verdict = decisionOk && traceDiffs.length === 0 && ruleScoreOk ? "ok" : "DIFF";

  rows.push(
    `| ${persona.code} | ${persona.product} | ${fmt(exp.rule_score)} / ${fmt(exp.final_score)} ${exp.tier_label ?? ""} ${expDecision} | ` +
      `${score ? `${fmt(num(score.rule_score))} / ${fmt(num(score.final_score))} ${score.tier} ${gotDecision}` : got?.status ?? entry.saved_as ?? "–"} | ` +
      `${fmt(exp.ai_assumed)} / ${fmt(num(score?.ai_score))} | ${traceDiffs.join("; ") || "="} | ${signals.join(", ") || "–"} | ${docs.join(", ") || "–"} | ${verdict} |`
  );
  details.push({
    code: persona.code,
    verdict,
    application_id: entry.application_id ?? null,
    ui: { saved_as: entry.saved_as, error: entry.error, send_disabled: entry.send_disabled, notes: entry.notes, client_refused: entry.client_refused },
    expected: exp,
    must_detect: persona.must_detect,
    must_not: persona.must_not,
    got: got ? { status: got.status, case: got.case_status, consent_enforced: got.consent_enforced, score, docs: got.docs } : null,
  });
}

const header =
  "| Persona | Product | Expected rule / final / tier / decision | Got | AI assumed / got | Rule trace | Signals | Documents | Verdict |\n" +
  "| --- | --- | --- | --- | --- | --- | --- | --- | --- |";
const counts = details.reduce((acc, d) => ((acc[d.verdict] = (acc[d.verdict] ?? 0) + 1), acc), {});
writeFileSync(
  outMd,
  `# QA suite 2026-11-26 against the local stack\n\nRun dir: ${runDir}\n\nVerdicts: ${JSON.stringify(counts)}\n\n${header}\n${rows.join("\n")}\n`
);
writeFileSync(outMd.replace(/\.md$/, ".json"), JSON.stringify(details, null, 2));
console.log(JSON.stringify(counts));
