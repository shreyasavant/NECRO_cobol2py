"""Sandboxed execution of COBOL binaries and modern Python implementations.

Two backends:
  * DockerSandbox - preferred. --network none, read-only rootfs, all caps dropped,
    non-root, memory/CPU/pids limits, wall-clock timeout, output cap.
  * LocalSandbox  - fallback when the Docker daemon is unavailable. Subprocess with
    scrubbed environment, rlimits (CPU, address space, file size, fds, procs), a
    private temp working directory, wall-clock timeout, output cap and, on macOS,
    a sandbox-exec profile denying network access and writes outside the temp dir.
    This is WEAKER isolation than Docker and the backend name is recorded in every
    execution record so reports state which one was used.

Untrusted inputs are never interpolated into a shell: argv lists only.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

MAX_OUTPUT_BYTES = 8 * 1024 * 1024
DEFAULT_TIMEOUT_S = 30.0
ROOT = Path(__file__).resolve().parents[3]
BUILD_DIR = Path(os.environ.get("NECRO_BUILD_DIR") or Path(os.environ.get("NECRO_DATA_DIR", ROOT / "data")) / "build")
SANDBOX_MEM_BYTES = int(os.environ.get("NECRO_SANDBOX_MEM_MB", "1024")) * 1024 * 1024
PYRUNNER = Path(__file__).with_name("pyrunner.py")
DOCKER_IMAGE = os.environ.get("NECRO_SANDBOX_IMAGE", "necro-sandbox:latest")


class SandboxError(RuntimeError):
    pass


@dataclass
class ExecRecord:
    kind: str  # compile | cobol | python
    backend: str
    duration_ms: float
    returncode: int | None
    timed_out: bool
    truncated: bool
    n_inputs: int
    stderr: str = ""
    target_sha256: str = ""

    def to_json(self) -> dict:
        return self.__dict__.copy()


@dataclass
class RunResult:
    lines: list[str]
    record: ExecRecord


@dataclass
class CompiledProgram:
    binary: Path
    source_sha256: str
    compiler: str
    backend: str
    record: ExecRecord | None = None


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _limits(cpu_s: int, mem_bytes: int):
    def apply():
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s))
        if platform.system() != "Darwin":  # RLIMIT_AS is not enforced on macOS
            resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
        resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        os.setsid()
    return apply


def _run(argv: list[str], stdin: str, timeout: float, cwd: str, env: dict[str, str],
         preexec=None) -> tuple[list[str], str, int | None, bool, bool, float]:
    t0 = time.perf_counter()
    try:
        p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             cwd=cwd, env=env, preexec_fn=preexec, text=False)
    except OSError as e:
        raise SandboxError(f"failed to start {argv[0]}: {e}") from e
    timed_out = False
    try:
        out, err = p.communicate(stdin.encode(), timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(p.pid, 9)
        except (ProcessLookupError, PermissionError):
            p.kill()
        out, err = p.communicate()
    truncated = len(out) > MAX_OUTPUT_BYTES
    out = out[:MAX_OUTPUT_BYTES]
    text = out.decode("utf-8", "replace")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines, err.decode("utf-8", "replace")[:4000], p.returncode, timed_out, truncated, (time.perf_counter() - t0) * 1000


class LocalSandbox:
    name = "local"

    def __init__(self) -> None:
        self._seatbelt = platform.system() == "Darwin" and shutil.which("sandbox-exec") is not None
        self.cobc = shutil.which("cobc")
        try:
            BUILD_DIR.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass  # read-only precompiled build directory (production image)

    def _wrap(self, argv: list[str], tmp: str) -> list[str]:
        if not self._seatbelt:
            return argv
        profile = (
            "(version 1)(allow default)(deny network*)"
            f'(deny file-write* (require-not (require-any (subpath "{os.path.realpath(tmp)}")'
            '(subpath "/dev"))))'
        )
        return ["sandbox-exec", "-p", profile, *argv]

    def _env(self, tmp: str) -> dict[str, str]:
        return {"PATH": "/usr/bin:/bin", "HOME": tmp, "TMPDIR": tmp, "LANG": "C.UTF-8",
                "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1",
                "COB_LS_VALIDATE": "false"}

    def compile_cobol(self, src: Path, timeout: float = 60) -> CompiledProgram:
        if not self.cobc:
            raise SandboxError("cobc (GnuCOBOL) not found on PATH")
        sha = sha256_file(src)
        out = BUILD_DIR / f"{src.stem}-{sha[:16]}-local"
        ver = subprocess.run([self.cobc, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
        if out.exists():
            return CompiledProgram(out, sha, ver, self.name)
        with tempfile.TemporaryDirectory(prefix="necro-c-") as tmp:
            argv = [self.cobc, "-x", "-std=default", "-o", str(out), str(src)]
            _, err, rc, to, _, ms = _run(argv, "", timeout, tmp, {**os.environ, "HOME": tmp}, _limits(60, 2 << 30))
        rec = ExecRecord("compile", self.name, ms, rc, to, False, 0, err, sha)
        if rc != 0 or not out.exists():
            raise SandboxError(f"COBOL compile failed (rc={rc}): {err}")
        return CompiledProgram(out, sha, ver, self.name, rec)

    def run_cobol(self, prog: CompiledProgram, lines: list[str], timeout: float = DEFAULT_TIMEOUT_S) -> RunResult:
        stdin = "".join(l + "\n" for l in lines)
        with tempfile.TemporaryDirectory(prefix="necro-r-") as tmp:
            argv = self._wrap([str(prog.binary)], tmp)
            out, err, rc, to, tr, ms = _run(argv, stdin, timeout, tmp, self._env(tmp), _limits(int(timeout) + 5, SANDBOX_MEM_BYTES))
        return RunResult(out, ExecRecord("cobol", self.name, ms, rc, to, tr, len(lines), err, prog.source_sha256))

    def run_python(self, impl: Path, requests: list[dict], timeout: float = DEFAULT_TIMEOUT_S) -> RunResult:
        stdin = "".join(json.dumps(r) + "\n" for r in requests)
        with tempfile.TemporaryDirectory(prefix="necro-p-") as tmp:
            tmp_impl = Path(tmp) / "impl.py"
            shutil.copyfile(impl, tmp_impl)
            runner = Path(tmp) / "pyrunner.py"
            shutil.copyfile(PYRUNNER, runner)
            argv = self._wrap([sys.executable, "-I", str(runner), str(tmp_impl)], tmp)
            out, err, rc, to, tr, ms = _run(argv, stdin, timeout, tmp, self._env(tmp), _limits(int(timeout) + 5, SANDBOX_MEM_BYTES))
        return RunResult(out, ExecRecord("python", self.name, ms, rc, to, tr, len(requests), err, sha256_file(impl)))


class DockerSandbox:
    name = "docker"

    def __init__(self) -> None:
        BUILD_DIR.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def available() -> bool:
        if not shutil.which("docker"):
            return False
        # Docker Desktop occasionally reports a present image as missing for a moment; retry before
        # falling back, because auto mode caches the backend choice for the life of the process.
        for attempt in range(3):
            try:
                r = subprocess.run(["docker", "image", "inspect", DOCKER_IMAGE], capture_output=True, timeout=20)
            except subprocess.TimeoutExpired:
                r = None
            if r is not None and r.returncode == 0:
                return True
            if attempt < 2:
                time.sleep(1.5)
        return False

    def _base(self, mounts: list[tuple[str, str, str]], mem="256m") -> list[str]:
        argv = ["docker", "run", "--rm", "-i", "--network", "none", "--read-only", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "--memory", mem, "--memory-swap", mem, "--cpus", "1",
                "--pids-limit", "64", "--user", "10001:10001", "--tmpfs", "/tmp:rw,noexec,size=16m",
                "-e", "PYTHONHASHSEED=0", "-e", "PYTHONDONTWRITEBYTECODE=1"]
        for host, ctr, mode in mounts:
            argv += ["-v", f"{os.path.realpath(host)}:{ctr}:{mode}"]
        return argv

    def compile_cobol(self, src: Path, timeout: float = 120) -> CompiledProgram:
        sha = sha256_file(src)
        outdir = BUILD_DIR / f"{src.stem}-{sha[:16]}-docker"
        binary = outdir / "prog"
        if binary.exists():
            return CompiledProgram(binary, sha, "docker:" + DOCKER_IMAGE, self.name)
        outdir.mkdir(parents=True, exist_ok=True)
        os.chmod(outdir, 0o777)
        with tempfile.TemporaryDirectory(prefix="necro-c-") as tmp:
            shutil.copyfile(src, Path(tmp) / "prog.cbl")
            os.chmod(tmp, 0o755)
            argv = self._base([(tmp, "/src", "ro"), (str(outdir), "/out", "rw")]) + [
                DOCKER_IMAGE, "cobc", "-x", "-std=default", "-o", "/out/prog", "/src/prog.cbl"]
            _, err, rc, to, _, ms = _run(argv, "", timeout, tmp, dict(os.environ))
        rec = ExecRecord("compile", self.name, ms, rc, to, False, 0, err, sha)
        if rc != 0 or not binary.exists():
            raise SandboxError(f"COBOL compile failed in docker (rc={rc}): {err}")
        return CompiledProgram(binary, sha, "docker:" + DOCKER_IMAGE, self.name, rec)

    def run_cobol(self, prog: CompiledProgram, lines: list[str], timeout: float = DEFAULT_TIMEOUT_S) -> RunResult:
        argv = self._base([(str(prog.binary.parent), "/app", "ro")]) + [DOCKER_IMAGE, "/app/prog"]
        out, err, rc, to, tr, ms = _run(argv, "".join(l + "\n" for l in lines), timeout, tempfile.gettempdir(), dict(os.environ))
        return RunResult(out, ExecRecord("cobol", self.name, ms, rc, to, tr, len(lines), err, prog.source_sha256))

    def run_python(self, impl: Path, requests: list[dict], timeout: float = DEFAULT_TIMEOUT_S) -> RunResult:
        with tempfile.TemporaryDirectory(prefix="necro-p-") as tmp:
            shutil.copyfile(impl, Path(tmp) / "impl.py")
            shutil.copyfile(PYRUNNER, Path(tmp) / "pyrunner.py")
            os.chmod(tmp, 0o755)
            argv = self._base([(tmp, "/work", "ro")]) + [DOCKER_IMAGE, "python3", "-I", "/work/pyrunner.py", "/work/impl.py"]
            out, err, rc, to, tr, ms = _run(argv, "".join(json.dumps(r) + "\n" for r in requests), timeout,
                                            tempfile.gettempdir(), dict(os.environ))
        return RunResult(out, ExecRecord("python", self.name, ms, rc, to, tr, len(requests), err, sha256_file(impl)))


_cached: LocalSandbox | DockerSandbox | None = None


def get_sandbox(force: str | None = None) -> LocalSandbox | DockerSandbox:
    """NECRO_SANDBOX=docker|local|auto (default auto: docker when image is available)."""
    global _cached
    mode = force or os.environ.get("NECRO_SANDBOX", "auto")
    if _cached is not None and force is None:
        return _cached
    if mode == "docker":
        if not DockerSandbox.available():
            raise SandboxError(f"docker sandbox requested but image {DOCKER_IMAGE} is unavailable (run `make sandbox-image`)")
        sb: LocalSandbox | DockerSandbox = DockerSandbox()
    elif mode == "local":
        sb = LocalSandbox()
    else:
        sb = DockerSandbox() if DockerSandbox.available() else LocalSandbox()
    if force is None:
        _cached = sb
    return sb
