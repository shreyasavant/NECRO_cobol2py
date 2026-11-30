# Tasks: legacy-runtime

- [x] 1. Local sandbox compile and run (`LocalSandbox`)
- [x] 2. Docker sandbox compile and run (`DockerSandbox`, code written)
- [ ] 2.1 Execute the Docker path end to end (Docker daemon was not running during development; no Docker-based verification run exists)
- [x] 3. Content-addressed build cache
- [x] 4. `Executor.run_legacy` with chunking, cache, failure detection
- [x] 5. `ExecRecord` capture for every compile and run
- [x] 6. Program registry (`legacy/<id>/program.json`, uploads)
- [x] 7. Seeded runs executed against real COBOL (banking, inventory: outcome VALIDATED on the `local` sandbox; see `data/runs/*/report.json`)
- [ ] 8. Write `tests/test_legacy_runtime.py` and `tests/test_sandbox.py` covering P1-P7
- [ ] 9. Reconcile test names above with the real tests
