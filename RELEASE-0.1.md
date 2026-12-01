# Release 0.1: the first complete beta (2026-12-01)

Every repo carries the annotated tag `release-0.1`, on its `main`. In each
submodule `main` was fast-forwarded to `develop` for it, and this repo pins
those commits.

| Repo | Commit | Since the previous `main` |
| --- | --- | --- |
| `web` | `a13651e` | Plan 5 (intake, letters, history); the account script reads QA's password from a file; the two QA fixes below |
| `ai-orchestrator` | `1fdb65b` | Plan 5 (classification agent, batch join and cut, letter rendering); out-of-credit errors stay retryable |
| `db` | `5d4cf4b` | Plan 5's migration; `config.toml` for the local stack; three test fixes |
| `grading-engine` | `cc04cbd` | — |
| `docs` | `dcaa6d6` | Plan 5's schema notes |
| umbrella | `release-0.1` | `local/` (the Docker stack), the QA run, RUNBOOK, STATUS |

## Where it runs

**Locally, with Docker:** `local\qualifier.ps1 up` (see `local/README.md`).
It is not deployed.
- GitHub suspended the account Render deploys from on 2026-11-29. Nothing
  here is pushed, and Render still runs the older `main` (STATUS.md
  § "Services").
- Back these commits up off this machine: `git bundle`, `local/README.md`
  § "Git sin GitHub".

**Production's database already has this release's schema.** The only
migration in it, Plan 5's, was applied on 2026-11-27. The other `db`
commits are configuration and tests.

When GitHub is back, deploying is the usual promotion: push `main` and the
tags in each repo (RUNBOOK.md § "Promote"). Before that:
- put a working `ANTHROPIC_API_KEY` on the orchestrator in Render. The key
  in `qualifier-secrets.env.txt` was revoked, and it is not known whether
  Render used it;
- check that the account has credit.

## What 0.1 is

AI-assisted underwriting for two demo tenants (`seguros`, `medico`), in
Spanish:
- **Intake.** Staff register a client and an application, and upload
  documents in any common format:
  - each file is normalized to JPEG or PDF in the browser;
  - uploads resume after a cut;
  - a single drop is sorted into documents by a classification agent.
- **Reading and scoring.** An extraction agent reads every document and a
  consistency agent cross-checks it with the form. A per-tenant playbook
  (JSON rules, GoRules) scores the application, and a narrator writes the
  case. An underwriter decides on an explainable case: rule trace, flags and
  narrative.
- **Clients.** Data is consolidated into one profile with provenance, and
  repeated facts are not stored twice.
- **Privacy.** LPDP enforcement in the database: consent gates, data-subject
  rights, retention.
- **Letters and integrations.** Decision letters per company, CRM
  integrations, and a public API.

## How it was checked

| | Result |
| --- | --- |
| Unit and service tests | grading-engine 299, ai-orchestrator 1,416, web 689 |
| Screen tests (Playwright, local harness) | 28 |
| `db` pgTAP, against the local Supabase stack | 3,511 assertions in 49 files |
| Local Docker stack | up from scratch and after a reboot; 7 staff accounts sign in; RLS keeps each tenant to its own rows |
| QA suite 2026-11-26, against the local stack with production's playbooks | 48 of 49 personas, 46 file cases (`qa/2026-11-26-suite/runs/2026-11-30-local/`) |

The QA pass, with real model calls:
- **Personas:**
  - 29 personas match MATRIX on decision, rule trace and rule score;
  - 11 fraud personas were blocked as intended;
  - the consent gate kept every model off V01;
  - Plan 5 cut B01's single PDF into its four documents and scored it as
    MATRIX says.
- **File cases:**
  - every image encoding converts and is read;
  - every refused file is refused with its message.

### Fixed for this release (found by that pass)

- **A multi-page file in a named row kept only its first page** (H05, file
  case 21). The pages now go as one batch, which the service joins into one
  PDF without the model. `web` `a13651e`.
- **«Registrar cliente» stored a DUI whose check digit fails** (F03). It now
  refuses a new or changed number that does not check, as «Nueva solicitud»
  did. `web` `a13651e`.
- **Running out of API credit rejected documents for good.** The 400 is now
  treated like a bad key: retried, and shown in `/health/queue`.
  `ai-orchestrator` `1fdb65b`.
- **Two suite defects that blocked honest personas.** F21's DUI expired
  because its issue date was fixed, and long card values were drawn past the
  card's edge (H06, R05). `qa` `1aa5388`.

## Known issues

- **The extraction agent's `tamper_flags` take more than alterations.** Any
  entry fails `sys_tamper` and blocks scoring until an analyst overrides it.
  - On the QA pass it flagged an honest loan statement after doing the
    amortization arithmetic wrong itself (R09).
  - Expiry (R08, F13) is also caught only this way, because no document type
    sets `acceptance.expiry.must_be_valid`.
  - It fails safe, into manual review. Narrowing it needs model credit to
    re-test.
- **Not detected:** F03's re-typed birth date, and F18's swapped photo.
- **Not yet exercised end to end:**
  - V02 needs its limitation request executed in Privacidad by hand;
  - 20 file cases were uploaded but not read, because the credit ran out
    mid-run;
  - HEIC needs `pillow-heif` to be generated.
- **The «Otro documento» row takes any number of files.** The 20-per-drop
  cap is the intake area's.
- **The local stack's Supabase ports listen on every interface.** Windows
  Firewall blocks them today; `local/README.md` has the setting that closes
  them.
- **Mail and WhatsApp are not configured locally**, so letters and notices
  wait in the outbox.
