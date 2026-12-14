"""Persistent checkpoints for R3 assessment runs (SQLite).

Every graph step appends a full JSON snapshot of the typed AssessmentRun. The latest snapshot is the
resume point after an interruption and the record the human reviewer acts on.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3

from diligence.agents.state import AssessmentRun


class RunStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS r3_checkpoints (
                    checkpoint_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    case_id TEXT NOT NULL,
                    case_version TEXT NOT NULL,
                    node TEXT NOT NULL,
                    status TEXT NOT NULL,
                    run_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def save(self, run: AssessmentRun, node: str) -> int:
        with sqlite3.connect(self.db_path) as connection:
            cursor = connection.execute(
                "INSERT INTO r3_checkpoints (case_id, case_version, node, status, run_json) VALUES (?, ?, ?, ?, ?)",
                (run.request.case_id, run.request.case_version, node, run.status, run.model_dump_json()),
            )
            return int(cursor.lastrowid)

    def latest(self, case_id: str) -> AssessmentRun:
        with sqlite3.connect(self.db_path) as connection:
            row = connection.execute(
                "SELECT run_json FROM r3_checkpoints WHERE case_id = ? ORDER BY checkpoint_id DESC LIMIT 1",
                (case_id,),
            ).fetchone()
        if row is None:
            raise KeyError(f"no checkpoint for case {case_id}")
        return AssessmentRun.model_validate_json(row[0])

    def case_ids(self) -> list[str]:
        """Case IDs, most recently updated first."""
        with sqlite3.connect(self.db_path) as connection:
            rows = connection.execute(
                "SELECT case_id, MAX(checkpoint_id) AS last FROM r3_checkpoints GROUP BY case_id ORDER BY last DESC"
            ).fetchall()
        return [row[0] for row in rows]

    def versions(self, case_id: str) -> list[AssessmentRun]:
        """The latest snapshot of every version of a case, oldest version first."""
        with sqlite3.connect(self.db_path) as connection:
            rows = connection.execute(
                "SELECT run_json FROM r3_checkpoints WHERE checkpoint_id IN ("
                "SELECT MAX(checkpoint_id) FROM r3_checkpoints WHERE case_id = ? GROUP BY case_version) "
                "ORDER BY checkpoint_id", (case_id,),
            ).fetchall()
        return [AssessmentRun.model_validate_json(row[0]) for row in rows]

    def history(self, case_id: str) -> list[tuple[int, str, str, str]]:
        with sqlite3.connect(self.db_path) as connection:
            return connection.execute(
                "SELECT checkpoint_id, case_version, node, status FROM r3_checkpoints WHERE case_id = ? "
                "ORDER BY checkpoint_id", (case_id,),
            ).fetchall()
