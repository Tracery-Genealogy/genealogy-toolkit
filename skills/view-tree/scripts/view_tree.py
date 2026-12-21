#!/usr/bin/env python3
"""Serve this vault's tree site locally, and keep it running after this exits.

    python3 view_tree.py            start it, or leave a running one alone
    python3 view_tree.py --restart  restart it (after changing the site's code)
    python3 view_tree.py --stop     stop it

Prints the address, the log file and how to stop it. Any Python 3 runs this; the
server itself runs in the site's own Python (SETUP.md, step 2).

It serves the vault it is run from: the site config is found by walking up from the
working folder, else from $CLAUDE_PROJECT_DIR (.private/local-config/site_config.toml),
unless $GENEALOGY_SITE_CONFIG names one. The port is the first from 5050 up that is
free or already serving this same vault, so each vault on a computer gets its own.

Overrides: GENEALOGY_SITE_CONFIG, GENEALOGY_SITE_DIR (the toolkit's site/),
GENEALOGY_PY (the server's Python), GENEALOGY_VENV (default ~/.venvs/genealogy-site),
GENEALOGY_PORT or PORT, HOST (default 127.0.0.1), GENEALOGY_LOG.
"""
from __future__ import annotations

import argparse
import os
import platform
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.gettempdir())
IS_MAC = platform.system() == "Darwin"
IS_WINDOWS = os.name == "nt"


def find_config() -> str:
    if os.environ.get("GENEALOGY_SITE_CONFIG"):
        return str(Path(os.environ["GENEALOGY_SITE_CONFIG"]).expanduser().resolve())
    probes = [Path.cwd()] + ([Path(os.environ["CLAUDE_PROJECT_DIR"])] if os.environ.get("CLAUDE_PROJECT_DIR") else [])
    for probe in probes:
        probe = probe.resolve()
        for folder in (probe, *probe.parents):
            cand = folder / ".private" / "local-config" / "site_config.toml"
            if cand.is_file():
                return str(cand)
    return ""


def find_python() -> Path:
    if os.environ.get("GENEALOGY_PY"):
        return Path(os.environ["GENEALOGY_PY"]).expanduser()
    venv = Path(os.environ.get("GENEALOGY_VENV") or Path.home() / ".venvs" / "genealogy-site").expanduser()
    return venv / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")


def healthy(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as r:
            return r.status < 400
    except Exception:
        return False


def listening(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def note(port: int, kind: str) -> Path:
    return TMP / f"genealogy-site-{port}.{kind}"


def served_by(port: int) -> str:
    try:
        return note(port, "config").read_text().strip()
    except OSError:
        return "?"


PORTS = range(5050, 5070)


def running_port(config: str) -> int | None:
    """The port already serving this vault, if any."""
    fixed = os.environ.get("GENEALOGY_PORT") or os.environ.get("PORT")
    if fixed:
        return int(fixed)
    return next((p for p in PORTS if served_by(p) == config and healthy(p)), None)


def choose_port(config: str) -> int:
    port = running_port(config)
    if port is not None:
        return port
    for port in PORTS:
        if not listening(port):
            return port
    sys.exit("ERROR: no free port from 5050 to 5069; set GENEALOGY_PORT.")


def label(port: int) -> str:
    return os.environ.get("GENEALOGY_LAUNCHD_LABEL") or f"com.genealogy.local-site.{port}"


def stop(port: int) -> None:
    if IS_MAC:
        subprocess.run(["launchctl", "remove", label(port)], capture_output=True)
        return
    pid_file = note(port, "pid")
    try:
        pid = int(pid_file.read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass
    pid_file.unlink(missing_ok=True)


def start(py: Path, site: Path, port: int, host: str, config: str, log: Path) -> None:
    note(port, "config").write_text(config + "\n")
    env = {**os.environ, "HOST": host, "PORT": str(port)}
    if config:
        env["GENEALOGY_SITE_CONFIG"] = config
    if IS_MAC:
        # launchd keeps it running after the shell, and the agent's session, end.
        boot = ("import os, runpy, sys; os.chdir(sys.argv[1]); os.environ['HOST'] = sys.argv[2]; "
                "os.environ['PORT'] = sys.argv[3]; sys.argv[4] and os.environ.__setitem__('GENEALOGY_SITE_CONFIG', sys.argv[4]); "
                "runpy.run_path('run.py', run_name='__main__')")
        subprocess.run(["launchctl", "submit", "-l", label(port), "-o", str(log), "-e", str(log), "--",
                        str(py), "-c", boot, str(site), host, str(port), config], check=True)
        return
    out = open(log, "ab")
    if IS_WINDOWS:
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        proc = subprocess.Popen([str(py), "run.py"], cwd=site, env=env, stdout=out, stderr=out,
                                stdin=subprocess.DEVNULL, creationflags=flags)
    else:
        proc = subprocess.Popen([str(py), "run.py"], cwd=site, env=env, stdout=out, stderr=out,
                                stdin=subprocess.DEVNULL, start_new_session=True)
    note(port, "pid").write_text(f"{proc.pid}\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="Serve this vault's tree site locally.")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--restart", action="store_true", help="restart a running site")
    group.add_argument("--stop", action="store_true", help="stop the site")
    args = ap.parse_args()

    site = Path(os.environ.get("GENEALOGY_SITE_DIR") or HERE.parents[2] / "site").resolve()
    if not (site / "run.py").is_file():
        sys.exit(f"ERROR: run.py not found in {site}")
    config = find_config()
    host = os.environ.get("HOST", "127.0.0.1")
    # The stop command names the vault, so it stops this tree from any folder.
    vault = Path(config).parents[2] if config else Path.cwd()
    env = "".join(f'{k}="{os.environ[k]}" ' for k in ("GENEALOGY_SITE_CONFIG", "GENEALOGY_PY") if os.environ.get(k))
    me = f'cd "{vault}" && {env}"{sys.executable}" "{Path(__file__).resolve()}"'

    if args.stop:
        port = running_port(config)
        if port is None:
            print("Not running for this vault; nothing stopped.")
            return 0
        stop(port)
        url = f"http://localhost:{port}/"
        print(f"Stopped: {url}" if not healthy(port) else f"ERROR: something else still answers at {url}")
        return 0
    py = find_python()
    if not py.exists():
        sys.exit(f"ERROR: Python not found at {py}\n"
                 "Create the venv as the toolkit's SETUP.md says (step 2), or set GENEALOGY_PY.")
    port = choose_port(config)
    log = Path(os.environ.get("GENEALOGY_LOG") or TMP / f"genealogy-site-{port}.log")
    url = f"http://localhost:{port}/"
    if healthy(port):
        if not args.restart:
            print(f"Already running: {url}\nLogs: {log}\nStop: {me} --stop")
            return 0
        stop(port)
        time.sleep(1)
    else:
        stop(port)  # clear what a failed launch left behind
    if healthy(port):
        sys.exit(f"ERROR: port {port} is serving another process; not replacing it")

    start(py, site, port, host, config, log)
    for _ in range(40):
        if healthy(port):
            print(f"Started: {url}\nLogs: {log}\nStop: {me} --stop")
            return 0
        time.sleep(0.5)
    print(f"ERROR: the site did not answer at {url}", file=sys.stderr)
    try:
        print("".join(log.read_text(errors="replace").splitlines(True)[-20:]), file=sys.stderr)
    except OSError:
        pass
    stop(port)
    return 1


if __name__ == "__main__":
    sys.exit(main())
