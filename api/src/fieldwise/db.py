"""SQLite persistence (ADR 0007). One short-lived connection per operation."""

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fieldwise.checks import CheckResult
from fieldwise.fields import FieldDefinition, FieldOutput

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id          TEXT PRIMARY KEY,
    state       TEXT NOT NULL,            -- pending | processing | ready_for_review | confirmed
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS field_definitions (
    run_id              TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    position            INTEGER NOT NULL,
    name                TEXT NOT NULL,
    type                TEXT NOT NULL,
    description         TEXT NOT NULL,
    required            INTEGER NOT NULL,
    pattern             TEXT,
    allowed_values_json TEXT,
    PRIMARY KEY (run_id, name)
);

CREATE TABLE IF NOT EXISTS documents (
    id            TEXT PRIMARY KEY,
    run_id        TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    position      INTEGER NOT NULL,
    filename      TEXT NOT NULL,
    stored_path   TEXT NOT NULL,
    page_count    INTEGER NOT NULL,
    state         TEXT NOT NULL,          -- pending | processing | done | failed
    error         TEXT,
    model         TEXT,
    input_tokens  INTEGER,
    output_tokens INTEGER,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS documents_run ON documents(run_id, position);

CREATE TABLE IF NOT EXISTS extracted_values (
    document_id         TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    field_name          TEXT NOT NULL,
    value_json          TEXT,
    original_value_json TEXT,
    page                INTEGER,
    source_text         TEXT,
    PRIMARY KEY (document_id, field_name)
);
"""


# Applied in order after SCHEMA (the ticket 01 baseline); PRAGMA user_version records progress.
MIGRATIONS: list[list[str]] = [
    # 1 — ticket 02: statuses from the type check
    [
        "ALTER TABLE extracted_values ADD COLUMN status TEXT",
        "ALTER TABLE extracted_values ADD COLUMN status_detail TEXT",
    ],
    # 2 — ticket 03: `page` becomes where the source text was found; keep the model's page
    ["ALTER TABLE extracted_values ADD COLUMN original_page INTEGER"],
    # 3 — ticket 04: which fields were asked for again in the retry call
    ["ALTER TABLE extracted_values ADD COLUMN retried INTEGER NOT NULL DEFAULT 0"],
    # 4 — ticket 06: review (ADR 0020): edits, model snapshot for revert, selection, confirm
    [
        "ALTER TABLE extracted_values ADD COLUMN edited INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE extracted_values ADD COLUMN model_value_json TEXT",
        "ALTER TABLE extracted_values ADD COLUMN model_status TEXT",
        "ALTER TABLE extracted_values ADD COLUMN model_status_detail TEXT",
        "UPDATE extracted_values SET model_value_json = value_json, model_status = status,"
        " model_status_detail = status_detail",
        "ALTER TABLE field_definitions ADD COLUMN included INTEGER NOT NULL DEFAULT 1",
        "ALTER TABLE runs ADD COLUMN confirmed_at TEXT",
        """CREATE TABLE edits (
            id                   INTEGER PRIMARY KEY,
            document_id          TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            field_name           TEXT NOT NULL,
            model_value_json     TEXT,      -- what the model returned, as printed
            input_json           TEXT,      -- what the reviewer typed (null for a revert)
            corrected_value_json TEXT,      -- normalized result
            status               TEXT NOT NULL,
            reverted             INTEGER NOT NULL DEFAULT 0,
            created_at           TEXT NOT NULL
        )""",
        "CREATE INDEX edits_document ON edits(document_id)",
    ],
    # 5 — ticket 08: table fields carry their sub-field definitions (ADR 0022)
    ["ALTER TABLE field_definitions ADD COLUMN sub_fields_json TEXT"],
    # 6 — ticket 09: what the document's model calls cost in USD; NULL if unknown (ADR 0023)
    ["ALTER TABLE documents ADD COLUMN cost_usd REAL"],
]


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


@dataclass(frozen=True)
class RunSnapshot:
    """A run, its field definitions, documents, and values, read in one transaction."""

    run: sqlite3.Row
    fields: list[FieldDefinition]
    documents: list[sqlite3.Row]
    values: dict[str, dict[str, sqlite3.Row]]  # document_id -> field_name -> row
    included: dict[str, bool]  # field selection (ADR 0020)


@dataclass(frozen=True)
class CellChange:
    """One reviewed cell: an edit (with its check result) or a revert (check is None)."""

    document_id: str
    field: str
    input: Any
    check: CheckResult | None


def _field_definition(r: sqlite3.Row) -> FieldDefinition:
    return FieldDefinition(
        name=r["name"],
        type=r["type"],
        description=r["description"],
        required=bool(r["required"]),
        pattern=r["pattern"],
        allowed_values=json.loads(r["allowed_values_json"]) if r["allowed_values_json"] else None,
        sub_fields=json.loads(r["sub_fields_json"]) if r["sub_fields_json"] else None,
    )


class Database:
    def __init__(self, path: Path):
        self.path = path

    def snapshot(self, run_id: str) -> RunSnapshot | None:
        """Consistent read for API responses: the worker may be writing concurrently."""
        with self.connect() as conn:
            conn.execute("BEGIN")  # one read transaction = one WAL snapshot
            run = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if run is None:
                return None
            fields = conn.execute(
                "SELECT * FROM field_definitions WHERE run_id = ? ORDER BY position", (run_id,)
            ).fetchall()
            documents = conn.execute(
                "SELECT * FROM documents WHERE run_id = ? ORDER BY position", (run_id,)
            ).fetchall()
            rows = conn.execute(
                "SELECT v.* FROM extracted_values v JOIN documents d ON d.id = v.document_id"
                " WHERE d.run_id = ?",
                (run_id,),
            ).fetchall()
        values: dict[str, dict[str, sqlite3.Row]] = {}
        for r in rows:
            values.setdefault(r["document_id"], {})[r["field_name"]] = r
        return RunSnapshot(
            run,
            [_field_definition(f) for f in fields],
            documents,
            values,
            {f["name"]: bool(f["included"]) for f in fields},
        )

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def init(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA)
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            for target, statements in enumerate(MIGRATIONS[version:], start=version + 1):
                for statement in statements:
                    conn.execute(statement)
                conn.execute(f"PRAGMA user_version = {target}")

    # --- runs ---------------------------------------------------------------

    def create_run(
        self,
        run_id: str,
        fields: list[FieldDefinition],
        documents: list[dict[str, Any]],
    ) -> None:
        ts = now()
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO runs (id, state, created_at, updated_at) VALUES (?, 'pending', ?, ?)",
                (run_id, ts, ts),
            )
            conn.executemany(
                "INSERT INTO field_definitions (run_id, position, name, type, description,"
                " required, pattern, allowed_values_json, sub_fields_json)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        run_id,
                        i,
                        f.name,
                        f.type.value,
                        f.description,
                        int(f.required),
                        f.pattern,
                        json.dumps(f.allowed_values) if f.allowed_values is not None else None,
                        json.dumps([s.model_dump(mode="json") for s in f.sub_fields])
                        if f.sub_fields is not None
                        else None,
                    )
                    for i, f in enumerate(fields)
                ],
            )
            conn.executemany(
                "INSERT INTO documents (id, run_id, position, filename, stored_path, page_count,"
                " state, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
                [
                    (
                        d["id"],
                        run_id,
                        i,
                        d["filename"],
                        d["stored_path"],
                        d["page_count"],
                        ts,
                        ts,
                    )
                    for i, d in enumerate(documents)
                ],
            )

    def get_run(self, run_id: str) -> sqlite3.Row | None:
        with self.connect() as conn:
            return conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()

    def set_run_state(self, run_id: str, state: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE runs SET state = ?, updated_at = ? WHERE id = ?", (state, now(), run_id)
            )

    def list_runs(self, limit: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT r.id, r.state, r.created_at, r.updated_at,
                       COUNT(d.id) AS total,
                       SUM(d.state IN ('done', 'failed')) AS completed,
                       SUM(d.state = 'failed') AS failed,
                       CASE WHEN SUM(d.state = 'done' AND d.cost_usd IS NULL) > 0 THEN NULL
                            ELSE COALESCE(SUM(CASE WHEN d.state = 'done' THEN d.cost_usd END), 0)
                       END AS cost_usd,
                       (SELECT COUNT(*) FROM field_definitions f WHERE f.run_id = r.id)
                           AS field_count,
                       (SELECT d2.filename FROM documents d2 WHERE d2.run_id = r.id
                        ORDER BY d2.position LIMIT 1) AS first_filename
                FROM runs r LEFT JOIN documents d ON d.run_id = r.id
                GROUP BY r.id
                ORDER BY r.created_at DESC, r.rowid DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "state": r["state"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
                "progress": {
                    "total": r["total"],
                    "completed": r["completed"] or 0,
                    "failed": r["failed"] or 0,
                },
                "field_count": r["field_count"],
                "cost_usd": r["cost_usd"],  # same rule as the run's usage (ADR 0023)
                "first_filename": r["first_filename"],
            }
            for r in rows
        ]

    def delete_run(self, run_id: str) -> str:
        """Delete a run's rows (cascading). Returns "deleted", "not_found", or "in_progress".

        A run that is being processed can't be deleted; the check and the delete are one
        statement, so the worker can't start it in between.
        """
        with self.connect() as conn:
            deleted = conn.execute(
                "DELETE FROM runs WHERE id = ? AND state != 'processing'", (run_id,)
            ).rowcount
            if deleted:
                return "deleted"
            exists = conn.execute("SELECT 1 FROM runs WHERE id = ?", (run_id,)).fetchone()
            return "in_progress" if exists else "not_found"

    # --- review (ADR 0020) ---------------------------------------------------

    def apply_review(
        self, run_id: str, changes: list[CellChange], selection: dict[str, bool]
    ) -> str:
        """Apply edits, reverts and field selection atomically, only while the run is
        `ready_for_review`. Returns "ok" or the run's blocking state ("missing" if gone)."""
        ts = now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")  # state check and writes in one transaction
            run = conn.execute("SELECT state FROM runs WHERE id = ?", (run_id,)).fetchone()
            if run is None:
                return "missing"
            if run["state"] != "ready_for_review":
                return run["state"]
            for change in changes:
                row = conn.execute(
                    "SELECT * FROM extracted_values WHERE document_id = ? AND field_name = ?",
                    (change.document_id, change.field),
                ).fetchone()
                if change.check is None:  # revert to the model's value
                    value_json, status, detail = (
                        row["model_value_json"],
                        row["model_status"],
                        row["model_status_detail"],
                    )
                    edited = 0
                else:
                    value_json = json.dumps(change.check.value)
                    status, detail = change.check.status.value, change.check.detail
                    edited = 1
                conn.execute(
                    "UPDATE extracted_values SET value_json = ?, status = ?, status_detail = ?,"
                    " edited = ? WHERE document_id = ? AND field_name = ?",
                    (value_json, status, detail, edited, change.document_id, change.field),
                )
                conn.execute(
                    "INSERT INTO edits (document_id, field_name, model_value_json, input_json,"
                    " corrected_value_json, status, reverted, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        change.document_id,
                        change.field,
                        row["original_value_json"],
                        json.dumps(change.input) if change.check is not None else None,
                        value_json,
                        status,
                        int(change.check is None),
                        ts,
                    ),
                )
            for name, included in selection.items():
                conn.execute(
                    "UPDATE field_definitions SET included = ? WHERE run_id = ? AND name = ?",
                    (int(included), run_id, name),
                )
            if changes or selection:
                conn.execute("UPDATE runs SET updated_at = ? WHERE id = ?", (ts, run_id))
            return "ok"

    def confirm_run(self, run_id: str) -> str:
        """`ready_for_review` → `confirmed`. Returns "ok", "no_fields", or the blocking state."""
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            run = conn.execute("SELECT state FROM runs WHERE id = ?", (run_id,)).fetchone()
            if run is None:
                return "missing"
            if run["state"] != "ready_for_review":
                return run["state"]
            included = conn.execute(
                "SELECT COUNT(*) FROM field_definitions WHERE run_id = ? AND included = 1",
                (run_id,),
            ).fetchone()[0]
            if not included:
                return "no_fields"
            ts = now()
            conn.execute(
                "UPDATE runs SET state = 'confirmed', confirmed_at = ?, updated_at = ?"
                " WHERE id = ?",
                (ts, ts, run_id),
            )
            return "ok"

    def list_edits(self, run_id: str) -> list[sqlite3.Row]:
        with self.connect() as conn:
            return conn.execute(
                "SELECT e.*, d.filename FROM edits e JOIN documents d ON d.id = e.document_id"
                " WHERE d.run_id = ? ORDER BY e.id",
                (run_id,),
            ).fetchall()

    def run_ids_in_states(self, states: tuple[str, ...]) -> list[str]:
        marks = ",".join("?" * len(states))
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT id FROM runs WHERE state IN ({marks}) ORDER BY created_at", states
            ).fetchall()
        return [r["id"] for r in rows]

    def get_field_definitions(self, run_id: str) -> list[FieldDefinition]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM field_definitions WHERE run_id = ? ORDER BY position", (run_id,)
            ).fetchall()
        return [_field_definition(r) for r in rows]

    # --- documents ----------------------------------------------------------

    def get_documents(self, run_id: str) -> list[sqlite3.Row]:
        with self.connect() as conn:
            return conn.execute(
                "SELECT * FROM documents WHERE run_id = ? ORDER BY position", (run_id,)
            ).fetchall()

    def set_document_state(self, document_id: str, state: str, error: str | None = None) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE documents SET state = ?, error = ?, updated_at = ? WHERE id = ?",
                (state, error, now(), document_id),
            )

    def fail_interrupted_documents(self, message: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE documents SET state = 'failed', error = ?, updated_at = ?"
                " WHERE state = 'processing'",
                (message, now()),
            )

    def save_extraction(
        self,
        document_id: str,
        values: dict[str, tuple[FieldOutput, CheckResult]],
        retried: set[str],
        model: str,
        input_tokens: int,
        output_tokens: int,
        cost_usd: float | None,
    ) -> None:
        """Persist one checked value per defined field and mark the document done, atomically.

        `value_json` holds the normalized value and `page` where the source text was found;
        `original_value_json` and `original_page` are what the model returned.
        """
        with self.connect() as conn:
            conn.execute("DELETE FROM extracted_values WHERE document_id = ?", (document_id,))
            conn.executemany(
                "INSERT INTO extracted_values (document_id, field_name, value_json,"
                " original_value_json, page, original_page, source_text, status, status_detail,"
                " retried, model_value_json, model_status, model_status_detail)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        document_id,
                        name,
                        json.dumps(check.value),
                        json.dumps(raw.value),
                        check.page,
                        raw.page,
                        raw.source_text,
                        check.status.value,
                        check.detail,
                        int(name in retried),
                        json.dumps(check.value),
                        check.status.value,
                        check.detail,
                    )
                    for name, (raw, check) in values.items()
                ],
            )
            conn.execute(
                "UPDATE documents SET state = 'done', error = NULL, model = ?, input_tokens = ?,"
                " output_tokens = ?, cost_usd = ?, updated_at = ? WHERE id = ?",
                (model, input_tokens, output_tokens, cost_usd, now(), document_id),
            )
