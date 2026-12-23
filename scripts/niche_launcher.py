"""Windows-local NICHE demo launcher. No data upload, secrets in arguments, or auto-rotation."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import uuid
import webbrowser
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "ai-merchant-revenue-assurance"
DATA_FILES = (DATA / "data" / "revenue_assurance.sqlite",
              DATA / "practice_set" / "practice_t2_payouts.csv")
SESSIONS = ROOT / ".env.niche_sessions.json"
APP_DB = ROOT / "database" / "app_state.sqlite"
LOCAL = ROOT / ".env.niche_launcher"
LOCK = LOCAL / "run.json"
STOP = LOCAL / "stop.json"
BACKEND = "http://127.0.0.1:8000"
FRONTEND = "http://127.0.0.1:8502"


def local_env():
    env = dict(os.environ)
    env.update(ENABLE_LIVE_LLM="false", LLM_DATA_PROCESSING_CONSENT="false",
               NICHE_EXTERNAL_AI_CONSENT_ENABLED="false", DATA_MODE="mock",
               API_BASE_URL=BACKEND, NICHE_API_BASE_URL=BACKEND,
               API_TIMEOUT_SECONDS="180", PYTHONUTF8="1")
    # Do not accidentally reuse tokens from a previous shell/demo.
    env.pop("NICHE_API_TOKEN", None)
    return env


def require_files(paths):
    missing = [str(p.relative_to(ROOT)) for p in paths if not p.is_file()]
    if missing:
        raise RuntimeError("Missing required files:\n  " + "\n  ".join(missing))


def setup():
    require_files((ROOT / "requirements.txt", ROOT / "app.py", *DATA_FILES))
    if LOCK.exists() or any(port_busy(p) for p in (8000, 8502)):
        raise RuntimeError("Stop existing demo/servers before setup. Do not overwrite active state.")
    env = local_env()
    for args in (["-m", "pip", "install", "-r", "requirements.txt"],
                 ["-m", "pip", "check"],
                 ["-m", "api.demo_sessions"],
                 ["-m", "api.governance"],
                 ["-m", "api.consent"]):
        subprocess.run([sys.executable, *args], cwd=ROOT, env=env, check=True)
    require_files((SESSIONS, APP_DB))
    print("SETUP COMPLETE. Existing tokens and application data were retained.")
    print("Double-click START_NICHE.bat; for login use DEMO_LOGIN.bat.")


def port_busy(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            return True
    return False


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def atomic_json(path, data):
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def stop_requested(run_id):
    data = read_json(STOP)
    return isinstance(data, dict) and data.get("run_id") == run_id


def check_children(children):
    for label, child in children:
        if child.poll() is not None:
            raise RuntimeError(f"{label} stopped (exit {child.returncode}). See this terminal.")


def wait_http(url, children, run_id, timeout=120):
    until = time.monotonic() + timeout
    # Bypass proxy configuration for loopback. Do not follow an external redirect.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    while time.monotonic() < until:
        check_children(children)
        if stop_requested(run_id):
            raise InterruptedError("Stop requested.")
        try:
            with opener.open(url, timeout=2) as response:
                if response.status == 200:
                    if url == BACKEND + "/health":
                        return json.loads(response.read()) == {"status": "ok", "contract_version": "2.0"}
                    return True
        except (OSError, ValueError):
            pass
        time.sleep(0.4)
    return False


def stop_child(child):
    if child.poll() is not None:
        return
    try:
        if os.name == "nt":
            child.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            child.terminate()
        child.wait(timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        # Only terminate a child process created by this run, never an arbitrary port owner.
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)


def start():
    require_files((ROOT / "app.py", *DATA_FILES, SESSIONS, APP_DB))
    LOCAL.mkdir(exist_ok=True)
    run_id = uuid.uuid4().hex
    children = []
    # Exclusive create; never silently take over another active launcher.
    try:
        with LOCK.open("x", encoding="utf-8") as f:
            json.dump({"run_id": run_id, "pid": os.getpid()}, f)
    except FileExistsError:
        raise RuntimeError("A demo launcher is already marked active. Run STOP_NICHE.bat. "
                           "If the old window crashed, verify no demo processes remain before removing .env.niche_launcher/run.json.")
    try:
        busy = [str(p) for p in (8000, 8502) if port_busy(p)]
        if busy:
            raise RuntimeError("Port already in use: " + ", ".join(busy) +
                               ". Stop the existing server manually; launcher will not terminate it.")
        env = local_env()
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        def launch(label, args):
            p = subprocess.Popen([sys.executable, *args], cwd=ROOT, env=env, creationflags=flags)
            children.append((label, p))
        launch("Backend", ["-m", "uvicorn", "api.read_api:app", "--host", "127.0.0.1",
                           "--port", "8000", "--no-access-log"])
        if not wait_http(BACKEND + "/health", children, run_id):
            raise RuntimeError("Backend health check failed. See this terminal.")
        print("PASS Backend health (contract 2.0).", flush=True)
        launch("Streamlit", ["-m", "streamlit", "run", "app.py",
                             "--server.address", "127.0.0.1", "--server.port", "8502",
                             "--server.headless", "true", "--browser.gatherUsageStats", "false"])
        if not wait_http(FRONTEND + "/_stcore/health", children, run_id):
            raise RuntimeError("Streamlit health check failed. See this terminal.")
        print(f"NICHE ready: {FRONTEND}\nKeep this window open. Use STOP_NICHE.bat to stop.", flush=True)
        webbrowser.open(FRONTEND)
        while not stop_requested(run_id):
            check_children(children)
            time.sleep(0.4)
    except (KeyboardInterrupt, InterruptedError):
        print("Stopping NICHE...")
    finally:
        for _, child in reversed(children):
            try:
                stop_child(child)
            except Exception as exc:
                print(f"Could not stop a launcher child ({type(exc).__name__}); inspect manually.", file=sys.stderr)
        # Only remove the marker belonging to this process.
        data = read_json(LOCK)
        if isinstance(data, dict) and data.get("run_id") == run_id:
            LOCK.unlink(missing_ok=True)
        if stop_requested(run_id):
            STOP.unlink(missing_ok=True)
        print("Launcher finished.")


def stop():
    data = read_json(LOCK)
    if not isinstance(data, dict) or not isinstance(data.get("run_id"), str):
        print("No managed NICHE launcher is running. Manually started servers must be stopped manually.")
        return
    atomic_json(STOP, {"run_id": data["run_id"]})
    print("Stop requested. Wait for the START_NICHE window to finish.")


def demo_login():
    require_files((SESSIONS,))
    options = [
        ("USR-001", "MCH-018 Accountant"),
        ("USR-002", "MCH-018 Owner"),
        ("USR-003", "MCH-018 independent Owner"),
        ("USR-004", "MCH-011 Accountant"),
        ("USR-005", "MCH-011 Owner"),
        ("USR-006", "MCH-011 independent Owner"),
        ("USR-RM-001", "Relationship Manager (consent gated)"),
    ]
    for i, (_, role) in enumerate(options, 1):
        print(f"{i}. {role}")
    choice = input("Select local demo account (1-7): ").strip()
    if choice not in {str(i) for i in range(1, len(options)+1)}:
        raise RuntimeError("Invalid choice.")
    uid, role = options[int(choice)-1]
    sessions = read_json(SESSIONS)
    if not isinstance(sessions, dict):
        raise RuntimeError("Invalid local session file. Contact Dev1; do not share it.")
    valid = []
    now = datetime.now(timezone.utc)
    for token, row in sessions.items():
        if not isinstance(row, dict) or row.get("user_id") != uid:
            continue
        try:
            expiry = datetime.fromisoformat(row["expires_at"])
            if expiry.tzinfo is not None and expiry > now and token.isascii() and 32 <= len(token) <= 128:
                valid.append((expiry, token))
        except (KeyError, ValueError, TypeError):
            continue
    if not valid:
        raise RuntimeError("No valid session for this account. Contact Dev1 for local demo session rotation.")
    if os.name != "nt":
        raise RuntimeError("Clipboard helper is Windows-only.")
    token = max(valid, key=lambda item:item[0])[1]
    # Do not print or write the secret to logs. User explicitly selects local demo account.
    subprocess.run(["clip.exe"], input=token.encode("ascii"), check=True)
    print(f"Local demo token copied for {role}. Paste into Backend Bearer token in Live API mode.")
    print("Clear clipboard after use. Do not paste into chat or screenshots.")


if __name__ == "__main__":
    os.chdir(ROOT)
    actions = {"setup": setup, "start": start, "stop": stop, "login": demo_login}
    try:
        if len(sys.argv) != 2 or sys.argv[1] not in actions:
            raise RuntimeError("Usage: niche_launcher.py setup|start|stop|login")
        actions[sys.argv[1]]()
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        # No request headers/session objects are printed.
        print("ERROR:", exc, file=sys.stderr)
        sys.exit(1)
