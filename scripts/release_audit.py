"""Scan release candidates without printing matched secrets."""
import re
import subprocess
import sys
from pathlib import Path

PATTERNS = {
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "service token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{35,}|sk-(?:proj-)?[A-Za-z0-9_-]{32,})\b"),
    "credential URL": re.compile(r"https?://[^/\s:@]+:[^/\s@]+@"),
    "machine path": re.compile(r"(?i)\b[A-Z]:[\\/]Users[\\/][^\\/\s]+[\\/]"),
    "personal home path": re.compile(r"/(?:Users|home)/[a-zA-Z0-9_.-]+/"),
    "email address": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
}
FORBIDDEN = {".env", ".sqlite", ".sqlite3", ".db", ".log", ".tsbuildinfo"}
TEXT = {".py", ".ts", ".tsx", ".mjs", ".json", ".md", ".yml", ".yaml", ".ps1", ".sh", ".toml", ".html", ".svg", ".txt"}


def main():
    raw = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"])
    paths = sorted(set(p.decode("utf-8") for p in raw.split(b"\0") if p))
    findings = []
    for name in paths:
        path = Path(name)
        if path.name == ".env" or path.suffix.lower() in FORBIDDEN or any(
                part in {".venv", "node_modules", "dist", "internal-reports", ".release-check"} for part in path.parts):
            findings.append((name, 0, "excluded artifact"))
        if path.is_file() and (path.suffix.lower() in TEXT or path.name.startswith(".")):
            for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                for label, pattern in PATTERNS.items():
                    if pattern.search(line):
                        findings.append((name, number, label))
    print(f"Scanned {len(paths)} release candidate files. Findings: {len(findings)}")
    for name, line, label in findings:
        print(f"{name}:{line}: {label}")
    return bool(findings)


if __name__ == "__main__":
    sys.exit(main())
