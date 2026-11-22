# Status — verified 2026-11-15

One snapshot of what is true now. Until 2026-11-15 this file was a dated log
of every deploy since 2026-09-06 (1,300 lines). That log is in git history:
`git log -p -- STATUS.md`.

## Headline

**Plans 1–4b are in production, built for a demo.** The product reads and
judges a client's documents, consolidates everything known about the client
into one profile with provenance, enforces El Salvador's data-protection law
(LPDP) in the database, and sends the profile to a CRM. There is no paying
customer and no real applicant data yet; the two tenants hold demo and QA
data.

## Services

| Service | Render id | Deployed commit (`main`) |
| --- | --- | --- |
| `qualifier-web` | `srv-da0nst5bedkc73b76bc0` | `5012156` |
| `qualifier-ai-orchestrator` | `srv-da0n7dlbedkc73b5lg8g` | `5c9fc1f`, embedded worker |
| `qualifier-grading-engine` | `srv-da0n6ak9v7es739oo1eg` | `cc04cbd` |

`db` is at `23ddcb5` and `docs` at `9cdd3d9`. In every repo `develop` equals
`main` equals the umbrella's pin. All three services are on Render's free
plan: they sleep after 15 idle minutes, so warm them before a demo
(RUNBOOK.md).

Last checked 2026-11-15 ~15:40 UTC: the orchestrator booted clean, web serves
the Spanish build and redirects to sign-in, `/health` answers 200, and no
service logged an error.

## Database

| Project | Ref | Ledger rows |
| --- | --- | --- |
| Production | `jskuoazhcgfyetxrmxyi` | 50 |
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

## What each plan added

| Plan | In production since | Summary |
| --- | --- | --- |
| Base product | 2026-09 → 11 | Extraction, consistency and narrator agents; playbook scoring that fails closed; cases with SLA; tenant isolation; audit trail |
| 1. Document types | 2026-11-08 | Editable types, versioned acceptance rules judged by grading-engine with no model call, analyst overrides, test bench |
| 2. LPDP / ARCO-POL | 2026-11-12 | Purposes and consents, `processing_gate()` before every model call, processing state, inventory (RAT), rights requests and portal, erasure, notices, incidents |
| 3. Client data | 2026-11-13 | Facts with source and date, survivorship profile with conflicts, enrichment and employer catalogue, transcription, full-text and semantic search, segments, dashboards, pseudonymized analytics replica |
| 4. CRM export | 2026-11-15 | `integration_payload()`, event outbox, signed webhooks, public API v1, CSV/XLSX CRM templates, propagation of erasures and restrictions |
| 4b. Native connectors | 2026-11-15 | HubSpot, Dynamics 365 and Odoo with wizard and versioned mappings, «CRM simulado», retention deletes the CRM copy |

Design records: [`plans/`](plans/README.md). Integration guide:
`docs/integrations.md`.

## In progress: system coherence, stage 1 (2026-11-21)

This work is on `develop` in `db` and `web`. It is **not on `main`, not
deployed, and its migration is not applied** to either Supabase project. The
goal is to connect the configuration screens, not to add features. A company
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
