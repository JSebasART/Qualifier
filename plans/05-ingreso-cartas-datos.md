# Plan 5 — one intake area, letter rules, fewer repeated facts

Requested by the owner on 2026-11-24 as six changes. Built the same day on
`develop` in `db`, `ai-orchestrator` and `web`. Not deployed, and migration
`20261124000100_document_intake_letters_field_rules` is not applied anywhere.

The owner decided four things before the work began:

- interrupted uploads may wait in the browser, with limits;
- a sorted batch goes straight to reading, and the type can be corrected
  afterwards;
- the original of a cut or joined file is not kept;
- the normalized format is JPEG for one picture and PDF for several pages.

| # | Request | Where it landed |
| --- | --- | --- |
| 1 | Documents of several images; split combined PDFs; one intake area that classifies | § A |
| 2 | Upload progress; resume after an interruption | § A.3 |
| 3 | Open every file; normalize to one optimized format | § A.2 |
| 4 | A visual cue on the selected decision | § D |
| 5 | Per-company settings for sending decision letters | § B |
| 6 | Fewer repeated facts; «Historial» only when there is one | § C |

## A. Documents arrive as a batch the service sorts

### A.1 The model: one document, one object

A document stays one `documents` row and one Storage object. A DUI
photographed front and back becomes one PDF of two pages. A PDF holding three
documents becomes three PDFs.

The alternative was a page table under each document. It was rejected: every
path that removes files reads `documents.storage_path` and nothing else. That
includes ARCO erasure, retention, the admin deletions, reuse and the
discard route. A second table would have had to join all of them, through the
Plan 2/3/4 wrapper chain.

The flow:

1. **web** normalizes each dropped file (§ A.2). It uploads each one as a row
   in `classifying`, with `doc_type` set to the catch-all (`other`) and the
   batch id in `intake_batch_id`. It then asks
   `POST /api/applications/[id]/classify`.
2. **ai-orchestrator**, job `document.classify`
   (`src/documents/classify.ts`):
   1. reads the batch and asks `processing_gate()` first;
   2. sends every file in one call to the classification agent
      (`src/agents/classification-agent.ts`). The agent groups pages into
      documents and types each one from the company's own catalogue;
   3. checks the answer (`src/documents/batch-plan.ts`);
   4. cuts and joins with `pdf-lib` (`src/documents/assemble.ts`);
   5. calls `materialize_document_batch()`, which swaps the batch rows for the
      real documents in one transaction;
   6. queues extraction for each resulting document.
3. **A type chosen at upload** files every file under it, joined into one
   document, with no model call (`manualPlan`). One typed file is an ordinary
   upload, as before.

Rules the checks enforce (batch-plan.ts):

- An index the model invents is dropped. A type the company lacks, or one
  under 0.5 confidence, goes to the catch-all with the guess in the note.
- Pages nobody claimed become catch-all documents, so nothing uploaded
  disappears.
- A page may belong to two documents (a DUI and a NIT card scanned together).
- A file pdf-lib cannot open (encrypted, damaged, GIF, WebP) is never cut. It
  is used whole, once.

Failure paths all end with each file as a catch-all document a person can
retype:

- the spending cap;
- a 400/413/422 from the model;
- retries exhausted (the dead-letter handler, `kind: "batch"`).

A batch the privacy gate holds back waits instead. The pipeline sweep asks
again after 10 minutes, and a person can type each file by hand, which calls
`take_out_of_batch()`. The retype route does that for a file still in
`classifying`.

Database (§ A of the migration):

- `documents.intake_batch_id`, `origin`, `classification`, each with a shape
  check.
- `classifying` requires a batch.
- The insert policy admits a batch file and nothing else new.
- The trigger `documents_origin_guard`:
  - drops a browser's classification, as the content hash already is;
  - clears origin and classification when erasure marks `validation.erased`.
    File names are often the client's own, and this covers every erasure path
    without touching the Plan 2 wrapper chain.
- `materialize_document_batch()` is service-only. It refuses:
  - a batch that changed since the service read it (`40001`, retried);
  - a path outside the new document's own folder;
  - a type the company does not have.
- The bucket limit goes from 5 MB to 20 MB, for scanned PDFs. Normalized
  pictures stay under 4.5 MB.

### A.2 One format

`web/src/lib/normalize-file.ts`, in the browser, before anything leaves it:

- **A picture** becomes one JPEG: orientation applied, at most 2400 px on its
  longest side, quality 0.85, white under transparency, under 4.5 MB (the
  model reads images up to 5 MB). Formats:
  - JPEG, PNG, GIF, WebP, BMP and AVIF are decoded by the browser;
  - HEIC/HEIF by `heic-to` 1.6.7 (libheif), loaded only for such a file;
  - TIFF by `utif` 3.1.0, one JPEG per page.
- **A PDF** is kept byte for byte, up to 20 MB.
- **The stored name** is `documento.jpg` or `documento.pdf`. A file's name is
  often the client's name, and it used to sit in the object path for the
  file's whole life.
- **The original** is not kept. `origin` records its name, type, size and
  SHA-256. That SHA-256 is the browser's account only. The fraud linker keeps
  using `content_sha256`, which only the service writes.

The decoder runs libheif in a Worker built from a `blob:` URL, so the CSP
gains `worker-src 'self' blob:` (`web/src/lib/csp.ts`). Without it the worker
is blocked and no HEIC photo opens; a screen test proves both ways.

To check: `heic-to` is LGPL-3.0, loaded unmodified as its own chunk. Legal
should confirm that is acceptable.

### A.3 Progress and resuming

- **Progress**: a bar per file and one for the whole drop. Each file shows its
  phase: preparing, waiting, a percentage, done or failed.
- **Resuming**: a browser cannot remember where a file was on disk, so it
  keeps the normalized file itself. `web/src/lib/upload-queue.ts` stores it in
  IndexedDB, keyed by user and application. Approved by the owner with these
  limits:
  - an entry is deleted when its row lands, on «Descartar», and on every
    sign-out;
  - nothing lives more than 24 h.
- **Safe to repeat**: the document id and path are fixed when the file is
  queued. A repeated attempt reads Storage's «already exists» and the
  insert's duplicate key as success.
- **Recovering**:
  - a failed connection is retried when the browser comes back online, or with
    «Reintentar»;
  - reopening the application offers «Reanudar».

Not done: byte-level resume within one file (TUS). Normalized pictures are a
few hundred KB, so a whole-file retry is cheap. Only a 20 MB PDF would gain
from it.

## B. Decision letters: the company's rules

`tenant_letter_settings`, written only through `save_letter_settings()` by the
company's administrator or a superadmin. Any staff member of the company can
read it. The settings:

- **Mode**: `off`, `manual` («Enviar carta» on the letter page) or
  `automatic` (queued by a trigger on `case_decisions`, in the decision's
  transaction; a letter problem is audited and never undoes the decision).
- **Outcomes sent**: approved, approved with conditions, declined.
- **Channels**: e-mail, WhatsApp. WhatsApp carries only the outcome.
- **Content**: `summary`, the outcome and how to reach the company, or `full`,
  with conditions, reasons and the sum insured. A decline reason can reveal
  health data, which is why `summary` is the default.
- **Signature, contact line, closing note.**
- **The legal confirmation.** Sending cannot be turned on without it,
  because the template still carries «requiere revisión legal». Taking it back
  turns sending off. The database enforces it with a check constraint.

A letter is a row in the existing outbox (`intake_notifications`, kind
`decided`, `payload.letter = true`):

- **Queued** by `queue_decision_letter()`, which applies the outcome filter
  and refuses a client who is not `active` (LPD-4) or has no contact for the
  configured channels.
- **The row carries no reasons or conditions**, so the outbox stays
  non-sensitive in `personal_data_stores`.
- **Sent** by ai-orchestrator, which reads the content through
  `decision_letter_delivery()`. That function refuses a client blocked since
  the letter was queued, and `refuse_decision_letter()` closes the row at
  once.
- **The wording** (`src/notifications/letter.ts`) is the printable letter's
  (web `lib/decision-letter.ts`). No model writes any of it.

Until `MAIL_API_KEY`/`MAIL_FROM` (or WhatsApp) are set on the orchestrator,
letter rows wait in the outbox, as every other notice does.

## C. Fewer repeated facts

Production on 2026-11-24 had 115 current document facts with no attribute.
Most were repeats:

- the DUI's `sex`, `given_names`, `surnames` and MRZ lines;
- a lab result's `patient_name`;
- every letter's `issue_date`;
- the same DUI number again as an extra.

`client_field_rules` (platform rows; tenant rows are possible later) says what
a field means when its type gives no `canonical`:

- **map**: another name for an attribute (`sexo`, `gender` → `identity.sex`).
  Two keys mapping to one attribute in the same reading keep only the first.
- **drop_if_known**: a part or echo of an attribute the client already has.
  Known means from this reading, a current fact, or the record's column.
- **drop**: about the document, not the person (`issue_date`, serial number,
  signatory).

An extra is also dropped when it repeats a declared field's key or the value
of a field the same reading recorded. Two attributes were added: `identity.sex`
(normalizer `sex_es`) and `identity.place_of_birth`.

`apply_client_field_rules()` re-derives every read document's facts under the
rules. The migration runs it once:

- the document's current and excluded facts are **replaced**, not superseded,
  so the cleanup adds no history;
- older readings and non-document facts stay;
- clients who are not `active` are left untouched.

What is dropped stays in the document's own reading: the document view still
shows every field it printed.

The extraction prompt's `extras` instruction now tells the model not to
return those repeats in the first place. It is a per-request block, so
`PROMPT_VERSION` does not change.

«Historial» appears only when there is more than one value:

- on a profile row, `fact_count > 1`;
- under «Otros datos de documentos», more than one fact for the field.

## D. The decision's visual cue

The selected outcome now has:

- a full-colour border, tint and ring: green to approve, amber for
  conditions, red to decline;
- a check icon;
- the other options dimmed;
- a line above the button: «Vas a registrar: …».

The radios and their accessible names did not change.

## Tests

- **db**: `document_intake_letters_test.sql`, 49 assertions, the attacker's
  side first in each part. `client_facts_test` now expects 43 platform
  attributes.
- **ai-orchestrator**: batch-plan, assemble, the classification agent, the
  letter and the dead-letter routing: 1,410 tests in all, from 1,379.
- **web**:
  - `plan5-2026-11-24.test.ts`, 20 tests;
  - `e2e/tests/intake.spec.ts`: a drop of two files; a cut connection,
    retried and resumed after a reload; the letter settings; the blob: worker
    the HEIC decoder needs, under the real CSP;
  - the demo checks the letter page's sending panel.

  The harness simulates the sorting, labelled as such: each file becomes its
  own document through the real `materialize_document_batch()`.

Not covered without the real services:

- the classifier's judgement on real documents;
- pdf-lib on real scans;
- HEIC and TIFF decoding in a real browser;
- the e-mail itself.
