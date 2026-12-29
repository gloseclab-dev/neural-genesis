"""Local research records only. Provider settings and credentials never enter this store."""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

KINDS = ("discoveries", "lineage", "experiments", "reports")
LIMITS = {"discoveries": 2000, "lineage": 3000, "experiments": 100, "reports": 100}


class ResearchStore:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("NEURAL_GENESIS_RESEARCH_DB", "neural-genesis-research.sqlite3"))
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS records (kind TEXT, id TEXT, payload TEXT NOT NULL, "
                       "PRIMARY KEY(kind,id))")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=.05)
        db.execute("PRAGMA secure_delete=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def put(self, kind, records):
        if kind not in KINDS:
            raise ValueError("Unknown research category")
        with self.connect() as db:
            db.executemany("INSERT OR REPLACE INTO records(kind,id,payload) VALUES(?,?,?)",
                           [(kind, str(key), json.dumps(value, allow_nan=False)) for key, value in records])
            db.execute("DELETE FROM records WHERE kind=? AND rowid NOT IN "
                       "(SELECT rowid FROM records WHERE kind=? ORDER BY rowid DESC LIMIT ?)",
                       (kind, kind, LIMITS[kind]))

    def export(self):
        result = {kind: [] for kind in KINDS}
        with self.connect() as db:
            for kind, payload in db.execute("SELECT kind,payload FROM records ORDER BY rowid"):
                if kind in result:
                    result[kind].append(json.loads(payload))
        return result

    def clear(self):
        with self.connect() as db:
            db.execute("DELETE FROM records")


def session_id():
    return uuid4().hex
