"""State manager for pipeline DAG execution."""

import sqlite3
import json
import os

DB_PATH = ".state/run.db"

def init_db():
    os.makedirs(".state", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS stages (
            stage_name TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            stage_hash TEXT,
            metadata TEXT
        )
    """)
    conn.commit()
    conn.close()

def record_stage(stage_name: str, status: str, stage_hash: str = "", metadata: dict = None):
    init_db()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    meta_json = json.dumps(metadata or {})
    cur.execute("""
        INSERT OR REPLACE INTO stages (stage_name, status, stage_hash, metadata)
        VALUES (?, ?, ?, ?)
    """, (stage_name, status, stage_hash, meta_json))
    conn.commit()
    conn.close()

def get_completed_stages():
    if not os.path.exists(DB_PATH):
        return {}
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT stage_name, status, stage_hash FROM stages WHERE status = 'SUCCESS'")
    rows = cur.fetchall()
    conn.close()
    return {r[0]: {"status": r[1], "hash": r[2]} for r in rows}
