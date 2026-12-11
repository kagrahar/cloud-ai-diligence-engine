from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from diligence.domain.schemas import AssessmentState, EvidenceRecord


class SQLiteStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS assessment_states (
                    case_id TEXT PRIMARY KEY,
                    case_version TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS evidence_records (
                    evidence_id TEXT PRIMARY KEY,
                    evidence_json TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    verification_status TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS action_traces (
                    trace_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    case_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    rationale TEXT NOT NULL,
                    arguments_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_ids_json TEXT NOT NULL
                )
                """
            )

    def save_state(self, state: AssessmentState) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO assessment_states (case_id, case_version, state_json)
                VALUES (?, ?, ?)
                ON CONFLICT(case_id) DO UPDATE SET
                    case_version = excluded.case_version,
                    state_json = excluded.state_json,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (state.case_id, state.case_version, state.model_dump_json()),
            )

    def load_state(self, case_id: str) -> AssessmentState:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT state_json FROM assessment_states WHERE case_id = ?",
                (case_id,),
            ).fetchone()
        if row is None:
            raise KeyError(f"Unknown case ID: {case_id}")
        return AssessmentState.model_validate_json(row[0])

    def save_evidence(self, evidence: EvidenceRecord) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO evidence_records
                    (evidence_id, evidence_json, content_hash, verification_status)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(evidence_id) DO NOTHING
                """,
                (
                    evidence.evidence_id,
                    evidence.model_dump_json(),
                    evidence.content_hash,
                    evidence.verification_status.value,
                ),
            )

    def save_action_trace(
        self,
        case_id: str,
        action: str,
        rationale: str,
        arguments: dict,
        result: dict,
        source_ids: tuple[str, ...] = (),
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO action_traces
                    (case_id, action, rationale, arguments_json, result_json, source_ids_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    case_id,
                    action,
                    rationale,
                    json.dumps(arguments, default=str),
                    json.dumps(result, default=str),
                    json.dumps(list(source_ids)),
                ),
            )

    def load_action_traces(self, case_id: str) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT action, rationale, arguments_json, result_json, source_ids_json
                FROM action_traces
                WHERE case_id = ?
                ORDER BY trace_id
                """,
                (case_id,),
            ).fetchall()
        return [
            {
                "action": row[0],
                "rationale": row[1],
                "arguments": json.loads(row[2]),
                "result": json.loads(row[3]),
                "source_ids": json.loads(row[4]),
            }
            for row in rows
        ]

    def get_evidence(self, evidence_id: str) -> EvidenceRecord:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT evidence_json FROM evidence_records WHERE evidence_id = ?",
                (evidence_id,),
            ).fetchone()
        if row is None:
            raise KeyError(f"Unknown evidence ID: {evidence_id}")
        return EvidenceRecord.model_validate_json(row[0])
