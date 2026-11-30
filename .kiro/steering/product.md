---
inclusion: always
---
# Product: NECRO, Verified Software Resurrection

NECRO modernizes legacy COBOL programs into Python and decides whether the result is acceptable by **executing both** and comparing outputs. The compiled COBOL program (GnuCOBOL `cobc`) is the oracle. Generated code is an unverified hypothesis until differential tests pass.

## What exists today
- Two bundled legacy programs: `legacy/banking/banking.cbl` and `legacy/inventory/inventory.cbl`. Users may upload more (`POST /api/programs`, 64 KiB max, I/O contract enforced).
- A bounded multi-agent pipeline (`backend/necro/orchestrator.py`): Archaeologist, Resurrection, AdversarialTesting, Repair, Auditor.
- Three run modes: `seeded` (replayed recorded LLM responses, see below), `reference` (curated `modern/<id>/correct.py`), `llm` (live provider from environment variables; not yet exercised end to end).
- A machine-readable report (`necro.report/1`) and Markdown rendering, built only from persisted execution artifacts.

## Claims policy
- Allowed status wording is the label table in `backend/necro/reports/builder.py` (`LABELS`). The success label is exactly **"Behaviorally validated on executed tests"**.
- Never write "proven", "verified correct", "formally verified" or "equivalent" without the qualifier "on executed tests". No Z3/symbolic checking exists yet.
- The seeded scenario (`modern/<id>/seeded.json`) injects catalogued defects (`modern/<id>/defects.json`) into the correct module and replays recorded repairs. It must be disclosed as seeded everywhere it is shown (`seeded.disclosure`, report field `seeded_scenario`). It is not evidence of spontaneous model failure.
- Report numbers come from artifacts. Missing data is `null`, never a default.

## Users
Hackathon judges and engineers evaluating modernization trustworthiness. Success is a reproducible run a stranger can re-execute (`make demo`) and audit through the report and the persisted event trace.
