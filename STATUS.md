# Status — verified 2026-12-12

One snapshot of what is true now. Until 2026-11-15 this file was a dated log
of every deploy since 2026-09-06 (1,300 lines). That log is in git history:
`git log -p -- STATUS.md`.

## Headline

**Plans 1–4b and system coherence stages 1–3 are in production, built for a
demo.** The product reads and
judges a client's documents, consolidates everything known about the client
into one profile with provenance, enforces El Salvador's data-protection law
(LPDP) in the database, and sends the profile to a CRM. There is no paying
customer and no real applicant data yet; the two tenants hold demo and QA
data.

## Deployed 2026-12-12: sensitive form answers closed (`SEC-2`)

A staff member with role `agent` could read every answer in
`applications.form_data`, including the fields a product marks
`"sensitive": true`. It was found on 2026-12-08 in the Qualifier-CRM fork,
which inherited this code. On production the hole was latent, because no
product marks a field sensitive yet.

- **Confirmed** on a scratch copy of the local database. A fixture agent's
  PostgREST request `applications?select=form_data` returned
  `"smoker":"yes"`, and so did its `case_bundle()`, while
  `application_form_for_viewer()` masked that answer. There were three causes:
  - `applications_select` has no role arm, and `authenticated` held SELECT on
    the whole table, so the masking lived only in that function;
  - `application-detail.tsx` selected the raw column and dropped it in the
    browser for agents, after it had crossed the network;
  - `case_bundle`, an invoker function doing `select *`, returned it to the
    case screen.
- **The fix**, ported from the fork's branch `p8/sec-2`:
  - **db `ad15605`** (`20261212000000_applications_form_data_closed.sql`):
    - SELECT on `applications` becomes a column list without `form_data`,
      for `authenticated` and `anon`;
    - `case_bundle()` takes the answers from the masking function and returns
      `masked_keys`;
    - `decision_letter()` names its columns;
    - `dashboard_metrics()` reads the income through the new
      `application_form_answer()`.
  - **web `b1818da`:** both screens read the answers only through the
    functions. A unit test refuses any `.from("applications")` select of
    `form_data` or `*`.
- **Tests:**
  - `applications_form_data_test.sql` has 52 assertions written from the
    attacker's side, 7 more than the fork's: the superadmin, and a dashboard
    band an agent must not see. It failed at assertion 1 before the
    migration.
  - Every pgTAP suite passes on a fresh build: 3,605 assertions in 51 files.
  - web: typecheck and lint are clean, 723 unit tests and 28 screen tests
    pass.
- **Shipped in an order that never breaks a screen:**
  1. **web first**, live at 07:12:50 UTC. It reads the answers through the
     function, which exists since `20261111000200`, so it works on either
     schema.
  2. **The migration**, ledger row 56 (`20261212071348
     applications_form_data_closed`), by RUNBOOK's method:
     - **Baseline:** the three functions it replaces hashed as their last
       migration files.
     - **Staging:** two md5-checked chunks (`_staging.chunks`, `sec2`).
     - **Rehearsal**, rolled back, with `monthly_income` marked sensitive on a
       `seguros` product:
       - an agent was refused the column and `*` (`42501`);
       - the viewer function and `case_bundle` masked `monthly_income` and
         kept the other answers, and `application_form_answer` returned null;
       - the agent's insert still worked;
       - underwriter, administrator and superadmin got the answer through the
         functions, never through the column;
       - `decision_letter`, `dashboard_metrics`, `quality_sample` and
         `search_clients` ran;
       - `anon` was refused.
     - **Apply:** `apply_migration` ran the staged text only if its md5
       matched the file.
  3. **After:**
     - the four function bodies hash as in the file;
     - `form_data` is the only column closed to `authenticated` and `anon`;
     - INSERT is kept, and the service role still reads the column;
     - 0 security-definer functions are open to `anon`;
     - the advisor's only new item is `application_form_answer` under
       `authenticated_security_definer_function_executable`;
     - the live API, called with the publishable key, answers
       `select=form_data` and `select=*` with `401` / `42501`, and
       `select=id` with `200`.
  4. db `ad15605` and docs `26a1d98` promoted to `main`.

  Nobody signed in: the two screens are tested on the local harness.

## Deployed 2026-12-11: develop promoted

GitHub access came back (see "GitHub suspended" below), so every repo's
`develop` went to `main` and Render deployed it. That shipped everything
held back since 2026-11-24: Plan 5, release 0.1's two fixes, the flow audit
(`docs/flows/`), the «marked paper» design pass (`docs/design-system.md`)
and Next.js 16.4.5.

- **Migration first.** `20261211000000_flow_audit_fixes.sql` (db `aaf6d02`)
  is applied to production, ledger row 55 (`20261212050052
  flow_audit_fixes`). The method was RUNBOOK's:
  - **Baseline.** The five functions it replaces hashed exactly as their last
    migration files on production (`md5(prosrc)`), so it overwrote nothing
    that existed only there.
  - **Upload and rehearsal.** It went up as two md5-checked chunks
    (`_staging.chunks`, `fa1211`) and was rehearsed in one rolled-back
    transaction, which checked:
    - a resolved case refused;
    - a bad brand colour refused, a valid one saved;
    - an underwriter refused the brand and shown 0 of the 2 privacy notices;
    - DELETE on products and playbooks closed to staff;
    - each product listed once on the setup checklist;
    - 0 security-definer functions open to `anon`, before and after.
  - **Apply.** `apply_migration` ran the staged text only if its md5 matched
    the file.
  - **After.** Every new function body hashes as in the file. The advisor's
    only new item is `set_tenant_branding` under
    `authenticated_security_definer_function_executable`, as for every staff
    RPC.
- **Deployed** (`main`, Render, 2026-12-12 ~05:04 UTC):

  | Repo | Commit |
  | --- | --- |
  | web | `29db70a` |
  | ai-orchestrator | `cb94596` |
  | db | `aaf6d02` |
  | docs | `fd3295c` |
  | grading-engine | `cc04cbd` (unchanged) |

  Render built web's image from the lockfile regenerated for Next.js 16.4.5,
  so that lockfile is proven on Linux.
- **Checked after:**
  - both services' `/health` answer 200;
  - `/health/queue` is `ok`, nothing waiting, no errors;
  - the sign-in page renders the new design with «Iniciar sesión» and no
    console errors.

  Nobody signed in: the deployed screens of the flow audit are tested on the
  local harness only (28 Playwright tests, `docs/flows/proposal.md`).
- **Tags.** `release-0.1` is pushed in all six repos.

## Release 0.1, the first complete beta (2026-12-01)

Tag `release-0.1` in all six repos, on `main`. In each submodule `main` was
fast-forwarded to `develop`, and the umbrella pins those commits:

| Repo | Commit |
| --- | --- |
| web | `a13651e` |
| ai-orchestrator | `1fdb65b` |
| db | `5d4cf4b` |
| grading-engine | `cc04cbd` |
| docs | `dcaa6d6` |

[`RELEASE-0.1.md`](RELEASE-0.1.md) has what is in it, how it was checked,
and the known issues.
- **Pushed and deployed on 2026-12-11**, together with what came after it
  (see "Deployed 2026-12-11"). Until then it ran only locally, with
  `local\qualifier.ps1 up`.
- **Production's database already has its schema.**

## GitHub suspended, 2026-11-29 to 2026-12-11

**Over on 2026-12-11.** `JSebasART` answers again with a new SSH key,
`~/.ssh/id_ed25519_qualifier`. Every Qualifier remote (umbrella and
submodules) is now `git@github-qualifier:JSebasART/<repo>.git`, an alias
in `~/.ssh/config`, because the default `github.com` key belongs to the
fork's account, `SebasJimenez-dev`. `.gitmodules` keeps `git@github.com:`,
so a fresh clone's remotes must be repointed. What follows is the record
of the gap.

Every fetch and push answers *«Your account is suspended»*. SSH still
authenticates as `JSebasART`, but the account is suspended, and the repos and
profile return 404.

Consequences:
- **Render** deploys from those repos, so the deployed services stay at the
  commits in "Services" above: web `7b583e6`, ai-orchestrator `5c9fc1f`.
- **Plan 5 code is not deployed.** The local `develop` branches are pushed up
  to 2026-11-26.
- **Plan 5 migration is applied** to production (2026-11-27), which the
  deployed code works with (see "Plan 5").
- **Git keeps working locally.** Commits stay on this machine, so keep a
  bundle or a second remote (`local/README.md`, "Git sin GitHub").

**The way to run current code is now local**: `local/` in this repo runs
Supabase, grading-engine, ai-orchestrator and web in Docker, with one command
(`local/README.md`; RUNBOOK.md § "Local development").

**First run, 2026-11-29** (Docker Desktop 29.9.3, WSL 2): `qualifier.ps1 up`
exited 0 in about 6 minutes.
- **Supabase:** all migrations through Plan 5 and the seed applied on
  Postgres 17. The database holds 2 tenants, 15 applications, 77 field rules
  and 3 buckets.
- **Services:** all three images built; grading-engine and ai-orchestrator
  report healthy.
- **Checked by hand:**
  - `/health` 200 on both services; `/health/queue` 200 with the worker
    draining the seed's jobs;
  - Auth, Studio and the sign-in page load;
  - web's tunnel reaches Auth from inside its container;
  - the browser reaches Auth with no CORS or CSP block (a wrong password
    answers `invalid_credentials`);
  - the orchestrator reaches Storage and the engine.
- **Accounts:** the 7 `@claude.test` accounts exist locally, created by
  `qualifier.ps1 accounts` with QA's `TEST_ACCOUNTS_PASSWORD` from the
  workspace `.env`. All 7 sign in. Through RLS, seguros sees 9 applications,
  medico 6 and the superadmin 15.
- **pgTAP against the local database:** `qualifier.ps1 test` passes 3,511
  assertions in 49 files. Six failed on the first run, all from test
  fragility, fixed in `db` (uncommitted):
  - `sign_in_audit` 6–8: sessions inserted without an id. GoTrue 2.197's
    `auth.sessions.id` has no default.
  - `crm_retention_files` 36–37: due dates set with UTC `current_date`, while
    the metrics count in El Salvador's calendar. They fail from 18:00 local
    time.
  - `analytics_replica` 31: `bmi` matched "submitted", which two seed
    applications carry. CI also loads the seed, so it likely fails there too
    (not verified: CI is not readable from here).
- **Anthropic key replaced, 2026-11-30.** The key in
  `qualifier-secrets.env.txt` (SHA-256 prefix `4f74e969`, also in
  `render-blocks.env`) answered `401 invalid x-api-key`. The owner put a new
  one (`8837239d`) in that file and in `local/.env`, and all three models
  answer 200. Whether the deployed orchestrator used the old key is unknown;
  Render's logs show no authentication errors since 2026-11-25.
- **Reading and scoring, end to end (2026-11-30).**
  - **QA persona L01** (`run_suite.mjs personas --codes L01` with
    `QA_BASE_URL=http://localhost:3000`), application `b26f5261`. It was
    sent, every document read, and scored in about 45 s.
    - Identity matched on national id, name and date of birth.
    - Income USD 3,200 was read at 0.98 confidence; the narrative is in
      Spanish.
    - Decision approve, tier Preferente, as MATRIX expects.
    - Final score 87.3, not MATRIX's 100: the local seed has playbook v1
      (`age_score`, `income_adequacy`), not production's.
    - A case was opened.
  - **Plan 5 intake, QA persona B01's file.** `expediente-completo.pdf` went
    into «Subir documentos» on a draft (`44ca5012`) with «Detectar
    automáticamente».
    - The classifier cut the one PDF into four documents in 10 s (USD 0.023):
      a DUI (both sides on one page), a salary constancia, a loan statement
      and «Otro» for a supermarket receipt. That is MATRIX's expectation.
    - All four were read.
  - The suite still skips `plan5_only` personas when every file lacks a
    type, because production has no intake area. B01 was driven by a
    scratch script instead.
- **The full QA suite against the local stack, 2026-11-30**
  (`qa/2026-11-26-suite/runs/2026-11-30-local/`: `resultados-*.md`, the
  scripts, `ui-log.json`).
  - **Setup.**
    - The local database was reset, then given production's configuration,
      read through the connector: the 9 published playbooks (md5-identical),
      the 3 products that differed, and consent enforcement.
    - Files were regenerated `--as-of 2026-11-30`.
    - Privacy testing mode was on in both tenants, and off for V01.
    - The run cost about USD 4.20 over 237 model calls.
  - **Personas: 48 of 49 run.** V02 needs a limitation request executed in
    Privacidad by hand.
    - 29 match MATRIX on decision, rule trace and rule score.
    - 11 fraud personas were blocked as intended, their forged document
      flagged and not counted: F01, F04, F05, F10, F13, F15, F16, F17, F19,
      F20 and F21. F21 was blocked by its own expired DUI, so the brother's
      constancia was never checked.
    - V01's documents were never read: the consent gate held.
    - R07 was blocked by outdated documents, as expected.
    - B01's single PDF was cut into its four documents and scored 82.5
      Estándar, exactly as MATRIX says.
  - **File cases: 46.**
    - All 15 image encodings were converted to JPEG and read.
    - The ten refusals show their Spanish message: PNG or HTML posing as
      PDF, SVG, an empty file, DOCX/XLSX/TXT/ZIP, a 25 MB PDF and a 48 MB
      photo.
    - HEIC was not generated (`pillow-heif` is missing).
    - **20 cases were uploaded but not read**: the Anthropic credit ran out
      at 23:51 (from application N.º 68).
  - **Found** (1–3 fixed on 2026-12-01 for release 0.1, checked live on the
    local stack):
    1. **Fixed (`web` `a13651e`): a multi-page TIFF lost every page after
       the first in a typed row.** `new-application-form.tsx` kept
       `added[0]`. H05's constancia was flagged as incomplete, and file case
       21 lost its page too. The pages now go as one batch of the row's type,
       which the service joins into one PDF.
    2. **Fixed (`web` `a13651e`): «Registrar cliente» accepted a DUI whose
       check digit fails.** F03's `00413792-5` was stored. ClientForm now
       refuses a new or changed number that does not check.
    3. **Fixed (`ai-orchestrator` `1fdb65b`): running out of API credit
       rejected documents for good.** The API answers `400
       invalid_request_error`, which `extract.ts` (and `classify.ts`) treated
       as a defect of the document. It is now retried like a bad key, and
       shown in `/health/queue`.
    4. **False tamper flags on honest documents** block scoring. Any entry
       in `tamper_flags` fails `sys_tamper`.
       - H06 and R05: the suite drew the DUI address past the card's edge.
         The generator is fixed (`qa` `1aa5388`).
       - R09: the agent's own amortization arithmetic was wrong (the printed
         USD 37,025.35 is right). Open, in RELEASE-0.1.md's known issues.
    5. **Missed (open):** F03's altered birth date and F18's swapped photo
       (AI scores 97 and 100, no flag).
    6. **Differences from MATRIX that are not defects:**
       - F07b declined: the same-file link and three high mismatches gave
         an AI score of 0.
       - H07 was saved as a draft: the form will not send without lab
         results.
       - The «Otro documento» row took all 21 photos, because the
         20-per-drop cap applies only to the intake area.
- **Found on that run:**
  - Supabase's ports listen on all interfaces. Windows Firewall blocks them
    today (Public profile, no Docker rule). `local/README.md` gives the
    Docker Engine `"ip"` setting that would close them.
  - `public.ecr.aws` rate-limits anonymous pulls; the CLI retried on its own.

## Services

| Service | Render id | Deployed commit (`main`) |
| --- | --- | --- |
| `qualifier-web` | `srv-da0nst5bedkc73b76bc0` | `b1818da` (live since 2026-12-12 07:12 UTC) |
| `qualifier-ai-orchestrator` | `srv-da0n7dlbedkc73b5lg8g` | `cb94596`, embedded worker (live since 2026-12-12 05:02 UTC) |
| `qualifier-grading-engine` | `srv-da0n6ak9v7es739oo1eg` | `cc04cbd` |

This table is what Render runs, read from Render on 2026-12-12; it matches
each repo's `main` and the umbrella's pins. All three services are on Render's free plan: they sleep after 15 idle minutes,
so warm them before a demo (RUNBOOK.md).

Last checked 2026-12-12 ~07:15 UTC, after web's `SEC-2` deploy. The
orchestrator's `/health` answers 200, and sign-in at `/` answers 200
(`/login` redirects there since the design pass). `/health/queue` was last
read at ~05:10 UTC, `ok` with nothing waiting.

## Database

| Project | Ref | Ledger rows |
| --- | --- | --- |
| Production | `jskuoazhcgfyetxrmxyi` | 56 (2026-12-12) |
| Development | `vtcrbrajexbsberrqwvo` | 63 |

Every migration since Plan 1 was replayed locally, rehearsed in a rolled-back
transaction on dev and then on production, and applied with an md5 guard
(RUNBOOK.md § "Apply a migration"). Invariants checked on production after
the last apply:

- RLS is on for every public table, and every personal-data table is in
  `personal_data_stores`.
- No security-definer function is executable by `anon`, and `anon` holds no
  write grant on any table.
- The privacy wrapper chain (Plan 2 `*_base`, Plan 3 and Plan 4 hooks,
  Plan 4b `privacy_p4_erase_base`) is intact.
- `analytics_private` and `integration_private` are unreachable to signed-in
  users.

Data: two tenants, `seguros` (life) and `medico` (health); 12 published
document types each; 17 clients with 17 profiles and 316 facts; consent
enforcement on in both tenants; 0 integration destinations.

## Tests (2026-11-15)

- db: 45 pgTAP suites in the local replay, including three attacker suites.
- ai-orchestrator: 1,379 tests. grading-engine: 299 tests.
- web: 622 unit tests, typecheck, lint and the production build.
- Stages 1–3 (2026-11-23, deployed 2026-11-24): db 47 suites / 3,444 assertions;
  web 663 unit tests and 24 Playwright screen tests. See "Closing stages 1–3".

## What each plan added

| Plan | In production since | Summary |
| --- | --- | --- |
| Base product | 2026-09 → 11 | Extraction, consistency and narrator agents; playbook scoring that fails closed; cases with SLA; tenant isolation; audit trail |
| 1. Document types | 2026-11-08 | Editable types, versioned acceptance rules judged by grading-engine with no model call, analyst overrides, test bench |
| 2. LPDP / ARCO-POL | 2026-11-12 | Purposes and consents, `processing_gate()` before every model call, processing state, inventory (RAT), rights requests and portal, erasure, notices, incidents |
| 3. Client data | 2026-11-13 | Facts with source and date, survivorship profile with conflicts, enrichment and employer catalogue, transcription, full-text and semantic search, segments, dashboards, pseudonymized analytics replica |
| 4. CRM export | 2026-11-15 | `integration_payload()`, event outbox, signed webhooks, public API v1, CSV/XLSX CRM templates, propagation of erasures and restrictions |
| 4b. Native connectors | 2026-11-15 | HubSpot, Dynamics 365 and Odoo with wizard and versioned mappings, «CRM simulado», retention deletes the CRM copy |
| 5. Intake, letters, repeated facts | 2026-12-11 (schema since 2026-11-27) | One intake area sorted into documents, files normalized to JPEG/PDF, resumable uploads, per-company letter sending, field rules against repeated facts. See "Plan 5" |

Design records: [`plans/`](plans/README.md). Integration guide:
`docs/integrations.md`.

## System coherence, stage 1 (2026-11-21)

Stages 1 to 3 were deployed on 2026-11-24 (see "Closing stages 1–3",
"Shipped"). The notes below say "not deployed" as of when they were written.
The goal is to connect the configuration screens, not to add features. A company
now shows what it still needs before it can score an application, and each
missing item links to where it is fixed.

- **db**: migration `20261121000000_tenant_setup_status.sql` adds
  `tenant_setup_status()`. It is read-only and `security invoker`; only the
  company's own admin or a superadmin may call it. A new suite,
  `tenant_setup_status_test.sql` (20 assertions, attacker cases first), writing
  it caught a NULL-role bypass before it shipped. All 46 suites pass in the
  local PGlite replay.
- **web**:
  - **Company page:** opens on «Puesta en marcha», and the company list shows
    whether each company can score.
  - **Products:** each product shows its state (without form, without
    playbook, draft without publishing, waiting for approval, missing document
    type, ready).
  - **Product page:** steps, a «Ficha comercial» labelled as not affecting the
    score, and a warning when its hiring ages differ from the playbook's.
  - **Playbook editor:** «Antes de publicar» (test and backtest) sits above
    «Publicar», and the latest backtest shows next to the button. The starter
    creates a draft first and offers direct publishing only when nothing has
    been scored.
  - **Home:** «Qué hacer ahora» for admins and superadmins.
  - **Configuración:** in three groups.
  - **New application:** warns when the product has no published playbook.
  - **Breadcrumbs:** on product, playbook and company pages.
  - **Removed:**
    - the folded «Crear producto» on the company page;
    - the cards that only pointed at Privacidad › Aviso;
    - the unused «Nombre de la escala» field;
    - the playbook's «Descalificadores» section. grading-engine declines on any
      `on_fail: disqualify` rule whether or not it is listed, so unticking one
      there changed nothing.
  - **Tests:** 637 unit tests (15 new), typecheck and lint pass.
- **Walked** on the local harness (localhost, every migration in PGlite) as
  superadmin, tenant admin and agent. The walk went from an empty company to
  one ready to score: create it, create a product from the checklist, create a
  starter draft, publish it, and the company turns ready. It also covered the
  age-mismatch warning and the agent's warning on a product without a
  playbook.
- **Not verified:** the playbook test and backtest against real services (the
  harness's orchestrator is a stub), and anything on the deployed site.
- **To ship:** rehearse and apply the migration (RUNBOOK.md § "Apply a
  migration") *before* promoting web. Until then, a web build that calls
  `tenant_setup_status()` shows the checklist's error instead of the list.

### Stage 1.5: one vocabulary, one way to say «not for you» (2026-11-21)

This is on `develop` in `web` and `docs`, not deployed, and needs no
migration. The vocabulary agreed with the owner is in `docs/ui-vocabulary.md`.

- **Vocabulary:**
  - «Usuarios» replaces «Personal», «Personas con acceso» and «Equipo».
  - «Cliente» is used in operations; «Titular» stays only in Privacidad.
  - «Solicitante del portal», a leftover of the removed intake, becomes «Sin
    cliente vinculado».
  - The Privacidad tabs «Solicitudes», «Ajustes» and «Personal» become
    «Derechos ARCO-POL», «Configuración» and «Confidencialidad».
  - Columns that show the number say «Puntaje».
  - «Orquestador» and «motor de calificación» no longer reach the screen: the
    services are «el servicio de análisis» and «el servicio de reglas».
  - Staff screens use «tú» (about 200 strings, mostly Integraciones and
    Privacidad). What a client reads keeps «usted».
- **«Sin acceso»:** one component replaces six phrasings. It answers in place,
  including Privacidad, which used to redirect to /forbidden, and it names the
  roles that use the screen and the reader's own.
- **Navigation:**
  - «Panel» is now «Inicio».
  - The menu has two titled groups: «Operación», then «Administración» (or
    «Consulta» for an underwriter).
  - Underwriters get Productos read-only.
  - Administrators reach Usuarios inside Configuración.
  - A superadmin no longer sees «Registrar cliente / solicitud»: they could
    register an application but never attach its documents. They can still
    correct an existing client.
- **Tests and checks:** 641 unit tests pass, including
  `ui-vocabulary-2026-11-21.test.ts`, which fails if a retired word, an internal
  service name or a staff «usted» imperative comes back. Typecheck, lint and
  the production build pass.
- **Walked** on the local harness as underwriter, agent, tenant admin and
  superadmin: menus, refusals, the Privacidad tabs, Configuración and Usuarios.

### Stage 2: the client flow end to end (2026-11-22)

This is on `develop` in `db`, `web` and `docs`. It is **not deployed, and
migration `20261122000000_answer_case_info_request.sql` is not applied**.

- **«Pedir más información» works again.** Since the self-service portal left
  (2026-11-11), a case sent back for information told nobody and could leave
  «Esperando al cliente» only by being decided.
  - `answer_case_info_request()` (db) lets the front desk, the administrator
    or the underwriter record the client's answer: a new document or a note.
    The case returns to review, the deadline resumes, and a new document
    triggers a rescore.
  - The request shows on the application (with the answer form), on the case,
    and as a notice on the client.
  - `answer_case_info_request_test.sql`: 19 assertions, attacker cases first.
- **«Dónde está».** Application and case share one bar: Registrada →
  Documentos → Puntuación → Caso → Decisión → Carta. Where it stops, it gives
  the cause and the action: stuck or unreadable document, service with no
  answer, missing consent, spending cap, missing documents, waiting on the
  client.
- **«Te toca» on Inicio.**
  - Agents now land on Inicio and see the analyst's requests, unreadable
    documents, stuck applications and drafts, oldest first.
  - Underwriters see what is overdue or due today and the answers that came
    back. Their landing page is still «Mi cola».
- **Fixes:**
  - An agent's required-document count now includes the sensitive documents
    they cannot open («2 de 3», as the analyst sees it), for submission too.
  - The case has «Tomarlo» and «Ver cliente».
  - «Registrar cliente» warns when the DUI is already a client.
  - The letter says «Solicitud N.º», not a fragment of the case id, and
    «cliente».
- **Tests and checks:** 657 unit tests, typecheck, lint and the production
  build pass.
- **Walked** on the local harness: underwriter takes a case and asks for
  information → agent sees it in «Te toca», on the client and on the
  application, and answers → the case returns to its analyst, whose «Te toca»
  shows «Respuesta recibida». Also checked: the agent's document count, the
  DUI warning and the letter.
  - The walk caught an ambiguous embed (`case_comments` → `cases` has two
    foreign keys, PGRST201) that production would also have refused; fixed
    before commit.
- **Not verified:** a rescore after an answer with a document, because the
  harness's orchestrator is a stub.
- **Pre-existing pgTAP problems**, not caused by these changes (both checked
  with the new migrations skipped):
  - `crm_retention_files_test` fails 2 of 54 in the local replay with or
    without them, probably date-dependent (business days on a weekend).
  - `crm_connectors_test` assertion 144 fails on some runs and passes on
    others.
- **Next.js:** the build reports that the installed version has a known
  security vulnerability. Nothing was upgraded.

### Stage 2.5: the demo, run by a browser (2026-11-22)

On `develop` in `web`. Not deployed. No migration.

- **`web` has screen tests** (`CAL-3`, `CAL-4` in part): `npm run e2e`, 12
  Playwright tests, about 50 s, against the local harness. The harness is now
  in `web/e2e/harness`, no longer in a session scratchpad, and runs on Node
  alone (it was bash plus PowerShell). Specs:
  - `demo-flow`: cliente → solicitud → caso → pedido de información →
    respuesta → aprobación → carta, as the executive and the analyst of
    `seguros`.
  - `roles`: each role's menu, «Sin acceso» on five screens, and no decision
    controls for the executive.
  - `setup`: an empty company reaches «Lista para puntuar» through its
    checklist.
- **Simulated scoring in the harness, labelled.** On submission it applies
  `processing_gate()` first. Then it writes a score of 70, tier «Simulado»,
  with a narrative that begins «PUNTAJE SIMULADO». It also writes the read
  documents, the case and the audit entries, as `processApplication()` does.
  The rule trace stays empty: no outcome is invented.
- **Demo script** in `RUNBOOK.md` § "Demo", one table of ten steps in two
  versions:
  - the deployed site with real AI, run by the owner, in `seguros`, with a
    plan B;
  - the local harness, run by `demo-flow`.
- **Bugs the tests caught, fixed:**
  - An application decided by an analyst briefly read «Aprobada
    automáticamente: no pasó por un analista» until its case loaded.
  - «Esta solicitud es anterior a la exigencia de consentimiento» appeared in
    a company that never required consent.
  - One staff dialog still used «usted» («suba su foto»).
- **Harness accounts:** an executive and an analyst of `seguros`, so the
  business demo does not run in `medico`. `medico` enforces consent with no
  published notice; it is the Plan 2 demo, where nothing is processed.
- **Dependencies:** `@playwright/test` 1.61.1 and `@electric-sql/pglite`
  0.5.15, both dev-only and pinned. The lockfile only gains their five
  entries. A plain `npm install` had also dropped `@emnapi/core` and
  `@emnapi/runtime`, the Linux trap in CLAUDE.md, so the lockfile was rebuilt
  from the previous one, and `npm ci` passes. `e2e/` is in `.dockerignore`.
- **Checks:**
  - 12/12 e2e, three demo runs in a row and one cold run that starts and stops
    the harness itself.
  - 657 unit tests, typecheck, lint and the production build.
- **Not covered:** extraction, rules, narrative, rescoring and the playbook
  test. They need the real orchestrator: that is the deployed version of the
  demo, which the owner runs. CI does not run the e2e, because it needs the
  `db` repo beside `web`.

### Stage 3: the privacy surface, thirteen tabs to seven (2026-11-22)

On `develop` in `web` and `docs`. Not deployed. No migration. Nothing was
removed from the database.

- **Audit first.** All 13 tabs, plus «Evidencia», were walked as `medico`'s
  administrator, `seguros`'s administrator and the superadmin. Each tab got a
  card: what it writes, what feeds it and what it feeds. The owner approved
  the classification, including the four marked as touching consent,
  ARCO-POL, erasure or `integration_payload()`, which only change place.
- **Now:** Resumen · Aviso · Consentimientos · Derechos ARCO-POL · Retención ·
  Inventario · Registros. Incidentes is a tab for the superadmin only.
  - **Configuración** split by use:
    - the controller and the portal → Aviso;
    - deadlines and access reports → ARCO-POL;
    - «Consentimiento obligatorio» → Consentimientos.

    A part saves only its own keys.
  - **Finalidades** → Aviso. The notice is now prepared on one page.
  - **Encargados** → Inventario.
  - **Accesos and Transferencias** → Registros.
  - **Confidencialidad** → the company's Configuración. A superadmin reads it
    at its old address.
  - **Old addresses** redirect: 307, at an anchor in the page that holds the
    content.
- **Retención:** one line per policy, opened one at a time.
- **«Tú» on the staff privacy screens**, three integration messages and the
  glossary. The vocabulary guard now catches those forms.
- **Checks:** 24/24 e2e (12 new for privacy), 663 unit tests, typecheck, lint
  and the build.
- **Left as is:** the default staff confidentiality text says «usted». It is
  a formal document stored as data, and the administrator edits it.

### Closing stages 1–3 (2026-11-23)

**Shipped 2026-11-24 (~02:30 UTC).**
- **Migrations, production:** `tenant_setup_status` and
  `answer_case_info_request` were rehearsed in one rolled-back transaction
  with both new pgTAP suites: 39 of 39 assertions passed, and no
  security-definer function is executable by `anon`. Then each was applied
  with the md5 guard. The ledger has 52 rows. The security advisor lists
  `answer_case_info_request` with the other staff RPCs that are
  `SECURITY DEFINER` and executable by `authenticated`, by design.
- **Not on dev:** `qualifier-dev` was paused, so the rehearsal ran on
  production only. Dev's ledger still lacks both migrations.
- **Code:** `docs`, `db` and `web` were pushed on `develop` and
  fast-forwarded to `main`. web `b13014b` is live; grading-engine and the
  orchestrator did not change.
- **«Puesta en marcha» in production:** both `seguros` and `medico` read
  *not ready*. Every product is ready; the one failing check is `notice`.
  Consent is enforced in both and neither has a published privacy notice.
  This is the owner-checklist item under "Open" below, and the new screen now
  shows it.
- **Not verified:** the signed-in screens on the deployed site, and the
  deployed demo with real AI (step 4 below).

**Where the work was before shipping.** All of it was committed on `develop`
in `db`, `web` and `docs`, plus the umbrella's `main`:

| Repo | Commits | Ahead of `origin/develop` |
| --- | --- | --- |
| `db` | `bb7c7e2`, `245212d` | 2 |
| `web` | `150ffe2`, `155cad0`, `3677afd`, `c23e2a7`, `b13014b` | 5 |
| `docs` | `c785918`, `e4962ab`, `e49ddda`, `e782d95`, `159e072` | 5 |
| umbrella `main` | STATUS, RUNBOOK and the CLAUDE.md line on tests | 5 ahead of `origin/main` |

**Evidence, 2026-11-23, on those commits:**
- db: 47 pgTAP suites, 3,444 assertions, all passing in the local PGlite
  replay of CI. They include `tenant_setup_status_test` (20) and
  `answer_case_info_request_test` (19). The two suites that failed in earlier
  runs, `crm_retention_files_test` and `crm_connectors_test`, passed this
  time. The earlier failure fits a weekend date: business days.
- web:
  - 663 unit tests, typecheck and lint;
  - 24 Playwright tests, from a cold start that starts and stops the harness:
    the demo flow, roles, setup and privacy;
  - the production build.
- `graphify update .` was run after the last change.

**Security review** of every change in stages 1 to 3:
- `answer_case_info_request()` is `security definer` with
  `search_path = public`, and its role check is wrapped in `coalesce` against
  a NULL role.
  - Another company's case reads as `not_found`. The case row is locked
    before the transition. It runs only from `waiting_on_applicant`.
  - A note is capped at 2,000 characters and stored as text; React escapes it
    on screen.
  - Rescoring still goes through `processing_gate()`.
  - Execute is revoked from `public` and `anon`.
- `tenant_setup_status()` is `security invoker`, so RLS still applies. Only a
  superadmin, or an administrator of that company, may call it, with the same
  NULL guard. Execute is revoked from `anon`.
- web: no new API route, no new use of the service-role client, no
  `dangerouslySetInnerHTML` and no browser storage. Every change to API
  routes and the service client is wording only.
  - The privacy reorganisation moves screens. Every write still goes through
    the same database functions.
  - The retired routes redirect (307) and render nothing.
- The local harness is committed under `web/e2e/harness`:
  - its JWT secret is local-only, so its tokens mean nothing to Supabase;
  - it listens on 127.0.0.1 only, behind an egress guard;
  - `/__signin` and `/__simulate/score` exist only there;
  - `e2e/` is in `.dockerignore`, so none of it reaches the image.
- **One finding, not fixed:** the build reports that Next.js 16.4.3 has a
  known security vulnerability. Upgrade it on its own, and prove the lockfile
  with an image build (CLAUDE.md, Windows lockfile trap).
- **Fixed in this closing:** RUNBOOK's deployed demo said `seguros` does not
  enforce consent. That is true only in the harness; production enforces it in
  both tenants. The deployed script now starts with a published notice and
  the client's consent (step 1b). Without them, the demo application would
  land in manual review without analysis.

**The ship plan as written (steps 1 to 3 done 2026-11-24; step 4 is the owner's):**
1. Push `develop` in `db`, `web` and `docs`.
2. Rehearse migrations `20261121000000_tenant_setup_status` and
   `20261122000000_answer_case_info_request` on the development project, then
   on production, in a rolled-back transaction. Then apply them with the md5
   guard (RUNBOOK.md § "Apply a migration").
3. Promote `db`, then `web` (RUNBOOK.md § "Promote develop to main"). `web`
   calls both functions: deployed before them, the setup checklist and
   «Listo, avisar al analista» fail.
4. The owner runs the deployed demo (RUNBOOK.md § "Demo") with real AI. It
   covers what the harness cannot.

**Left out of these stages**, each with where it was found:
- Not verified against the real pipeline:
  - extraction, rules and narrative;
  - the rescore after an answered request that brings a new document;
  - the playbook test and the backtest before publishing.

  The harness simulates scoring, so step 4 of the deployed demo covers these.
- `npm run e2e` is not in CI: it needs the `db` repo beside `web` (`CAL-3`).
- «Faltan por adjuntar» on «Dónde está» also covers a document that is
  attached but read with no fields, or not yet accepted. The wording sends the
  executive to look for a file that is there. Found in the stage 2.5 walk.
- The case queue shows a due date («Vence») on resolved cases. Found in the
  stage 2.5 walk.
- A second client with the same DUI is warned about, not blocked. The
  database has no uniqueness rule, and existing data has not been checked for
  duplicates (stage 2).
- The default staff confidentiality text says «usted». It is a formal
  document stored as data, which the administrator edits (stage 3).
- The harness does not evaluate Storage RLS, MFA enrolment or WhatsApp. Those
  are only covered by production use (`web/e2e/harness/README.md`).
- After deployment, check «Puesta en marcha» in both production tenants. A
  company that enforces consent with no published notice shows as not ready.
  That is correct, and it is how `medico` looks in the harness.

## Plan 5: intake, letters, repeated facts (2026-11-24)

**Committed on `develop`, not pushed, not deployed: `db` `9422e8e`,
`ai-orchestrator` `b321368`, `web` `cd2e284`, `docs` `dcaa6d6`. Migration
`20261124000100` is applied to production (2026-11-27); dev was rehearsed
only.**
Six changes the owner asked for. Design record:
[`plans/05-ingreso-cartas-datos.md`](plans/05-ingreso-cartas-datos.md).

- **One intake area.** Staff drop every file at once. The orchestrator's new
  classifier says which pages form which document and of which type, and the
  service then cuts and joins the files. Examples: a DUI in two photos becomes
  one PDF; a PDF holding three documents becomes three. A type chosen at upload
  joins everything under it with no model call. The service writes the result
  through `materialize_document_batch()`. A document is still one row and one
  object, so erasure, retention and deletion are unchanged.
- **One format.** In the browser, every picture (HEIC, TIFF, BMP, AVIF, .jfif,
  …) becomes one JPEG of at most 2400 px and under 4.5 MB. A PDF stays as it is,
  up to 20 MB (the bucket limit goes from 5 MB to 20 MB). Stored names are
  neutral (`documento.jpg`); the original's name, size and SHA-256 are kept in
  `documents.origin`.
- **Progress and resuming.**
  - A bar per file and one for the whole drop.
  - Pending files wait in IndexedDB: 24 h at most, deleted on upload, on
    «Descartar» and on sign-out.
  - A failed connection is retried when the browser is back online.
  - «Reanudar» offers the files again after a reload.
- **Decision letters per company.** Configuración › «Cartas de decisión»: off,
  manual or automatic; which outcomes; e-mail and/or WhatsApp; summary or full
  letter; signature. Sending cannot be turned on without the legal-review
  confirmation, which the database also enforces. Letters go through the
  existing outbox. The orchestrator writes them with the printed letter's
  wording and re-checks the client's processing state when sending. The letter
  page shows what was sent and has «Enviar carta».
- **Fewer repeated facts.** `client_field_rules` maps, drops-when-known or
  drops document fields that repeat the profile: `sex`/`gender` → the new
  `identity.sex`; a lab's `patient_name`; every `issue_date`; MRZ lines. An extra
  that repeats a value of the same reading is dropped too. The migration
  re-derives existing facts once, and the extraction prompt asks for fewer
  repeats. «Historial» shows only when there is more than one value.
- **Decision cue.** The chosen outcome gets its colour, a ring, a check, and a
  line «Vas a registrar: …»; the others are dimmed.

**Evidence, 2026-11-24, on the working trees:**
- **db**: 48 of 49 pgTAP suites pass in the local PGlite replay, including the
  new `document_intake_letters_test.sql` (49 assertions, attacker cases
  first). The one failing suite is `crm_retention_files_test` (52/54), which
  fails the same way without this migration (business days).
- **ai-orchestrator**: 1,410 tests and the typecheck. New `pdf-lib` 1.17.1.
  The lockfile only gained its five entries.
- **web**:
  - 683 unit tests, typecheck, lint and the production build;
  - 27 Playwright screen tests, including the new `intake.spec.ts`: a
    two-file drop, a cut connection retried and resumed after a reload, the
    letter settings, and the blob: worker the HEIC decoder needs. The
    harness simulates the sorting, labelled as such.
  - New `heic-to` 1.6.7 and `utif` 3.1.0. `npm install` dropped
    `@emnapi/core` and `@emnapi/runtime` again (CLAUDE.md, the Windows
    lockfile trap), so the lockfile was rebuilt from the previous one plus
    the three new entries. `npm ci --dry-run` passes.
  - The CSP gains `worker-src 'self' blob:`. Without it the HEIC decoder's
    worker is blocked, which a screen test now proves.

**Not verified:**
- the classifier on real documents;
- pdf-lib on real scans;
- a real HEIC or TIFF photo in a browser;
- a letter actually e-mailed (`MAIL_API_KEY`/`MAIL_FROM` on the orchestrator);
- the image build of either lockfile.

**To ship, in order:**
1. ~~Push `develop` in `db`, `ai-orchestrator`, `web` and `docs`.~~ Done
   2026-11-26.
2. ~~Rehearse on dev, then production, and apply.~~ Rehearsed 2026-11-27 on
   both, each in one rolled-back transaction; applied to production the same
   day with the md5 guard (evidence below).
3. Promote `db`, then `ai-orchestrator`, then `web`. web's intake calls the
   orchestrator's new route; before that, a batch waits for the sweep.

**Applied to production, 2026-11-27 ~19:01 UTC.** It went through
`apply_migration`, wrapped in a `do` block that ran the staged text only if
its md5 (`003b1431…`) and length matched the file at `db` `9422e8e`.

Checked on production after the apply:
- **Ledger:** 54 rows; the last is `20261127190143 document_intake_letters_field_rules`.
- **Tables:** `tenant_letter_settings` (0 rows: every company is off) and
  `client_field_rules` (77 platform rules); 43 platform attributes.
- **Columns and triggers:** the three new `documents` columns;
  `documents_origin_guard` and `case_decisions_queue_letter`.
- **Grants, as designed:**
  - service role only: `materialize_document_batch`,
    `decision_letter_delivery`, `refuse_decision_letter`,
    `apply_client_field_rules`;
  - executable by nobody: `queue_decision_letter`;
  - staff: `save_letter_settings`, `send_decision_letter`,
    `take_out_of_batch`;
  - `anon` reads neither new table; `authenticated` writes neither.
- **Invariants:**
  - 0 `SECURITY DEFINER` functions executable by `anon`;
  - 0 `anon` write grants;
  - 0 public tables without RLS;
  - 6 of 6 privacy `*_base` functions;
  - bucket limit 20 MiB.
- **Data:** current client facts 297 → 229, unmapped document facts
  138 → 50, 10 facts in the two new attributes, 17 profiles. These are the
  rehearsal's numbers.
- **Security advisor:** the only new findings are the three staff RPCs above,
  under `authenticated_security_definer_function_executable`, as for every
  other staff RPC. Nothing else is new: the five internal tables with RLS and
  no policy, pgmq's mutable search paths and leaked-password protection
  (owner checklist) were all there before.

The `main` code deployed until 2026-12-11 (web `7b583e6`, ai-orchestrator
`5c9fc1f`) worked with this schema:
- staff uploads still insert `uploaded` rows, which the policy admits;
- no company has letters on, so the decision trigger does nothing;
- `record_document_facts()` adds `dropped` only when it drops something.

Production can therefore run on the new schema until `db`, `ai-orchestrator`
and `web` are promoted. Dev was rehearsed but not applied: its ledger is
still 63 rows and it lacks the three earlier migrations too. The staged
chunks (`p5_*` in `_staging.chunks`) are still on both projects.

**Rehearsal, 2026-11-27.** The files were uploaded in md5-checked chunks from
`db` `9422e8e`: the migration `003b1431…`, 57,925 characters, and the suite.
`qualifier-dev` was paused and was restored for this.

| | dev (`vtcrbrajexbsberrqwvo`) | production (`jskuoazhcgfyetxrmxyi`) |
| --- | --- | --- |
| Ran | its 3 missing migrations (`tenant_setup_status`, `answer_case_info_request`, `privacy_testing_mode`), then Plan 5 | Plan 5 (its ledger already has the other three: 53 rows) |
| `document_intake_letters_test` | 49/49 | 49/49 |
| `SECURITY DEFINER` executable by `anon` | 0 | 0 |
| `anon` write grants | 0 | 0 |
| Public tables without RLS | 0 | 0 |
| Personal-data tables missing from `personal_data_stores` | none | none |
| Privacy `*_base` functions | — | 6 of 6 |
| Bucket limit | 20 MiB | 20 MiB |
| Current client facts | 0 → 0 | 297 → 229 |
| «Otros datos de documentos» (unmapped document facts) | 0 → 0 | 138 → 50 |

Both projects were left as they were. Dev's ledger is still at 63 rows, with
no new tables and the bucket at 5 MiB.

On production, the rules map 21 values into the profile:
- `place_of_birth` ×5, `sex` ×4 and `gender` ×1 (into the two new
  attributes);
- `dui_number` ×3;
- `employer_name` ×2, `employment_start_date` ×2, `hire_date` ×1;
- `district_municipality`, `marital_status` and `profession`, ×1 each.

What stays under «Otros datos» is the documents' own content. Some keys are
there on purpose:
- `proof_of_income.department` ×3 has no rule: a payroll department is not
  an address;
- `patient_sex`, `mrz_sex` and `mrz_nationality` stay where the client has
  no sex or nationality on record yet: they are only dropped when the
  attribute is already known.

The rest is the documents' own data:
- blood pressure ×6 and last visit ×5;
- cholesterol, haemoglobin and other lab values;
- contract type ×3 and employer address ×3.

**Open questions for the owner:**
- `heic-to` is LGPL-3.0, loaded unmodified as its own chunk. Legal should
  confirm that is acceptable.
- The letter template still carries «requiere revisión legal». The new
  setting asks for that confirmation explicitly.

## Open

In the order they should be done.

1. **Live webhook test on the deployed site.** Needs the owner signed in:
   create a webhook destination pointed at the in-app test receiver, send
   only the synthetic test event, walk a «CRM simulado» HubSpot destination,
   then disconnect both.
2. **Not yet exercised against the real services:** transcription and Message
   Batches (Anthropic), Voyage AI (no account), and any real HubSpot,
   Dynamics or Odoo account (adapters are tested against recorded responses
   only).
3. **Owner checklist before any real data** (`LPD-0`, guided by
   `scripts/plan2-owner-checklist.sh`):
   - rotate the database password, then update `DATABASE_URL` on the
     orchestrator and in the secrets file;
   - turn on leaked-password protection, and check the Auth Site URL;
   - delete `render-blocks.env` by hand;
   - choose a paid plan (the free tier sleeps, so scheduled jobs and
     integrations wait for traffic, and there are no backups);
   - configure Turnstile and Resend on `qualifier-web`: until then the consent
     link and the rights portal fail closed (`captcha_unavailable`,
     `mail_unavailable`);
   - publish the privacy notice and the staff confidentiality text;
   - approve a retention policy (none exists, so retention has never run on
     real data);
   - legal review (L1–L13).
4. **Known risks.** Nothing monitors the services (`NEG-2`). Prompt-injection
   resistance of the agents against hostile documents has not been tested.
   GitHub Actions results cannot be read from this machine.
