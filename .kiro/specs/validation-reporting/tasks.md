# Tasks: validation-reporting

- [x] 1. `build_report` with schema `necro.report/1`, fixed status labels, limitations
- [x] 2. Metrics computed from artifacts, `null` when unknown
- [x] 3. Seeded-scenario disclosure in JSON and Markdown (`to_markdown`)
- [x] 4. Report and Markdown endpoints, on-disk `report.json`
- [x] 5. Reports exist for four executed seeded runs (banking x2, inventory x2; all `VALIDATED` on the `local` sandbox)
- [x] 6. Optional mutation-detection metric read from `benchmarks/results/`
- [ ] 7. Produce mutation artifacts so the metric is non-null (none present at authoring)
- [ ] 8. Report with `sandbox: docker` (no Docker run exists)
- [ ] 9. Report from a live-LLM run (none exists)
- [ ] 10. MCP `generate_report` implemented and tested (server not yet present at authoring)
- [ ] 11. Derive `legacy_immutable_verified` from run info instead of hardcoding `True` (builder.py)
- [ ] 12. Write tests for P1-P10 and reconcile names
