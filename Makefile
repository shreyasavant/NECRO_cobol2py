PY=backend/.venv/bin/python
PROGRAM?=banking
.PHONY: setup sandbox-image verify-reference diff-test check-specs check-contract check-backend check-frontend test bench demo report up frontend-build

setup:
	cd backend && uv venv --python 3.12 -q && uv pip install -q -e ".[dev]"
	cd frontend && npm install

sandbox-image:
	docker build -t necro-sandbox:latest sandbox/

verify-reference:
	python3 scripts/verify_reference.py

diff-test:
	$(PY) scripts/diff_test.py

check-specs:
	$(PY) scripts/check_specs.py

check-contract:
	cd backend && .venv/bin/python -m pytest ../tests/test_api.py -q -k contract

check-backend:
	cd backend && .venv/bin/python -m compileall -q necro && .venv/bin/python -m pytest ../tests -q -x -m "not slow"

check-frontend:
	cd frontend && npx tsc --noEmit && npm test --silent

test:
	cd backend && .venv/bin/python -m pytest ../tests -q
	cd frontend && npm test --silent

bench:
	$(PY) benchmarks/run_mutation.py banking inventory
	$(PY) benchmarks/run_evaluation.py

demo:
	$(PY) scripts/demo.py $(PROGRAM)

report:
	$(PY) scripts/demo.py $(PROGRAM) --report-only

frontend-build:
	cd frontend && npm run build

up: frontend-build
	cd backend && .venv/bin/uvicorn necro.api.app:app --host 127.0.0.1 --port 8000
