"""Runs inside the sandbox. Loads an untrusted modern implementation and evaluates
a batch of inputs. stdin: one JSON object per line. stdout: one JSON object per line.

usage: python pyrunner.py /path/to/impl.py

Numeric values travel as strings and are converted to Decimal before the call,
so no binary floating point is introduced by the transport.
"""
import importlib.util
import json
import sys
from decimal import Decimal


def _enc(v):
    if isinstance(v, Decimal):
        return {"__d": str(v)}
    return v


def main() -> int:
    spec = importlib.util.spec_from_file_location("impl", sys.argv[1])
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
        fn = mod.process
    except BaseException as e:  # noqa: BLE001 - report any load failure as evidence
        print(json.dumps({"__fatal__": f"{type(e).__name__}: {e}"}))
        return 3
    for line in sys.stdin:
        req = json.loads(line)
        args = {k: (Decimal(v["__d"]) if isinstance(v, dict) and "__d" in v else v) for k, v in req.items()}
        try:
            res = fn(args)
            print(json.dumps({k: _enc(v) for k, v in res.items()}))
        except BaseException as e:  # noqa: BLE001
            print(json.dumps({"__error__": f"{type(e).__name__}: {e}"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
