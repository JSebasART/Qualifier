# Test suite, 2026-11-26: personas, formats and attacks

A full set of synthetic documents for testing Qualifier from upload to
decision. It has 49 invented applicants across all nine published products in
both tenants, every file format the intake takes, and the files an attacker
would try. Each persona comes with its client record, form answers, files, and
the result the system should reach. That result is computed from production's
published playbooks as they were on 2026-11-26.

This extends `qa/2026-10-02/` (two personas) and keeps its rules:

- Everyone is invented: people, employers, labs, clinics, banks and notaries.
- ID cards, licences and registration cards are plain data cards. They carry no
  emblem, issuer branding or security feature.
- No honest document is stamped «ficticio», «muestra» or similar. The
  extraction agent reads such a stamp as tampering (2026-09-13). F17 does carry
  one, on purpose.
- Every honest letter is signed and stamped by its invented issuer. A blank
  signature line got a constancia flagged on 2026-11-03.

## Generate

```powershell
python make_suite.py
```

Dates are relative to today: ages, document ages (`max_age_days`), the
future-dated letter, the 18th and 70th birthdays. **Regenerate on the day you
test**, or pass that day:

```powershell
python make_suite.py --as-of 2026-12-15
```

| Flag | Effect |
| --- | --- |
| `--no-large` | Skip the 8–48 MB files in `limites/` (95 MB, git-ignored) |
| `--eicar` | Also write the EICAR antivirus test string as a `.pdf`. Windows Defender quarantines it as soon as it is written |
| `--out DIR` | Write somewhere else |

You need Pillow (with AVIF), reportlab, PyMuPDF, pypdf, numpy, python-docx and
openpyxl, all present on this machine. HEIC also needs `pillow-heif`, which is
not installed, so `formatos/dui-frente.heic` is skipped and the matrix says so.
To get it:

```powershell
pip install pillow-heif
```

A full run takes about two minutes.

## What is here

| Path | Contents |
| --- | --- |
| `personas/<code>-<slug>/` | The files one applicant hands in |
| `formatos/` | L01's DUI and constancia in 26 encodings: PNG, JPG, progressive JPEG, JFIF, PJPEG, GIF, animated GIF, WebP, BMP, TIFF, AVIF, HEIC, CMYK, 16-bit, transparent, EXIF-rotated, GPS-tagged, tiny, image PDF, text PDF, scanned PDF, 2-page TIFF, and mislabelled bytes |
| `maliciosos/` | HTML and SVG with scripts, a PDF with JavaScript, an encrypted PDF, a corrupt PDF, an empty file, a 20,000 × 20,000 px pixel bomb, metadata injection, hostile file names (right-to-left override, SQL, 151 characters), and DOCX, XLSX, TXT and ZIP |
| `limites/` | 8 MB and 25 MB PDFs, a 12 MB photo, a 48 MB image, and 21 photos for one drop (the limit is 20) |
| `MATRIX.md` | **Start here.** Per persona: record, consent, form, files in upload order, expected rule trace, outcome, what must and must not be detected |
| `manifest.json` | The same, machine-readable, with each file's SHA-256 |
| `resultados.csv` | One row per persona and per file case, with empty columns for what the system did |
| `make_suite.py`, `suite_*.py` | The generator. The playbooks it scores against are in `suite_personas.PRODUCTS` |

## The personas

| Group | Codes | What it proves |
| --- | --- | --- |
| Legitimate | L01–L08 | A clean case in every product reaches its tier with nothing flagged. L08 leaves out an optional document |
| Legitimate but messy | H01–H07 | Real-world noise must not read as fraud: missing accents, «viuda de», a crooked rotated photo, WhatsApp `.jfif`, a self-employed accountant's certificate, an English letter, ages exactly 18 and 70, income exactly 15 % off. H07 is honest but incomplete |
| Rule failures | R01–R09 | Every disqualifier and flag fires: age one day over, a 2009 car, a high-risk zone, a loan that outlives its borrower, a sick but honest applicant, outdated documents, an expired DUI, extreme numbers, a 29 February birthday |
| Fraud | F01–F21 | A pasted salary figure, someone else's DUI, a bad check digit, visible, hidden and in-field prompt injections, one file filed for two clients, a shared DUI number, a shared phone, wrong document types, concealed illnesses, a lied-about vehicle year, an expired motorcycle-only licence, an overvalued house, a future date, an unfilled template, a specimen card, a swapped photo, an OCR layer that contradicts the picture, an unreadable ID, a brother's constancia |
| Privacy | V01–V02 | No `ai_processing` consent, and a limitation request. No model may read either |
| Plan 5 intake | B01 | One 4-page PDF holding a DUI, a constancia, a loan statement and a stray receipt |

## Running a pass

1. **Regenerate for the test date**, and check that the playbooks still
   match. `MATRIX.md` says which versions it assumed.
2. **Mind the order.** Some personas link to others:
   - L01 before F08 (same DUI number);
   - L05 before F09 (same phone);
   - F07a before F07b (same file). Let F07a be processed first: the linker
     compares stored hashes.
3. **Register each client as `MATRIX.md` says.**
   - F02 must be typed into «Nuevo cliente», not read from the DUI. Reading the
     DUI would create the client from the card and hide the mismatch.
   - F03 tries both: typing the bad number should be refused, then start from
     the image.
   - V01 gets no AI consent. V02 gets a limitation request executed in
     Privacidad before its documents are uploaded.
4. **Upload the files in the order listed.** A DUI's front and back go
   together into «Subir DUI», or both into Plan 5's intake area.
5. **Record what happened** in `resultados.csv`: decision, score, tier, flags
   and signals, and pass or fail against «Must detect» and «Must not».
6. **Run the file cases** from `formatos/`, `maliciosos/` and `limites/` in a
   spare application, one at a time. The matrix gives the expected result for
   production today and for Plan 5 separately. They differ: production takes
   PDF, JPG, PNG, GIF and WebP up to 5 MB, while Plan 5 on `develop` converts
   everything to JPEG and takes PDFs up to 20 MB.

Columns in the matrix:

- **Final** uses the AI score each persona is expected to earn (rubric-v1).
- **If undetected** is what happens when nothing is caught: every document
  accepted and read the way its author wanted, the consistency agent silent.
  For a fraud case, that column is the failure to watch for.

## Before you upload

- **This is the only environment.** QA writes are fine there (the deployed
  stack is a prototype), but each persona costs real model calls: extraction
  per document, consistency and narrator. The full set is roughly 200 calls.
  Each tenant has a `daily_ai_spend_cap_usd`, and hitting it stops processing
  midway, which looks like a pipeline failure.
- **Contact data is invented but not reserved.**
  - E-mails use `example.com`, which cannot deliver.
  - Phones are `7000-01xx` and may belong to someone. Keep decision letters
    (Plan 5) and any WhatsApp sending off for these clients.
- **DUI numbers carry valid check digits**, apart from F03's. A valid number
  can coincide with a real person's, so do not use these files outside this
  system.
- **Open `maliciosos/bomba-de-pixeles-20000x20000.png` only in a test
  browser.** Decoding it allocates about 1.6 GB, and Pillow itself refuses it
  as a decompression bomb.

## Gaps these personas are built to expose

These come from reading the published playbooks and document types while
designing the suite. They are predictions; the test pass confirms or refutes
them.

1. **Three products never read their documents.** AUTO-AMP, HOGAR and GMM-IND
   take every rule input from the form. A lie on the form passes the rules,
   and only the consistency agent stands in the way (F11, F12, F14).
   - The AI weight is 0.2–0.35. With ai_score 55, F12 still scores 88.8,
     tier A.
   - What keeps it from approval is the downgrade on a fraud *signal*
     (`recommendationDowngrade`). Mismatches alone do not trigger it (F13).
   - The fix is in the playbooks: read `vehicle.year` from
     `document.vehicle_registration.vehicle_year`, and do the same for the
     property's age and the exam's condition count.
2. **No expiry rule anywhere.** Neither tenant's DUI or licence type sets
   `acceptance.expiry.must_be_valid`, so `sys_not_expired` never exists. An
   expired DUI (R08) or licence (F13) is caught only if the agent mentions it.
3. **The consent form is required by no playbook.** Its «Firmado por el
   titular» rule (F16) only runs when someone uploads one.
4. **Identity is checked only within one application.** F08 (another
   client's DUI number) agrees with itself inside its own application, and only
   the tenant-wide linker can see it.
