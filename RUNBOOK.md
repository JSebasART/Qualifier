# Runbook

Operational procedures. `docs/deployment.md` explains *why* the deployment is
shaped the way it is and is worth reading once; this file is what you run.

Current state and open items: [`STATUS.md`](STATUS.md).

## Identifiers

| Thing | Value |
| --- | --- |
| Render workspace | `tea-cspp9nl6l47c73cu695g` (region `ohio`, free plan) |
| `qualifier-web` | `srv-da0nst5bedkc73b76bc0` — https://qualifier-web.onrender.com |
| `qualifier-grading-engine` | `srv-da0n6ak9v7es739oo1eg` — https://qualifier-grading-engine.onrender.com |
| `qualifier-ai-orchestrator` | `srv-da0n7dlbedkc73b5lg8g` — https://qualifier-ai-orchestrator.onrender.com |
| Supabase project | `jskuoazhcgfyetxrmxyi` (`us-east-1`, free plan) — **production**, and the only one |

Tenants in production: `seguros` (`00000000-0000-0000-0000-000000000001`) and
`medico` (`00000000-0000-0000-0000-000000000011`).

## Branches

Work lands on each repo's `develop`. Render builds `main`. The umbrella pins
`main`. Comparing a pin with `origin/main` says nothing about undeployed work —
compare with `origin/develop` too:

```bash
for r in docs db web grading-engine ai-orchestrator; do git -C "$r" fetch -q origin && echo "$r: $(git -C "$r" rev-list --count origin/main..origin/develop) commits on develop not on main"; done
```

## Secrets

One git-ignored file holds every value: `qualifier-secrets.env.txt` at the
umbrella root. Every value is entered once, and scripts copy it wherever it is
needed.

- **Never paste its contents into a chat**, and don't open it with an agent's
  file tools: some harnesses echo a changed file's contents into the
  conversation. Scripts that read it print key names only.
- Render paste blocks are generated from it into `render-blocks.env.txt`, one
  block per service. Both that name and a renamed `render-blocks.env` are
  git-ignored (`*.env.txt`, `*.env`). Delete the file after use, and regenerate
  it after changing the secrets file.
- `SERVICE_AUTH_TOKEN` must be **byte-identical in all three services**. A
  mismatch fails closed: every `/score` returns 401, every application lands in
  manual review, and it reads like a scoring bug.

### Applying the secrets to Render

In each service: **Environment → Add from .env**, paste its block, then **Save,
rebuild, and deploy**. Order: grading-engine, ai-orchestrator, web.

The blocks leave out `MODEL_*`, `WORKER_MODE`, `LOG_LEVEL` and
`QUEUE_STALL_SECONDS`, which `render.yaml` declares as literal values.

Confirm the token afterwards: `/health/queue` should answer 200 with the file's
token (below), and grading-engine's `/score` should answer an empty body with
400, not 401:

```bash
curl -sS -o /dev/null -w "%{http_code}\n" -X POST -H "Authorization: Bearer $(grep '^SERVICE_AUTH_TOKEN=' qualifier-secrets.env.txt | cut -d= -f2 | tr -d '\r ')" -H "Content-Type: application/json" -d '{}' https://qualifier-grading-engine.onrender.com/score
```

## Health checks

Liveness, no credentials needed — this is what Render probes:

```bash
curl -sS https://qualifier-grading-engine.onrender.com/health
```

```bash
curl -sS https://qualifier-ai-orchestrator.onrender.com/health
```

Whether the **queue consumer** is alive, which the checks above cannot answer —
the API is fine whether or not anything is consuming:

```bash
curl -sS -H "Authorization: Bearer $(grep '^SERVICE_AUTH_TOKEN=' qualifier-secrets.env.txt | cut -d= -f2 | tr -d '\r ')" https://qualifier-ai-orchestrator.onrender.com/health/queue
```

It returns `200` with `"status":"ok"`, or **`503` with `"status":"stalled"`**
once a job has sat unclaimed longer than `QUEUE_STALL_SECONDS`, or **`503` with
`"status":"failing"`** when a queue's recent attempts all failed. That last one
is what an invalid `ANTHROPIC_API_KEY` looks like: the worker claims every job
and every job throws, and before 2026-10-17 this endpoint still said `ok`. Read
each queue's `last_error` for the cause (`authentication_error` means the key).
It answers `401` if the token is not the one Render holds.

Read **`oldest_ready_seconds`**, not `ready`. A busy worker has a deep queue and
a tiny age; a dead worker has an age that only climbs. `dead_letter` counts jobs
that exhausted all five retries and need a human.

On the free plan the first call after 15 idle minutes pays roughly a minute of
cold start. A slow first response is not necessarily a fault.

When the orchestrator does not answer at all, read its logs in the Render
dashboard: it exits at boot, before listening, when it cannot reach Postgres. A
healthy boot logs `worker running in-process (WORKER_MODE=embedded)`. Render's
own probe of `HEAD /` gets a 401 and logs "rejected unauthenticated request";
that is expected.

To tell which `web` build is live, look for UI text — the Spanish sign-in says
"Iniciar sesión". Since the 2026-12-11 build that text is rendered in the
browser: the served HTML has «Verificando tu sesión…», and its title is
"Tramiq". `<html lang>` is `en` in every build, so it proves nothing. Render's
deploy list names the commit.

## Promote develop to main

**GitHub access.** The repos live under `JSebasART`. Since 2026-12-11 every
remote is `git@github-qualifier:JSebasART/<repo>.git`, an SSH alias for the key
`~/.ssh/id_ed25519_qualifier`. The default `github.com` key belongs to the
fork's account, which cannot see these repos and answers "Repository not
found". A fresh clone takes `.gitmodules`' `git@github.com:` URLs, so repoint
each remote first:
`git -C <repo> remote set-url origin git@github-qualifier:JSebasART/<repo>.git`.
(Pushes were blocked from 2026-11-29 to 2026-12-11, while the account was
suspended.)

This deploys: Render rebuilds each service on a push to `main`. Pushes run in
deploy order — `docs` and `db` deploy nothing, then grading-engine, the
orchestrator and web.

```bash
for r in docs db grading-engine ai-orchestrator web; do git -C "$r" fetch origin && git -C "$r" checkout main && git -C "$r" merge --ff-only origin/develop && git -C "$r" push origin main || break; done
```

`--ff-only` refuses rather than creates a merge commit if `main` has diverged.
Then record the new pins:

```bash
git add docs db grading-engine ai-orchestrator web && git commit -m "Bump pins: promote develop to main"
```

Before promoting, check two things: whether `develop` adds a migration that
production does not have yet, and whether it reads an environment variable
Render lacks.

## Environment variables

**grading-engine** — `SERVICE_AUTH_TOKEN`, `LOG_LEVEL`. Stateless: it receives
the playbook in the request body. Never give it a connection string.

**ai-orchestrator** — `ANTHROPIC_API_KEY`, `DATABASE_URL`, `SUPABASE_URL`,
`SUPABASE_SERVICE_ROLE_KEY`, `SERVICE_AUTH_TOKEN`, `GRADING_ENGINE_URL`,
`WORKER_MODE`, `MODEL_DEFAULT`, `MODEL_ESCALATION`, `LOG_LEVEL`,
`QUEUE_STALL_SECONDS`. The service-role key bypasses RLS by design, and must
never reach a browser.

**web** — `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`,
`SUPABASE_SERVICE_ROLE_KEY`, `SERVICE_AUTH_TOKEN`, `AI_ORCHESTRATOR_URL`,
`GRADING_ENGINE_URL`.

### Rules that are not style preferences

**`DATABASE_URL` must be Supabase's session pooler.** Exactly one of the three
connection strings works on Render, and the two obvious choices both fail:

| Connection | Why not |
| --- | --- |
| Direct — `db.<ref>.supabase.co:5432` | IPv6-only, and Render has no IPv6 egress. Fails at boot with `ENETUNREACH`, naming no service and no variable. |
| Transaction pooler — `:6543` | Reachable, but breaks pg-boss. Worse than failing: it starts fine and jobs are simply never picked up. |
| **Session pooler — `:5432` on `pooler.supabase.com`** | **The one that works.** |

```text
postgresql://postgres.<project-ref>:<password>@aws-<region>.pooler.supabase.com:5432/postgres
```

Copy it from **Connect → Session pooler** rather than assembling it. The
username is `postgres.<project-ref>`, not `postgres`. A password containing
`@`, `:`, `/` or `#` must be URL-encoded inside the string, or authentication
fails with an error that looks like a wrong password.

**`NEXT_PUBLIC_*` are build-time.** Next inlines them into the browser bundle,
so they are `ARG`s in `web/Dockerfile`. Changing one needs **Manual Deploy →
Clear build cache & deploy**, not a restart. Get it wrong and the deploy reports
success while the browser calls the old host, with no server-side error.

**Never put `sync: false` in a Render `envVarGroup`.** Render ignores such
variables silently. Secrets go directly on the service's own `envVars`.

**Literal `value:` entries in `render.yaml` can be re-applied** on a blueprint
sync, undoing a dashboard edit to the same key. Change model settings in the
blueprint, not only in the dashboard.

## Supabase paused

A free project pauses after about a week without activity. That is what took the
system down between 2026-08-18 and 2026-09-10. The symptoms point elsewhere:

- the orchestrator crash-loops with `tenant/user postgres.<ref> not found`;
- `<ref>.supabase.co` stops resolving;
- the web app loads and nobody can sign in.

Fix: Supabase dashboard → the project → **Restore**. Data is kept. Then check
the orchestrator reconnects on its own, and restart it from Render if not.

## Staff accounts

Production already has all of them: a superadmin, and a tenant admin, agent and
underwriter in each tenant. There is no self-serve signup. New staff are created
in-app at `/register` by a `tenant_admin` or `superadmin`.

Bootstrap scripts in `web/scripts/`:

- `create-test-accounts.mjs` prompts for each password with echo off, and skips
  accounts that already exist. Prefer it; see its header for usage.
- `create-underwriter.mjs` takes the password as an argument, so it lands in
  shell history and the process table.

## Verify end to end

The real exit criterion, which no health check proves. Sign in, register an
application, upload a document, and watch a job move through:

1. `/health/queue` shows `ready: 1`, then returns to `0` within seconds.
2. The orchestrator's logs show `worker: extracting document`.
3. A scored case appears in `/cases`, with a Spanish narrative.

If `ready` climbs and never falls, nothing is consuming the queue.

## Integrations

CRM export (Plan 4). Concepts and formats: `docs/integrations.md`. Nothing is
sent until a tenant admin activates a destination. All SQL below runs through
the Supabase connector as the service role (never a secrets-file script).

**Is it alive?** `/health/queue` (bearer header, see Health checks) has an
informational `integrations` block, or call the database directly:

```sql
select integration_health();
-- destinations_active, destinations_error[{tenant_name,name,status_reason}],
-- due, oldest_due_seconds, dead_24h, events_undispatched
```

Read `oldest_due_seconds` like `oldest_ready_seconds`: it climbing means nothing
is delivering (service asleep, `INTEGRATIONS_DISABLED` set, or a destination
failing). `events_undispatched` climbing means the dispatch job is not running.
The watchdog also reports destinations in `error`, propagations due within a
business day or overdue, and a backlog older than 30 minutes.

**Look at the outbox and deliveries.**

```sql
-- Pending events (ids and codes only)
select id, kind, entity, occurred_at from integration_events where dispatched_at is null order by id limit 20;
-- Live deliveries per destination and state
select d.name, x.status, x.action, count(*), min(x.next_attempt_at)
  from integration_deliveries x join integration_destinations d on d.id = x.destination_id
 group by 1, 2, 3 order by 1, 2;
-- Recent attempts: outcome, HTTP status, error code (never a response body)
select attempted_at, event_type, entity, outcome, http_status, error
  from integration_delivery_attempts where destination_id = '<destination id>'
 order by attempted_at desc limit 20;
```

**Resend or retry.** In the destination page: «Reintentar» on a `failed` or
`dead` delivery, «Reenviar» on a delivered one (forces a send even if the
content is unchanged), «Enviar ahora» to wake the orchestrator, «Sincronizar
ahora» on a client or application. Then, if the service was asleep, wait for it
or press «Enviar ahora» (`POST /api/integrations/kick`). `integration_retry_delivery`
and `integration_resend_delivery` need a tenant admin session; do not hand-edit
`integration_deliveries`.

**Pause a destination.** «Pausar» on the destination page
(`integration_set_status(id, 'paused')`). Upserts wait; **deletions and
restrictions still go out**, because a privacy obligation does not wait.
«Reanudar» sets it back to `active`. A destination in `error` (`auth_failed`,
`endpoint_gone`, `url_not_allowed`) is re-enabled with «Reanudar» after the
cause is fixed; that clears the reason and the failure counter. Emergency stop
for everything: set `INTEGRATIONS_DISABLED=1` on the orchestrator.

**Rotate a secret.** «Rotar secreto» (`integration_rotate_secret`): the new
`whsec_` secret is shown once; the previous one stays valid 24 hours, and while
both are valid every message carries two signatures. The receiver switches at
its leisure inside the window. The secret cannot be read back; if it is lost,
rotate again. API keys cannot be rotated in place: create a new one and revoke
the old.

**What `dead` means.** A delivery gave up: a validation answer (400, 404, 405,
413, 415, 422, any 3xx, other 4xx), a blocked URL, or 24 hours of failed
retries. Open its attempt log for the HTTP status and error code. Fix the
receiver (or the URL), then «Reintentar». `dead` rows that are `delete` or
`restrict` keep an open propagation with a due date that the watchdog watches.
`skipped` is not a failure: the builder refused the subject (limited, no
commercial basis, no international consent) or the content was unchanged.

**Demo with the test receiver** (tenant `seguros`, deployed site; warm web and
the orchestrator first, sign in as a tenant admin with MFA):

1. Configuración > Integraciones: show the catalog and a recipe.
2. «Webhook»: name, country SV, tick the data-processing declaration.
3. «Qué enviar» and «Datos»: show «Salud — IMC» disabled («Dato sensible: no sale
   de Tramiq»).
4. «Conexión»: tick «Usar el receptor de prueba de Tramiq», «Generar secreto de
   firma» (copy once).
5. «Probar»: within seconds «Entregado, HTTP 200»; the receiver panel shows
   «Firma válida» and the masked synthetic client.
6. «Activar» with «Enviar también los clientes existentes que cumplan».
7. Open a client: «Sincronizado con …». Set a client to «Tratamiento limitado»
   from Privacidad: «Enviar ahora», the log shows a `person.restricted` delivery.
8. Approve an application, «Enviar ahora»: `application.decided` in the log.
9. Execute an erasure DSR for a synced client, «Enviar ahora»: a `delete`
   delivery, and the request shows the propagation completed.
10. «Rotar secreto», then «Enviar prueba» still verifies.
11. «API REST» wizard: key shown once; `curl -H "Authorization: Bearer tq_live_…"
    <origin>/api/v1/persons?limit=5`; open `/api/v1/openapi.json`.
12. «Exportación de archivos» (HubSpot, XLSX): Clientes > «Exportar para CRM».

The receiver URL embeds the web origin; if the origin changes, edit the
destination.

### Native CRM connectors (Plan 4b)

HubSpot, Dynamics 365 and Odoo destinations. Concepts: `docs/integrations.md`
§ "Native CRM connectors (Plan 4b)". The CRMs are called only by the
orchestrator; the queue `integration.connector_ops` runs wizard operations that
web's call never claimed (a cold start), so a `pending` op that is a minute old
is picked up by itself.

**Demo with «CRM simulado»** (no CRM account needed; tenant `seguros`, services
warm, signed in as a tenant admin with MFA):

1. Configuración > Integraciones > «HubSpot» > «Conectar». Name, country SV, tick
   the data-processing declaration, and tick **«Modo de demostración: usar un
   CRM simulado»** *before* anything else: the mode cannot change once the
   destination leaves draft.
2. «Conexión»: paste any token that matches the format (`pat-na1-` plus 20 or
   more letters, digits or dashes; for Odoo an API key of 20+ characters; for
   Dynamics a client secret of 16+). «Guardar credenciales» then shows only
   «Configurado · termina en ••••xxxx». «Verificar conexión»: every permission
   ticked. A second destination whose credential **ends in `-limited`** shows
   «Faltan permisos» for writing deals, opportunities or leads.
3. «Mapeo»: «Crear propiedades en el CRM» (created, then existing), the editor
   opens with the suggested mapping; map a source outside the scope to show the
   inline error; «Publicar versión 1». Dynamics shows the alternate key
   «en creación» until «Actualizar campos» finds it Active.
4. «Probar», «Activar» with «Enviar también los clientes existentes que
   cumplan», then «Enviar ahora». A decided application produces a deal, its
   association and a note. The destination page's «Registros en el CRM
   simulado» lists them, masked.
5. Edit the mapping, «Publicar versión 2»: the log shows «Mapeo v2» and the
   links are re-sent.
6. An erasure DSR for a synced client: the propagation reads «Eliminado en
   «<name>» (HubSpot, HTTP 204, id sbx-…)».

The simulated CRM keeps its records in the orchestrator's memory: they vanish on
a restart or a free-tier sleep (up to 500 per destination, 50 destinations), and
the next send recreates them. A simulated destination writes **no**
`data_transfers` row, by design. Do not use it to claim a real CRM works: the
real APIs are covered only by recorded contract fixtures until a live smoke
test runs against a developer account.

**Reconnect a paused destination (`reverify_required`).** The destination
stopped sending because its credentials were replaced or its connection (Odoo
`url`, `database`, `login`; Dynamics `org_url`, tenant, client; or the sandbox
mode) changed after it was verified. Nothing is lost: upserts wait, and
deletions and restrictions still go out while credentials exist.

1. Open the destination page. If the secret was dropped (a changed Odoo or
   Dynamics target), the panel asks for the credentials again: enter them
   with «Reemplazar credenciales».
2. «Verificar de nuevo». It must finish `ok`; `missing_permissions` lists what
   to grant in the CRM, `failed` carries a code (below).
3. If the sandbox mode changed or the describe says it is out of date,
   «Actualizar campos del CRM» and publish the mapping again; a stale describe
   validates nothing, and a mode switch archives the published mapping.
4. «Reanudar». The database refuses with `not_ready` and the list of what is
   missing (`credentials`, `verify`, `mapping`) if a step was skipped. A verify
   that was already running when something changed is ignored by design:
   verify again.

**Read a connector-op failure.** A failed verify, describe or provision shows
its code on the destination page; the same is in the table (never a response
body, a URL or a credential):

```sql
select requested_at, op, status, error, finished_at - started_at as took
  from integration_connector_ops
 where destination_id = '<destination id>' order by requested_at desc limit 10;
```

| `error` | Meaning and next step |
| --- | --- |
| `no_credentials` | No secret, or Vault could not return it. Enter the credentials again. |
| `timeout` | The 40 s budget ran out (the CRM is slow or the service was waking). Try again. |
| `expired` | The nightly job closed an op nobody finished in 10 minutes (the service was down). Ask again. |
| `claim_lost` (logs) | Another run took or finished the op. Harmless. |
| `auth_failed`, `aadsts_<n>` | The CRM refused the credential. For Dynamics, `aadsts_7000215` is a wrong or **expired client secret** (Entra secrets expire; check the expiry date in the app registration), `aadsts_700016` an unknown client id, `aadsts_90002` an unknown tenant. |
| `permission_missing` | The credential works but lacks a scope, privilege or group. The verify result lists which. |
| `email_conflict` | HubSpot: the e-mail belongs to a contact with a different Tramiq id. Resolve it in the CRM. |
| `person_not_synced` | Not a failure: the application waits (`deferred`) for its person. |
| `row_deadline` | A call outlived its per-row deadline (45 s before the 5-minute lease). It retries by itself. |
| `ssrf:<reason>` (outcome `blocked`) | The host resolved to a non-public address or is not allowed (a Dynamics `org_url` must be `https://<org>.crm[N].dynamics.com`). |
| `provision` with `pending` | Dataverse is still building the alternate key. Wait and «Actualizar campos». |

Delivery attempts of a native destination use the same codes in
`integration_delivery_attempts.error`, with the HTTP status. `rate_limited`
means the CRM's own limit (HubSpot 100 requests per 10 s on a free private app,
Dataverse's service protection); the orchestrator already holds back that
destination for the rest of the run and its limiter spaces the next ones.

**Retention and manual tasks.** A retention anonymization queues a `delete`
(`motivo «Conservación»`) at every native destination holding the application,
and a row under «Pendientes manuales» at every API or file destination, due on
the tenant's propagation deadline. Work those tasks, then «Marcar como hecho»
with evidence (5–500 characters). The watchdog reports the ones overdue.

**HubSpot contact adopted by e-mail.** If a DSR shows «Desvinculado y vaciado
(contacto preexistente, no eliminado)», that is correct, not a failure: Tramiq
blanked its own fields on a contact that existed before and kept the contact.

## Apply a migration

Render deploys code; nothing applies migrations for you. Production's ledger
records them under apply-time versions, so its names will not match the files —
compare content, not names.

**Never `supabase db push` against production** (the ledger keys migrations by apply time, so a push would re-run them all):
the ledger's versions match none of the filenames, so a push would replay
everything from `init_schema`. Apply through the Supabase connector instead,
one migration per `apply_migration` call. The 2026-10-29 apply of five
migrations used this sequence:

1. **Baseline.** Read-only: compare production with a local database built from
   the files up to the last applied migration. Compare definitions and per-role
   privileges (`has_*_privilege`), not the raw grant strings: Postgres 17
   writes those differently.
2. **Rehearse.** Run every pending migration in one `execute_sql` call, followed
   by checks and a final `raise exception`. A multi-statement query runs as
   one implicit transaction, so the raise rolls everything back. Check this
   once first with a throwaway `create table` followed by a raise. Useful
   checks:
   - no `SECURITY DEFINER` function executable by `anon`;
   - the views `main`'s web reads keep their columns;
   - a staff write as the current `web` performs it, under
     `set local role authenticated` and `request.jwt.claims`.
3. **Apply,** in order, one `apply_migration` each. When the SQL is long, wrap
   it in a `do` block that checks its `md5()` against the file before
   `execute`-ing it. A copy that differs by one byte then refuses to run.
4. **Verify** with the same comparison as step 1, against a database built from
   all the files, then look at the security advisor.

**A migration that changes who may write what has to go out before the `web`
build that depends on it.** `20260911000000` is the example: it creates
`decide_case()` and its siblings, which the case screen now calls, and it
revokes the direct writes the old screen used. Migration first, then promote —
in the other order, every decision fails.

Before applying one that adds a constraint, check production satisfies it
already. A read-only query beats an apply-and-see: a failed migration on a
project with no dev environment (`BLK-4`) is a bad afternoon.

## Rebuild the database from zero

For a new dev or demo project (`BLK-4`), or disaster recovery.

1. Create the project and note its ref.
2. Apply the migrations:

   ```bash
   cd db && npx supabase link --project-ref <new-project-ref> && npm run db:push
   ```

3. Seed. `db:push` does not seed. Run `db/supabase/seed.sql` through the SQL
   editor, or with `psql` against the session pooler. It is re-runnable: it
   deletes the tenants' contents before inserting, never the tenant rows, since
   deleting those would cascade to the staff profiles.
4. Verify with `cd db && npm run db:test`.
5. Create staff accounts with `create-test-accounts.mjs`.

## Local development

**The whole product, in Docker (since 2026-11-29): `local/`.** Use this
first. It was the only way to run current code while GitHub was suspended
(2026-11-29 to 2026-12-11), and it is still the way to run it without
touching production. Steps are in [`local/README.md`](local/README.md):

1. install WSL 2 and Docker Desktop;
2. copy `local/env.example` to `local/.env` and add `ANTHROPIC_API_KEY`;
3. run `.\local\qualifier.ps1 up`, then `.\local\qualifier.ps1 accounts`.
   `accounts` takes QA's `TEST_ACCOUNTS_PASSWORD` from the workspace `.env`
   and asks only when that variable is missing.
4. `.\local\qualifier.ps1 test` runs the pgTAP suite against the local
   database; every file rolls back.

How it fits together:
- **Supabase** is the CLI's own stack (`npx supabase@2.122.1 start` in
  `db/`). It applies every migration and `seed.sql`, with Postgres 17 as in
  production. Realtime, Edge Functions and Analytics are off in
  `db/supabase/config.toml`: nothing uses them, and Analytics needs Docker's
  daemon over TCP on Windows.
- **The three services** are in `local/docker-compose.yml`, built from their
  own Dockerfiles and joined to the CLI's network `supabase_network_qualifier`.
  The orchestrator talks to `supabase_db_qualifier:5432` and
  `supabase_kong_qualifier:8000` directly.
- **web's bundle** inlines `http://127.0.0.1:54321`, the address the browser
  uses. `local/web-start.mjs` forwards that same address inside the web
  container to the gateway, so server code and the browser share one origin
  (signed Storage URLs, CSP).
- **`qualifier.ps1`** reads the keys from `supabase status -o env` into
  `local/.env.generated` (git-ignored). It generates `SERVICE_AUTH_TOKEN` once
  and keeps it.
- **Turnstile** uses Cloudflare's published always-pass test keys, so the
  consent page works locally. Mail stays off unless `MAIL_API_KEY` is set.
- **Never point this orchestrator at production.** It consumes whatever
  queue its database holds.

- **Supabase's ports (54321–54324) listen on every interface**, the database
  included, with its default `postgres` password. Windows Firewall blocks
  them on a Public network with no Docker rule. `local/README.md` gives the
  Docker Engine `"ip": "127.0.0.1"` setting that would close them; it has not
  been tried.

Verified 2026-11-29/30 (STATUS.md § "GitHub suspended"):
- `up` exits 0: in about 6 minutes the first time, 70 seconds after a
  reboot;
- the 7 accounts sign in;
- the pgTAP suite passes;
- QA persona L01 was read and scored end to end with a real model;
- Plan 5's classifier cut persona B01's single PDF into its four documents.

**Without the stack.** The CLI alone: `cd db && npm run db:start`. To only
look at `web`, without Docker: `cd web && npm run e2e:harness`
(§ "Screen tests"). It runs the real schema in memory, with sign-in by role
and no AI.

## Tests

```bash
cd grading-engine && npm test
```

```bash
cd ai-orchestrator && npm test
```

```bash
cd db && npm run db:test
```

```bash
cd web && npm test
```

As of 2026-12-01, release 0.1 (`release-0.1` in every repo):

| Repo | Tests |
| --- | --- |
| grading-engine | 299 |
| ai-orchestrator | 1,416 |
| `web` | 689 unit tests, 28 screen tests |
| `db` | 3,511 pgTAP assertions in 49 files (`local\qualifier.ps1 test`, against the local Supabase stack) |

`db`'s suites cover:
- read isolation and write authorization;
- publishing;
- staff management, sign-ins and client audit;
- list views and the anonymous surface;
- intake inserts;
- the dormant self-service intake functions (removed from the product 2026-11-11, still tested), its channels, and automatic approval.

CI runs them on Postgres 17, production's version. `db:test` needs the local
Supabase stack (Docker); without it, replay CI's own steps on a plain Postgres
(`db/.github/workflows/ci.yml`).

`web`'s unit tests cover its libraries and route helpers, not its screens. Its
production build is still the check that runs everywhere:

```bash
cd web && npm run typecheck && npm run lint && npm run build
```

### Screen tests (`web/e2e`, since 2026-11-22)

Playwright drives the real `web` in Chromium against the local harness
(`web/e2e/harness`, README there): every `db` migration, the seed and RLS in an
in-memory PGlite, a Supabase stand-in on `127.0.0.1:54399`, `next dev` on
`localhost:3100`, and an egress guard that refuses any connection beyond
loopback. Nothing reaches production or any other host. It needs the `db`
repo beside `web`, so it runs from this workspace only, not in `web`'s CI.

```bash
cd web && npm run e2e
```

Playwright starts the harness when nothing listens on 3100, and reuses one
started by hand (`npm run e2e:harness`, stopped with `npm run e2e:stop`). Every
run first rebuilds the database (`GET /__reset`). 28 tests, about 100 s:

| Spec | What it proves |
| --- | --- |
| `demo-flow` | The demo below, start to end, as the executive and the analyst of `seguros`. |
| `roles` | Each role's menu holds exactly what it uses. «Sin acceso» answers in place on five screens. The executive never sees decision controls. |
| `setup` | An empty company reaches «Lista para puntuar» by following its checklist's own links. |
| `privacy` | The seven privacy tabs by role. Each retired tab's content is in its new home, and its old address redirects there. Saving one part of the privacy settings leaves the others alone. |
| `intake` | Plan 5's single intake area: a drop is uploaded, sorted (simulated) and listed, and the HEIC decoder's Worker may start under the CSP; an upload cut off by the network is retried and offered again after a reload; letters are turned on only after the legal review. |
| `beta-0.1` | «Registrar cliente» refuses a DUI whose check digit fails and takes a valid one (QA 2026-11-30, persona F03). |

The orchestrator is not run. The harness simulates its result when an
application is submitted (`HARNESS_SIMULATE_SCORING=1`, the default): it
applies `processing_gate()` first and then writes what `processApplication()`
writes. That is the documents read, a score, `manual_review`, one open case
and the audit entries. Every piece is labelled: tier «Simulado», a narrative
that begins «PUNTAJE SIMULADO», and `simulated: true`. Extraction, rules,
narrative, rescoring and the playbook test are therefore not covered here.
The real-AI version of the demo covers them.

## Before a demo

1. Confirm the Supabase project is not paused.
2. Warm all three services. `web` is the one a visitor experiences.
3. Keep `/health/queue` open in a tab while it runs.
4. Have one processed application ready to fall back to, and use the retry
   button rather than restarting the demo.
5. For a high-stakes presentation, move the services to `starter` for the month.
6. Never use a real person's data, even if the prospect offers it.

## Demo

One script, cliente → solicitud → decisión → carta, in two versions: the
deployed site with the real pipeline, and the local harness without AI. The
second is `web/e2e/tests/demo-flow.spec.ts` step by step, so it is re-run on
every `npm run e2e`. It last passed on 2026-11-22.

Use invented people only. A valid DUI has a check digit: weights 9 to 2 over
the eight digits, sum modulo 10, then `(10 - r) % 10`, as in `01234567-8`.

### On the deployed site (real AI, about 12 minutes)

Run it in `seguros`, with an executive and an analyst of `seguros` (§ "Staff
accounts") signed in in two browser profiles.

**Consent first.** Production enforces consent in both tenants (STATUS.md §
"Database"). An application is analysed by AI only if its client consented to
`ai_processing` and `international_processing`. Without that consent it lands
in manual review without analysis (Plan 2, `processing_gate()`). Before the
demo:
- An administrator checks that Privacidad → Aviso shows a published version.
  Without one, no consent link can be sent.
- During the demo, step 1b collects the consent. Use an e-mail address you
  control.

The local harness differs here: its `seguros` does not enforce consent.

| # | Who | Where | What to show |
| --- | --- | --- | --- |
| 1 | Executive | Inicio → «Registrar cliente» | Name, DUI and birth date. If the DUI already belongs to a client, the form says so before creating a duplicate. |
| 1b | Executive, then the client | Client → «Enviar consentimiento» | The link arrives by e-mail. The client authorises the analysis and the processing abroad, and the client's page then shows them «Otorgado». |
| 2 | Executive | Client → «Nueva solicitud» | «Seguro de Vida — Plan Estándar». The form comes from the product. Fill the monthly income and the sum insured. |
| 3 | Executive | Same form | Upload a DUI and a proof of income on their rows. «Enviar a puntuación» stays disabled until both are attached. |
| 4 | Executive | Application, «Dónde está la solicitud» | Documents are read, then scored. Explain the playbook while it waits: the wait is part of the script. |
| 5 | Analyst | Casos → the case → «Tomarlo» | Narrative, flags, rule trace and documents with what was read. Explainable, not a number. |
| 6 | Analyst | Decision panel → note → «Pedir más información» | The case moves to «Esperando al cliente» and its deadline pauses. |
| 7 | Executive | Inicio, «Te toca» → «Pedido del analista» | The request on the application. Write the client's answer and click «Listo, avisar al analista». |
| 8 | Analyst | Inicio, «Te toca» → «Respuesta recibida» | The answer is in the comments. Choose «Aprobar», a reason, then confirm. |
| 9 | Analyst | «Decisión registrada» → «Carta de decisión» | Print or save it as a PDF. Then show the history: who decided what, and when. |
| 10 | Executive | The application | All six steps are done or in progress, and the letter is ready to print. |

Optional, after step 5, from the product's page: change a rule, publish a
version and use «Volver a puntuar». This is the product's thesis in one move.
Once a product has scored applications, a draft is published by a second
administrator who reviews it; before that, the starter can publish at once.

**Plan B.**
- **A service is asleep.** Warm the three services before starting (§ "Before
  a demo").
- **No score after about two minutes.** «Dónde está» says so. Use «Volver a
  puntuar», and meanwhile open an already processed application.
- **A document cannot be read.** Use «Reintentar» on its row.

### On the local harness (no AI)

```bash
cd web && npm run e2e:harness
```

Sign in without a password at http://localhost:54399/__login. Use
`?role=agent&tenant=seguros` (Pablo, executive) and
`?role=underwriter&tenant=seguros` (Rosa, analyst), one per browser profile
because the session cookie belongs to `localhost`. Then follow the same ten
steps, without 1b.

At step 4 the score appears as soon as the application is sent: 70,
«Simulado», with the narrative «PUNTAJE SIMULADO…». The documents show
«Lectura simulada». Nothing at step 5 comes from a model, and the case
assistant answers with a canned sentence.

`npm run e2e -- demo-flow` runs those ten steps unattended in about
10 seconds against a fresh database.

The older script, with the sales notes behind each beat, is
`docs/mvp-execution-plan.md` § "Guion sugerido".
