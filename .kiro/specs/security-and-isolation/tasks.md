# Tasks: security-and-isolation

- [x] 1. Local sandbox with rlimits, scrubbed env, timeout, output cap, macOS seatbelt
- [x] 2. Docker sandbox with hardened flags (`sandbox/Dockerfile`, `DockerSandbox._base`)
- [ ] 2.1 Build the image and run the Docker path (Docker daemon not running during development)
- [x] 3. AST screening of generated code
- [x] 4. Upload and id validation, run id regex, implementation selector whitelist
- [x] 5. CORS restricted to local dev origins
- [x] 6. Backend recorded in `ExecRecord`, health endpoint, report
- [x] 7. Reference protection: agent permission deny rule, `PreToolUse` hook, hash check in orchestrator
- [ ] 8. Memory limit on macOS local sandbox (not enforced; `RLIMIT_AS` skipped on Darwin)
- [ ] 9. Write tests for P1-P9 and reconcile names
