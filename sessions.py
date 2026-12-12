"""Small local conversation store; no model state or private reasoning is saved."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

DB_PATH = Path("/sessions/chats.sqlite3")
UNFINISHED = "No reply has been saved yet. If the request was interrupted, send your question again."


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class ChatStore:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DB_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise RuntimeError("Unsupported chat database version. Use a compatible app version.")
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS chats (
                id TEXT PRIMARY KEY, title TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS turns (
                id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                question TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '',
                trace TEXT NOT NULL DEFAULT '[]', error TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS turns_by_chat ON turns(chat_id, id)")
            db.execute("PRAGMA user_version=1")

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    def create_chat(self):
        chat_id, now = uuid4().hex, timestamp()
        with self.connection() as db:
            db.execute("INSERT INTO chats VALUES (?, ?, ?, ?)", (chat_id, "New chat", now, now))
        return chat_id

    def list_chats(self):
        with self.connection() as db:
            return [dict(row) for row in db.execute("SELECT * FROM chats ORDER BY updated_at DESC, id")]

    def get_chat(self, chat_id):
        with self.connection() as db:
            row = db.execute("SELECT * FROM chats WHERE id=?", (chat_id,)).fetchone()
        return dict(row) if row else None

    def rename_chat(self, chat_id, title):
        title = " ".join(title.split())
        if not 1 <= len(title) <= 80:
            raise ValueError("Chat titles must contain 1–80 characters.")
        with self.connection() as db:
            if not db.execute("UPDATE chats SET title=?, updated_at=? WHERE id=?",
                              (title, timestamp(), chat_id)).rowcount:
                raise LookupError("This chat no longer exists.")

    def delete_chat(self, chat_id):
        with self.connection() as db:
            db.execute("DELETE FROM chats WHERE id=?", (chat_id,))

    def clear(self):
        """Erase saved chats and reclaim SQLite pages; callers must stop the app first."""
        with self.connection() as db:
            db.execute("PRAGMA secure_delete=ON")
            count = db.execute("SELECT COUNT(*) FROM chats").fetchone()[0]
            db.execute("DELETE FROM chats")
        # Preserve the AUTOINCREMENT high-water mark to reject old in-flight replies.
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            db.execute("VACUUM")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return count

    def start_turn(self, chat_id, question):
        if not question.strip() or len(question) > 1000:
            raise ValueError("Enter a question of 1–1000 characters.")
        with self.connection() as db:
            if not db.execute("SELECT 1 FROM chats WHERE id=?", (chat_id,)).fetchone():
                raise LookupError("This chat no longer exists.")
            turn_id = db.execute("INSERT INTO turns(chat_id, question, error) VALUES (?, ?, ?)",
                                 (chat_id, question, UNFINISHED)).lastrowid
            db.execute("""UPDATE chats SET updated_at=?,
                title=CASE WHEN title='New chat' THEN ? ELSE title END WHERE id=?""",
                       (timestamp(), " ".join(question.split())[:60], chat_id))
        return turn_id

    def finish_turn(self, turn_id, answer, trace, error=None):
        # Only the rendered answer/trace enter this API, never raw AI messages.
        with self.connection() as db:
            row = db.execute("SELECT chat_id FROM turns WHERE id=?", (turn_id,)).fetchone()
            if not row:
                raise LookupError("The chat was deleted before the reply could be saved.")
            db.execute("UPDATE turns SET answer=?, trace=?, error=? WHERE id=?",
                       (answer, json.dumps(trace, ensure_ascii=False), error, turn_id))
            db.execute("UPDATE chats SET updated_at=? WHERE id=?", (timestamp(), row["chat_id"]))

    def load_turns(self, chat_id):
        with self.connection() as db:
            rows = db.execute("SELECT * FROM turns WHERE chat_id=? ORDER BY id", (chat_id,)).fetchall()
        return [{**dict(row), "trace": json.loads(row["trace"])} for row in rows]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Manage the local conversation database.")
    parser.add_argument("--clear", action="store_true", required=True,
                        help="Permanently remove every saved conversation. Stop the app first.")
    parser.parse_args()
    print(f"Deleted {ChatStore().clear()} saved chats. The conversation database is empty.")
