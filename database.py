"""SQLite async database for task tracking and result storage."""

import json
import aiosqlite
from pathlib import Path
from datetime import datetime

DATABASE_PATH = Path(__file__).parent / "rdagent.db"


async def init_db():
    """Initialize the database and create tables if they don't exist."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                agent_name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                source_file TEXT,
                result_json TEXT,
                errors TEXT,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP
            )
        """)
        await db.commit()


async def save_task(task_id: str, agent_name: str, source_file: str = ""):
    """Create a new task record."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO tasks (task_id, agent_name, status, source_file) VALUES (?, ?, ?, ?)",
            (task_id, agent_name, "pending", source_file)
        )
        await db.commit()


async def update_task(task_id: str, status: str, result: dict = None,
                      errors: list = None, metadata: dict = None):
    """Update a task with results."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """UPDATE tasks 
               SET status = ?, result_json = ?, errors = ?, metadata = ?, completed_at = ?
               WHERE task_id = ?""",
            (
                status,
                json.dumps(result) if result else None,
                json.dumps(errors) if errors else None,
                json.dumps(metadata) if metadata else None,
                datetime.now().isoformat() if status in ("completed", "failed") else None,
                task_id,
            )
        )
        await db.commit()


async def get_task(task_id: str) -> dict | None:
    """Get a task by ID."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM tasks WHERE task_id = ?", (task_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if row is None:
                return None
            task = dict(row)
            # Parse JSON fields
            if task.get("result_json"):
                task["result"] = json.loads(task["result_json"])
            else:
                task["result"] = None
            if task.get("errors"):
                task["errors"] = json.loads(task["errors"])
            else:
                task["errors"] = []
            if task.get("metadata"):
                task["metadata"] = json.loads(task["metadata"])
            else:
                task["metadata"] = {}
            # Remove raw JSON field
            task.pop("result_json", None)
            return task


async def get_all_tasks(limit: int = 50) -> list[dict]:
    """Get recent tasks."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT task_id, agent_name, status, source_file, created_at, completed_at "
            "FROM tasks ORDER BY created_at DESC LIMIT ?",
            (limit,)
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
