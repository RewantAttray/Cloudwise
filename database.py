"""
Cloud Database Persistence Layer for CloudWise (Problem 2).

Uses PostgreSQL (Supabase / Neon) when DATABASE_URL is configured in .env,
and falls back to a local SQLite file (cloudwise_local.db) for offline
development and testing. The backend remains completely stateless.
"""

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
_DEFAULT_SQLITE = "/tmp/cloudwise_local.db" if os.getenv("VERCEL") else "cloudwise_local.db"
LOCAL_SQLITE_PATH = os.getenv("LOCAL_SQLITE_PATH", _DEFAULT_SQLITE)


def _is_postgres() -> bool:
    return DATABASE_URL.startswith("postgres://") or DATABASE_URL.startswith("postgresql://")


def _get_connection():
    if _is_postgres():
        import psycopg2
        return psycopg2.connect(DATABASE_URL)
    conn = sqlite3.connect(LOCAL_SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the scenarios table if it does not already exist."""
    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS scenarios (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                workload_json TEXT NOT NULL,
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def save_scenario(name: str, workload: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
    """Save a workload + estimation result and return the stored record."""
    scenario_id = uuid.uuid4().hex[:8]
    created_at = datetime.now(timezone.utc).isoformat()
    workload_json = json.dumps(workload)
    result_json = json.dumps(result)

    conn = _get_connection()
    try:
        cur = conn.cursor()
        placeholder = "%s" if _is_postgres() else "?"
        cur.execute(
            f"INSERT INTO scenarios (id, name, workload_json, result_json, created_at) "
            f"VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})",
            (scenario_id, name, workload_json, result_json, created_at),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "id": scenario_id,
        "name": name,
        "workload": workload,
        "result": result,
        "created_at": created_at,
    }


def list_scenarios() -> List[Dict[str, Any]]:
    """Return all saved scenarios ordered newest first."""
    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, name, workload_json, result_json, created_at "
            "FROM scenarios ORDER BY created_at DESC"
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    scenarios = []
    for row in rows:
        sid, name, w_json, r_json, created_at = row[0], row[1], row[2], row[3], row[4]
        scenarios.append(
            {
                "id": sid,
                "name": name,
                "workload": json.loads(w_json),
                "result": json.loads(r_json),
                "created_at": created_at,
            }
        )
    return scenarios


def get_scenario(scenario_id: str) -> Optional[Dict[str, Any]]:
    """Fetch a single saved scenario by ID, or None if not found."""
    conn = _get_connection()
    try:
        cur = conn.cursor()
        placeholder = "%s" if _is_postgres() else "?"
        cur.execute(
            f"SELECT id, name, workload_json, result_json, created_at "
            f"FROM scenarios WHERE id = {placeholder}",
            (scenario_id,),
        )
        row = cur.fetchone()
    finally:
        conn.close()

    if not row:
        return None

    return {
        "id": row[0],
        "name": row[1],
        "workload": json.loads(row[2]),
        "result": json.loads(row[3]),
        "created_at": row[4],
    }


def delete_scenario(scenario_id: str) -> bool:
    """Delete a saved scenario by ID. Returns True if a row was removed."""
    conn = _get_connection()
    try:
        cur = conn.cursor()
        placeholder = "%s" if _is_postgres() else "?"
        cur.execute(f"DELETE FROM scenarios WHERE id = {placeholder}", (scenario_id,))
        deleted = cur.rowcount > 0
        conn.commit()
        return deleted
    finally:
        conn.close()


def get_db_backend_name() -> str:
    """Return human-readable database backend name for diagnostics."""
    return "postgresql" if _is_postgres() else "sqlite-local-fallback"
