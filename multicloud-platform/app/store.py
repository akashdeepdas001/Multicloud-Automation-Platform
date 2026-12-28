"""SQLite persistence: deployments plus an append-only audit log."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS deployments(
                    id TEXT PRIMARY KEY, spec TEXT, status TEXT, cost INTEGER,
                    requested_by TEXT, approved_by TEXT, log TEXT);
                CREATE TABLE IF NOT EXISTS audit(
                    ts TEXT, actor TEXT, action TEXT, deployment_id TEXT);
            """)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def add(self, dep_id, spec, status, cost, user):
        with self._db() as db:
            db.execute("INSERT INTO deployments VALUES(?,?,?,?,?,?,?)",
                       (dep_id, json.dumps(spec), status, cost, user, None, ""))

    def get(self, dep_id):
        with self._db() as db:
            row = db.execute("SELECT * FROM deployments WHERE id=?", (dep_id,)).fetchone()
        return {**dict(row), "spec": json.loads(row["spec"])} if row else None

    def list(self):
        with self._db() as db:
            rows = db.execute("SELECT * FROM deployments ORDER BY rowid DESC").fetchall()
        return [{**dict(r), "spec": json.loads(r["spec"])} for r in rows]

    def update(self, dep_id, **fields):
        cols = ", ".join(f"{k}=?" for k in fields)  # keys come from our code only
        with self._db() as db:
            db.execute(f"UPDATE deployments SET {cols} WHERE id=?", (*fields.values(), dep_id))

    def transition(self, dep_id, allowed: tuple, new: str) -> bool:
        """Atomic status change, so two clicks can't apply or destroy twice."""
        marks = ",".join("?" * len(allowed))
        with self._db() as db:
            cur = db.execute(f"UPDATE deployments SET status=? WHERE id=? AND status IN ({marks})",
                             (new, dep_id, *allowed))
        return cur.rowcount == 1

    def record(self, actor, action, dep_id):
        with self._db() as db:
            db.execute("INSERT INTO audit VALUES(?,?,?,?)",
                       (datetime.now(timezone.utc).isoformat(timespec="seconds"), actor, action, dep_id))

    def audit(self):
        with self._db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM audit ORDER BY rowid DESC LIMIT 200")]
