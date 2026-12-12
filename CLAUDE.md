# Qualifier — workspace guide

Orientation for anyone (human or agent) picking this project up cold. This file
covers *how the workspace works*. For what is true right now, read
[`STATUS.md`](STATUS.md) first — it is dated and evidence-backed, and it is the
one file most likely to be stale in a way that matters.

## The one-paragraph version

AI-assisted insurance underwriting. A staff member registers a client and an
application, uploads documents, and a background pipeline extracts the fields,
cross-checks them against the form answers, writes a risk narrative, and scores
the application against a per-tenant **playbook** — a JSON rules document, not
code. An underwriter gets an explainable case (rule trace + AI narrative +
flags), not a black-box number. Multi-tenant, isolated by Postgres RLS.

## Repo layout — this is a multi-repo project

This repo holds **no application code**. Each directory is an independent git
repository tracked as a submodule.

| Path | Repo | Owns |
| --- | --- | --- |
| `docs/` | `qualifier-docs` | Architecture, schemas, roadmap, product analysis |
| `web/` | `qualifier-web` | Next.js staff workspace (the only UI) |
| `grading-engine/` | `qualifier-grading-engine` | Fastify service — playbook evaluation + scoring |
| `ai-orchestrator/` | `qualifier-ai-orchestrator` | Fastify service — the three Claude agents + pg-boss queue |
| `db/` | `qualifier-db` | Supabase Postgres schema, RLS, migrations, seed, pgTAP tests |

### Branches — `develop` is where the work is

Work lands on each repo's `develop`. Render builds `main`, and this repo pins
`main`. So "every pin matches `origin/main`" says nothing about undeployed
work. From 2026-08-16 to 2026-09-10, `develop` sat 27 commits ahead with the
whole presentable-MVP feature set while production ran the older code. It was
promoted on 2026-09-10. Compare with `origin/develop` before describing the
state of anything — the command is in [`RUNBOOK.md`](RUNBOOK.md) § "Branches".

Promoting is a fast-forward per repo, and it deploys — see RUNBOOK.md §
"Promote develop to main".

### Committing across submodules — get this right

Application code is committed **in the submodule**, never here. This repo only
records *which commit* of each repo the workspace is pinned to.

```bash
# 1. work and commit inside the submodule, on develop
cd web && git add -A && git commit -m "web: ..." && git push && cd ..
# 2. once it reaches main, record the new pin here
git add web && git commit -m "Bump pins: ..."
```

Pulling a fresh clone: `git submodule update --init --recursive`.
Moving every pin to upstream `main`: `git submodule update --remote`, then
commit the pointer changes here.

A submodule left at a detached HEAD is normal — that is what a pin *is*. Before
starting work in one: `git -C <path> checkout develop && git -C <path> pull`.

## Read-first order

1. [`STATUS.md`](STATUS.md) — verified current state, and what is broken.
2. [`plans/README.md`](plans/README.md) — the design records of Plans 1–4b,
   cited by code comments for the reasoning behind each piece.
3. `docs/architecture.md` — module map and how the pieces talk.
4. `docs/roadmap.md` — the phased build history, with what each phase actually
   shipped. Dense but authoritative; the checkbox annotations carry real detail.
5. `docs/playbook-schema.md` and `docs/supabase-schema.md` — read before
   touching the rules engine or the database.
6. `docs/product-gap-analysis.md` — what is missing before this can be sold,
   with stable identifiers (`BLK-1`, `FUN-3`, `SEC-2`…) used across all planning
   docs. `docs/mvp-execution-plan.md` sequences them, and its "Estado
   verificado" section is the fullest status record from 2026-08-18.
7. [`RUNBOOK.md`](RUNBOOK.md) — deploy, recover, verify, demo.

## Language convention

- `docs/` and code comments: **English**.
- `docs/product-gap-analysis.md` and `docs/mvp-execution-plan.md`: **Spanish** —
  deliberately, they are business documents with a different audience.
- **The product speaks Spanish** (`FUN-7`, live since 2026-09-10), including the
  three agents' output. The target market is Salvadoran; the domain speaks of
  DUI and the SSF.

## Invariants worth not breaking

These are load-bearing decisions, each one already paid for once.

- **Rules are data, not code.** A playbook is JSON in the `playbooks` table,
  evaluated by GoRules zen-engine. Never encode a tenant's business rule in a
  TypeScript branch. This is the product thesis, not an implementation detail.
- **Scoring fails closed.** A rule that cannot be evaluated is reported as
  `indeterminate` and forces manual review. It must never silently vanish from
  the trace and let an application pass.
- **Published playbook versions are immutable**, enforced by a database trigger,
  not just by the UI. Publication goes through the `publish_playbook()` RPC so
  archive-old + publish-new is one transaction.
- **The database is the security boundary, and it takes three mechanisms.**
  Route protection in `web` is client-side only. RLS decides which *rows* a
  caller may touch — `rls_isolation_test.sql` (31 assertions) proves that read
  isolation holds. It cannot decide *columns*, which is why `role`,
  `tenant_id` and `applications.form_data` are closed with column privileges
  instead. `form_data` was open until 2026-12-12 (`SEC-2`), and an agent read
  the answers a product marks sensitive straight from the table. A screen
  reads them only through `application_form_for_viewer()`. RLS also cannot express a
  *transition*, which is why deciding a case goes through `decide_case()` and
  its siblings rather than an UPDATE. `write_authorization_test.sql` (38
  assertions) covers that side, and both run in CI only since `db` `3c96a75`
  (2026-09-11) — before that the step could not pass at all. Do not add a table
  without an RLS policy and a test, and write the test from the attacker's side:
  an assertion that a role *cannot* do something.
- **A client never holds a database credential.** The two pages a client may
  open, the consent link (`/consentimiento/<token>`) and the rights portal
  (`/privacidad/<slug>`), run on hashed tokens and `consent_link_*` /
  `privacy_*` functions executable by `service_role` only, called from web's
  `app/api/public/**` routes after the captcha and rate limits in
  `web/src/lib/public/`. Self-service intake (`FUN-11`), which set this
  pattern, was removed from the code on 2026-11-11; its `intake_*` objects
  stay in the database, dormant and service-only. Granting any of these to
  `anon`, or reviving anonymous sign-ins, reopens what the 2026-09 security
  work closed; `intake_test.sql` and the `privacy_*_test.sql` suites assert it.
- **The service-role key bypasses RLS and must never reach a browser.** In `web`
  it is reachable only through `src/lib/service-client.ts`, marked `server-only`
  so a client-side import is a build error.
- **`SERVICE_AUTH_TOKEN` must be byte-identical across all three services.** A
  mismatch fails closed and misreads badly: every `/score` returns 401, every
  application lands in manual review, and it looks like a scoring bug.
- **Every decision records the exact playbook version that produced it.** That
  link is what makes the audit trail worth anything.
- **Schema keys stay English, everywhere.** The UI and the agents speak Spanish,
  but `fields[].key` and the other schema keys are never translated — not in the
  playbook editor, not in the agent prompts. Telling an agent to answer
  everything in Spanish resolved `fields[].key` to null and still scored the
  application (from the `FUN-7` commit notes).
- **No table holding personal data without its row in `personal_data_stores`**
  (Plan 2, `LPD-1`). A pgTAP test fails when a `public` table has a
  `client_id`, `email`, `phone`, `national_id`, `full_name`, `form_data` or
  `extracted_data` column and no registry row; the row says how access reports
  and erasure treat the table.
- **No `ai_processing` consent, no model call** (Plan 2, `LPD-3`). In a tenant
  that enforces consent (`privacy_settings.consent_enforced_since`), an
  application stamped `consent_enforced` at creation is processed by a model
  only once its client consented to `ai_processing` and
  `international_processing`. `processing_gate()` decides; the orchestrator
  asks before every model call and treats any error as a refusal, so the
  application lands in manual review.
- **A subject who is not `active` is not processed, searched or exported**
  (Plan 2, `LPD-4`). `clients.processing_state` is written only by functions;
  limited, opposed, blocked and erased clients are refused by the gate, and
  blocked and erased ones are hidden from the lists. Plans 3 and 4 must keep
  this: Plan 3 also keeps them out of new facts, transcription, segments,
  exports and the analytics replica.
- **Facts are the source of truth for client data; the profile and the
  mapped `clients` columns are derived** (Plan 3, `DAT-1`/`DAT-2`). Every
  value enters `client_facts` through a `record_*` function or a trigger,
  with its source, evidence date and confidence. Only
  `refresh_client_profile()` writes a mapped column, and it never writes an
  older value over a newer source or nulls one. Staff edits and
  rectifications become facts too, so the client data tab and the column
  never disagree.
- **Sensitive client data never reaches an agent, a commercial segment or
  the analytics replica** (Plan 3). RLS on `client_facts`, the masking in
  `client_profile_get()`, segment validation and `analytics_refresh()` each
  enforce it. The profile is not selectable directly, because RLS cannot
  mask a key inside a JSONB column.
- **A new external processor fails closed until it is a registered, active
  subprocessor** (Plan 3, `DAT-8`). Semantic search needs the `vector`
  extension, `VOYAGE_API_KEY` *and* the active `Voyage AI` row in
  `subprocessors`. If any one is missing it is off, with the reason shown,
  and the orchestrator never makes the call.
- **Pseudonymized data is personal data** (LPDP Art. 4 lit. q, Plan 3
  `DAT-9`). `analytics.*` is registered in `personal_data_stores`, rebuilt
  only from `active` clients and erased with the subject. Its key lives in
  `analytics_private`, which no API role can read.
- **Plan 2's report and erasure functions are wrapped, not copied.**
  `data_subject_footprint`, `dsr_access_report`, `dsr_portability_export`,
  `execute_dsr_erasure` and `privacy_anonymize_applications` (and
  `merge_clients`) are wrappers over `*_base`. Later tables join them
  through the `privacy_p3_*` hooks. A migration that `create or replace`s
  one of the original names replaces the wrapper and silently drops Plan 3
  from access reports and erasure. Plan 4 extends one level down:
  `privacy_p3_footprint_c` and `privacy_p3_erase_c` wrap `*_c_base` and add
  integration data.
- **What leaves for a third party is decided by one database function,
  `integration_payload()`** (Plan 4, `CRM-1`). Webhooks, the public API v1
  and the CRM file exports all build their rows through it:
  - **scope and sensitivity:** it applies the destination's scope and a
    sensitivity cap the screen cannot bypass. Sensitive attributes leave only
    with a superadmin approval that names them, and a form answer only when
    its field says `"sensitive": false`.
  - **who:** it sends active subjects only, on a commercial basis that has not
    been refused or revoked, with international-transfer consent for a
    destination outside the country.
  - **what never leaves:** files, signed URLs and extracted data.
  - **records:** each disclosure writes `data_transfers`, and erasures,
    restrictions and revocations reach every destination holding the subject
    within business days.

  The orchestrator only claims, signs and posts. Its webhook sender resolves
  DNS and refuses any non-public address before connecting.
- **Native CRM adapters project; they never enrich** (Plan 4b). HubSpot,
  Dataverse and Odoo receive the canonical payload and a published mapping
  version, and what they send is a renaming and formatting of it. A
  published mapping version is immutable (trigger), and every delivery,
  attempt and link records the version that produced it.
- **A CRM is called only from the orchestrator, through the SSRF-guarded
  transport**, including the wizard's verify, describe and field creation,
  which run as connector ops the database authorizes. web never sees a
  credential: it lives in Vault, one JSON per destination, and is shown as
  a hint of at most 4 characters.
- **A destination writes only to the CRM it was verified against.** A
  changed connection target drops the secret, replaced credentials pause an
  active destination (`reverify_required`), and switching «CRM simulado» on
  or off clears the verification and archives the mapping. The delivery
  claim skips an unverified native destination, except deletions and
  restrictions, which are never held back.
- **An adopted HubSpot contact is never deleted.** One that existed before
  Tramiq (matched by e-mail) is emptied of Tramiq's fields on erasure and
  recorded as «Desvinculado».
- **Plan 4b extended `privacy_p4_erase` by renaming it** to
  `privacy_p4_erase_base`; a later plan does the same to the newest hook.
  Retention anonymization deletes the copy at every CRM holding the
  application.
- **«CRM simulado» opens no socket.** It exists for demonstrations, is
  labelled as simulated, and writes no `data_transfers`.

## Traps that have already cost time

Each of these was learned the expensive way. The reasoning is preserved in the
relevant commit message, in `docs/deployment.md`, or in
[`RUNBOOK.md`](RUNBOOK.md).

- **`DATABASE_URL` must be Supabase's session pooler.** The direct connection is
  IPv6-only and Render has no IPv6 egress; the transaction pooler (`:6543`)
  connects fine and then silently breaks pg-boss, so jobs are simply never
  picked up. Only `postgres.<ref>@aws-<region>.pooler.supabase.com:5432` works.
  Note the username is `postgres.<project-ref>`, not `postgres`.
- **`NEXT_PUBLIC_*` values are build-time, not runtime.** Next inlines them into
  the browser bundle, so they are `ARG`s in `web/Dockerfile`. Changing one
  requires a **rebuild**, not a restart — and if it is wrong the deploy still
  reports success while the browser fails with no server-side error to find.
- **Never put `sync: false` in a Render `envVarGroup`.** Render ignores such
  variables silently — no warning, no prompt, no error. Secrets go directly on
  the service's own `envVars`.
- **Literal values in `render.yaml` can come back.** A blueprint sync
  re-applies them over a dashboard edit, and a push to `main` can trigger one:
  ai-orchestrator's 2026-10-29 deploy was a blueprint sync. Today the file
  declares `MODEL_DEFAULT=claude-sonnet-5-5`,
  `MODEL_ESCALATION=claude-sonnet-5` and (Plan 3)
  `MODEL_TRANSCRIPTION=claude-haiku-5-5`, so a model changed only in the dashboard
  reverts on the next sync. Change it in the file. Until 2026-09-12
  (ai-orchestrator `afee9ce`) the file declared the retired `claude-opus-4-1`
  this way.
- **An API-only deploy of `ai-orchestrator` is the worst kind of broken.**
  Uploads succeed, the API returns `202`, the queue fills, nothing is ever
  scored, and nothing errors. `WORKER_MODE=embedded` (what ships) folds the
  consumer into the API so this cannot happen by omission — but it also means
  that if the API is down, *nothing is consuming the queue at all*.
- **`/health` does not prove the worker is alive.** It probes the API, which is
  fine either way. Use `/health/queue` with the bearer header, and read
  `oldest_ready_seconds` rather than queue depth — a busy worker has a deep
  queue and a tiny age; a dead one has an age that only climbs.
- **A paused Supabase project looks like a deleted one.** Its hostname stops
  resolving and the pooler answers `tenant/user postgres.<ref> not found`. That
  was misdiagnosed as deletion on 2026-09-06. Both free tiers sleep when idle,
  and each removes the traffic that keeps the other awake. Restore it from the
  dashboard; the data is kept.
- **`MODEL_DEFAULT` must not be a thinking model yet.** Default-path calls get
  `max_tokens` 2048, and only escalation raises it to 8192
  (`ai-orchestrator/src/agents/routing.ts`). Sonnet 5 thinks by default, and
  thinking shares that budget with the JSON the agents must return.
- **A lockfile edited on Windows can be one Linux cannot install.** `npm audit
  fix` here — especially twice, or after an `--omit=dev` run pruned the tree —
  can leave a `package-lock.json` missing entries for packages that only resolve
  on Linux (the `@emnapi/*` packages reached through `sharp`'s wasm fallback did
  it on 2026-09-12). `npm ci` passes locally, because those optional packages
  are not installed here, and then the deploy dies in thirteen seconds with
  `npm error code EUSAGE … Missing: @emnapi/runtime@… from lock file`.
  `npm install --package-lock-only` does **not** repair it: npm answers "up to
  date" and keeps the hole. Delete `node_modules` *and* the lockfile, then
  `npm install`. Only the image build proves a lockfile.
- **Secrets live in one git-ignored file**, `qualifier-secrets.env.txt`. Never
  paste it into a chat or open it with file tools — a changed file can be echoed
  into the conversation. Read it with scripts that print key names only.
- **`<html lang>` does not tell you which `web` build is live** — it is `en` in
  both the English and the Spanish builds. Look for UI text instead, such as the
  sign-in page's "Iniciar sesión".

## Deployed environment

Render (workspace `tea-cspp9nl6l47c73cu695g`, region `ohio`), one blueprint per
repo, all three services on `plan: free`, deploying `main` on push. Free-tier
consequences — spin-down after 15 idle minutes, ~1 minute cold start, 750
instance-hours/month — are real and are discussed in `docs/deployment.md`. Warm
every service before a demo.

Supabase project `jskuoazhcgfyetxrmxyi` (`us-east-1`, free plan) hosts Postgres,
Auth and Storage. **It is production, and the only project** — there is no dev
environment yet (`BLK-4`), so never point a local orchestrator at it. Its
tenants are `seguros` (life) and `medico` (health). `roadmap.md`'s older
entries call them `acme-life` and `bright-auto`; the UUIDs are the same.

## Conventions

- Commit subjects are prefixed with the repo: `web: …`, `db: …`. Bodies explain
  *why*, and the existing history sets a high bar worth matching.
- Migrations are timestamped and append-only. Never edit an applied migration —
  add a new one. Production's ledger records migrations under apply-time
  versions, so its names will not match the files; compare content, not names.
- Tests: `grading-engine` and `ai-orchestrator` use vitest; `db` uses pgTAP in
  CI against real Postgres. `web` has unit tests on Node's built-in runner
  (`npm test`) for its libraries and route helpers, and since 2026-11-22
  Playwright screen tests (`npm run e2e`, `CAL-3`) that drive Chromium
  against the local harness in `web/e2e/harness`: the real schema in an
  in-memory PGlite, no network beyond loopback, simulated scoring labelled as
  such. They need the `db` repo beside `web`, so they run from this workspace,
  not in CI, where the production build is still the check of the screens.
  Counts are in RUNBOOK.md § "Tests".

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
