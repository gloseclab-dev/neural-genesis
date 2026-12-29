"""Install and run the local laboratory. No credentials are required."""
import argparse
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(args, cwd=ROOT):
    subprocess.run([str(a) for a in args], cwd=cwd, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-install", action="store_true", help="Use existing dependencies only")
    parser.add_argument("--install", action="store_true", help="Refresh dependencies before starting")
    args = parser.parse_args()
    if args.skip_install and args.install:
        parser.error("--skip-install and --install cannot be combined")
    if sys.version_info < (3, 11):
        raise SystemExit("Python 3.11 or newer is required.")
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        raise SystemExit("Install Node.js 20.19+ or 22.12+ and npm first.")
    version = subprocess.check_output([node, "--version"], text=True).strip().lstrip("v")
    major, minor, *_ = map(int, version.split("."))
    if not ((major == 20 and minor >= 19) or (major == 22 and minor >= 12) or major > 22):
        raise SystemExit(f"Unsupported Node.js {version}. Use 20.19+ or 22.12+.")
    vite = FRONTEND / "node_modules/vite/bin/vite.js"
    if args.skip_install and (not PYTHON.exists() or not vite.exists()):
        raise SystemExit("Dependencies are missing. Run without --skip-install first.")
    if not PYTHON.exists():
        run([sys.executable, "-m", "venv", VENV])
    marker = VENV / ".neural-genesis-installed"
    if not args.skip_install and (args.install or not marker.exists()):
        run([PYTHON, "-m", "pip", "install", "-e", "."])
        marker.touch()
    if not args.skip_install and (args.install or not vite.exists()):
        run([npm, "ci"], FRONTEND)
    run([PYTHON, "-c", "import neural_genesis, fastapi, numpy, uvicorn"])
    if not vite.exists():
        raise SystemExit("Frontend dependencies are missing. Run with --install.")
    processes = []
    for port in (8000, 5173):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError as exc:
                raise SystemExit(f"Port {port} is already in use. Stop the existing service first.") from exc
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    try:
        backend = subprocess.Popen([str(PYTHON), "-m", "uvicorn", "neural_genesis.api.app:app",
                                    "--host", "127.0.0.1", "--port", "8000"], cwd=ROOT, creationflags=flags)
        processes.append(backend)
        for _ in range(100):
            if backend.poll() is not None:
                raise RuntimeError("Backend exited. Check whether port 8000 is in use.")
            try:
                with urlopen("http://127.0.0.1:8000/api/health", timeout=.3) as response:
                    if response.status == 200:
                        break
            except (URLError, TimeoutError):
                time.sleep(.1)
        else:
            raise RuntimeError("Backend did not become ready.")
        frontend = subprocess.Popen([node, str(vite), "--host", "127.0.0.1", "--port", "5173",
                                     "--strictPort"], cwd=FRONTEND, creationflags=flags)
        processes.append(frontend)
        print("Open http://127.0.0.1:5173 . Press Ctrl+C to stop both services.", flush=True)
        while all(p.poll() is None for p in processes):
            time.sleep(.5)
        raise RuntimeError("A service stopped. Check the output above and available ports.")
    except KeyboardInterrupt:
        print("\nStopping local services.")
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                try:
                    if os.name == "nt":
                        process.send_signal(signal.CTRL_BREAK_EVENT)
                    else:
                        process.terminate()
                except (OSError, ProcessLookupError):
                    process.terminate()
        for process in reversed(processes):
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from exc
