import os
import sys
import tempfile
from pathlib import Path

# Isolate test runs from the user's run history (data/necro.sqlite).
os.environ.setdefault("NECRO_DATA_DIR", tempfile.mkdtemp(prefix="necro-test-"))

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from necro.orchestrator import Orchestrator, RunConfig  # noqa: E402
from necro.programs import get_program  # noqa: E402
from necro.verification.engine import Executor  # noqa: E402

FAST = dict(n_random=400, n_boundary=300, n_sweep=6000, n_relational=1500, n_heldout_random=400)


def fast_cfg(pid="banking", mode="seeded", **kw):
    return RunConfig(pid, mode, **{**FAST, **kw})


@pytest.fixture(scope="session")
def banking():
    return get_program("banking")


@pytest.fixture(scope="session")
def inventory():
    return get_program("inventory")


@pytest.fixture(scope="session")
def bex(banking):
    return Executor(banking)


@pytest.fixture(scope="session")
def seeded_run():
    o = Orchestrator(fast_cfg())
    res = o.run()
    return o, res


@pytest.fixture(scope="session")
def reference_run():
    o = Orchestrator(fast_cfg(mode="reference"))
    return o, o.run()
