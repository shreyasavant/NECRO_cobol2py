# Tasks: differential-testing

- [x] 1. Seeded, COBOL-derived generation (boundary, sweep, relational, random)
- [x] 2. Byte-exact comparison and mismatch classification
- [x] 3. Invariants and metamorphic relations (banking, inventory)
- [x] 4. Clustering and greedy shrinking to minimized counterexamples
- [x] 5. Determinism measurement for both sides
- [x] 6. Held-out validation stage in the orchestrator
- [x] 7. Defect catalog covering banking and inventory (`modern/*/defects.json`)
- [x] 8. Report consumes `benchmarks/results/mutation_<id>.json` when present
- [ ] 9. Produce mutation benchmark artifacts (`make bench`; `benchmarks/results/` was empty at authoring)
- [ ] 10. Z3 / symbolic checking of equivalence (not implemented)
- [x] 11. Differential run on the Docker sandbox (`make demo` and full pytest ran with `sandbox: docker`)
- [ ] 12. Write tests for P1-P12 and reconcile names
