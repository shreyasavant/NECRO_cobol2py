# Requirements: counterexample-repair

Turn failing executed evidence into a repaired module. Code: `Repair` in `agents/roles.py`, repair loop in `orchestrator.py`, seeded recordings in `modern/<id>/seeded/`.

Planned tests: `tests/test_orchestrator.py`, `tests/test_differential.py`.

### R1 Evidence-only repair input
1.1 WHEN a testing iteration fails, THE Repair agent SHALL receive at most 6 minimized counterexamples with input, COBOL output, modern output, error, differing fields, category and cluster size.
1.2 THE Repair agent SHALL also receive violated invariants, prior attempts (root cause and mismatches after) and the COBOL source (first 12,000 characters).
1.3 THE Repair agent SHALL NOT receive held-out suite results.

### R2 Regression accumulation
2.1 WHEN an iteration fails, THE SYSTEM SHALL add every counterexample line and up to the first 20 sample mismatch lines to the regression set (cap 300) before the next iteration.
2.2 THE regression set SHALL be included in each later dev suite and excluded from the held-out suite.

### R3 Acceptance by evidence
3.1 A repaired module SHALL be treated as an improvement only if the next test iteration reports fewer mismatches or clusters; recorded `mismatches_after` and `clusters_after` SHALL come from that iteration.
3.2 THE Repair agent's root-cause text SHALL be reported as the agent's claim and never as proof.

### R4 Stop conditions
4.1 IF a repair returns code whose SHA-256 was seen before, THEN THE run SHALL end `STAGNATED`.
4.2 IF the repair agent raises `CodeRejected` or `LLMError`, THEN THE run SHALL end `UNRESOLVED` with the error as reason.
4.3 IF the iteration cap (`max_iterations`, default 4) is reached with failures, THEN THE run SHALL end `UNRESOLVED`.

### R5 Seeded scenario
5.1 WHERE `mode=seeded`, THE Resurrection and Repair responses SHALL be replayed from `modern/<id>/seeded/*` and labeled replayed.
5.2 THE run and report SHALL disclose the scenario as seeded and list the injected defect ids.

### R6 Diff transparency
6.1 EACH repair SHALL persist a unified diff against the previous module and the new module `impl_<n>.py`.
