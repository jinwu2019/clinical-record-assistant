# Clinical Record Assistant

Clinical Record Assistant is an offline, rule-based desktop tool for helping
clinicians organize pasted hospital information into draft record text. It was
built around common oncology ward documentation workflows: quick paste intake,
lab parsing, order parsing, traditional Chinese medicine formula normalization,
quality-control reminders, and exportable draft notes.

The project is intentionally local-first. It does not require a network service
or hosted model to run the core workflow.

## What It Does

- Provides a Tkinter desktop interface for local clinical-document drafting.
- Splits mixed pasted text into history, labs, orders, formulas, and daily
  progress fields.
- Generates draft admission and ward-round note text from Jinja2 templates.
- Runs rule-based lab, order, diagnosis, differential, and QC checks.
- Includes batch and acceptance tests for quick-paste, order-paste, and
  document-generation behavior.
- Exports generated text to TXT or DOCX.

## Safety Boundary

This repository is not a medical device and is not a diagnostic or treatment
decision system. Outputs are drafts for clinician review only. A qualified
clinician must verify all generated content against the original medical record
before use.

Do not commit real patient data, hospital identifiers, screenshots, exported
records, local databases, credentials, or production HIS data. Test scenarios in
this repository should remain synthetic or fully de-identified.

## Repository Layout

```text
app.py                     Command-line entrypoint and test-mode launcher
main.py                    Tkinter application shell
record_assistant_tab.py    Main record-drafting workflow tab
core/                      Parsing, rendering, rule loading, QC, sessions
rules/                     JSON rule files
templates/                 Jinja2 note templates
tests/                     Pytest test suite
tools/                     Windows batch helpers for local validation
```

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Run

```powershell
python app.py
```

## Validate

```powershell
python -m pytest
python app.py --smoke-test --smoke-output .\tmp_smoke
python app.py --clinical-batch-test --clinical-batch-output .\tmp_clinical
python app.py --quick-paste-batch-test --quick-paste-output .\tmp_quick
python app.py --order-batch-test --order-output .\tmp_orders
```

## Open Source Maintenance Goals

The project needs ongoing maintenance in areas that fit open-source maintainer
workflows:

- reviewing changes to parsing heuristics and rule files;
- improving regression coverage for copied HIS text formats;
- keeping templates readable and clinically reviewable;
- reducing false positives in QC reminders;
- improving packaging compatibility for Windows environments;
- documenting safe de-identification and test-data contribution practices.

## Privacy

The published repository should contain source code, synthetic examples, rules,
templates, and tests only. Real patient records and hospital-internal material
must stay outside Git history.
