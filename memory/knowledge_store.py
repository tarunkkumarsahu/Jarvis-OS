"""Local SQLite knowledge memory with full-text retrieval and a safe LIKE fallback."""
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_TOKEN_RE = re.compile(r"[\\w-]{2,}", re.UNICODE)
_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "these", "those",
    "what", "which", "when", "where", "why", "how", "tell", "show", "give",
    "about", "please", "could", "would", "should", "have", "has", "had",
    "are", "was", "were", "been", "being", "is", "am", "be", "do", "does",
    "did", "can", "you", "your", "yours", "our", "ours", "their", "them",
    "they", "she", "her", "his", "him", "its", "not", "but", "into", "onto",
    "then", "than", "also", "just", "some", "any", "all", "many", "much",
    "more", "most", "very", "me", "my", "mine", "i", "we", "us", "a", "an",
    "to", "of", "in", "on", "at", "by", "as", "or", "if", "hai", "hain",
    "tha", "thi", "the", "ka", "ki", "ke", "ko", "kya", "kaise", "mujhe",
    "mere", "mera", "meri", "hum", "ham", "aur", "ab", "ye", "vo", "woh",
    "iska", "uska", "bata", "bta", "karo", "kar",
}


def _query_tokens(query: str) -> list[str]:
    return [
        token for token in dict.fromkeys(_TOKEN_RE.findall(query.lower()))
        if token not in _STOPWORDS
    ][:12]


class KnowledgeStore:
    """Store durable notes and retrieve relevant entries without a cloud service."""

    def __init__(self, database_path: Path | str, namespace: str = "default"):
        self.database_path = Path(database_path)
        self.namespace = namespace.strip() or "default"
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._fts_enabled = False
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self):
        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge_memories (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        namespace TEXT NOT NULL,
                        category TEXT NOT NULL DEFAULT 'general',
                        content TEXT NOT NULL,
                        tags TEXT NOT NULL DEFAULT '',
                        source TEXT NOT NULL DEFAULT 'user',
                        importance INTEGER NOT NULL DEFAULT 3
                            CHECK(importance BETWEEN 1 AND 5),
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                """)
                connection.execute("""
                    CREATE INDEX IF NOT EXISTS idx_knowledge_namespace_time
                    ON knowledge_memories(namespace, id DESC)
                """)
                try:
                    connection.execute("""
                        CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts
                        USING fts5(memory_id UNINDEXED, content, tags, category)
                    """)
                    self._fts_enabled = True
                    # Rebuild the index when an earlier run could not finish syncing it.
                    connection.execute("""
                        INSERT INTO knowledge_fts(memory_id, content, tags, category)
                        SELECT CAST(k.id AS TEXT), k.content, k.tags, k.category
                        FROM knowledge_memories k
                        WHERE NOT EXISTS (
                            SELECT 1 FROM knowledge_fts f
                            WHERE CAST(f.memory_id AS INTEGER) = k.id
                        )
                    """)
                except sqlite3.OperationalError:
                    # FTS5 is optional in some Python/SQLite builds; LIKE search remains available.
                    self._fts_enabled = False

    @staticmethod
    def _normalize_tags(tags: list[str] | str | None) -> str:
        if tags is None:
            return ""
        if isinstance(tags, str):
            values = [part.strip() for part in tags.split(",")]
        else:
            values = [str(part).strip() for part in tags]
        return ", ".join(dict.fromkeys(
            value[:40] for value in values if value
        ))

    def add_memory(
        self,
        content: str,
        category: str = "general",
        tags: list[str] | str | None = None,
        source: str = "user",
        importance: int = 3,
    ) -> int:
        content = str(content).strip()
        if not content:
            raise ValueError("Memory content cannot be empty.")
        if len(content) > 12000:
            raise ValueError("Memory content is too long (maximum 12000 characters).")
        category = str(category).strip()[:64] or "general"
        source = str(source).strip()[:64] or "user"
        importance = max(1, min(5, int(importance)))
        tag_text = self._normalize_tags(tags)
        now = datetime.now(timezone.utc).isoformat()

        with closing(self._connect()) as connection:
            with connection:
                cursor = connection.execute(
                    """
                    INSERT INTO knowledge_memories
                    (namespace, category, content, tags, source, importance,
                     created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        self.namespace, category, content, tag_text, source,
                        importance, now, now,
                    ),
                )
                memory_id = int(cursor.lastrowid)
                if self._fts_enabled:
                    connection.execute(
                        """
                        INSERT INTO knowledge_fts(memory_id, content, tags, category)
                        VALUES (?, ?, ?, ?)
                        """,
                        (str(memory_id), content, tag_text, category),
                    )
        return memory_id

    def _search_fts(self, query: str, limit: int) -> list[dict[str, Any]]:
        tokens = _query_tokens(query)
        if not tokens:
            return []
        expression = " OR ".join(
            '"' + token.replace('"', '""') + '"' for token in tokens
        )
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT k.id, k.category, k.content, k.tags, k.source,
                       k.importance, k.created_at, bm25(knowledge_fts) AS rank
                FROM knowledge_fts
                JOIN knowledge_memories k
                  ON CAST(knowledge_fts.memory_id AS INTEGER) = k.id
                WHERE knowledge_fts MATCH ? AND k.namespace = ?
                ORDER BY rank ASC, k.importance DESC, k.id DESC
                LIMIT ?
                """,
                (expression, self.namespace, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def _search_like(self, query: str, limit: int) -> list[dict[str, Any]]:
        tokens = _query_tokens(query)
        if not tokens:
            return []
        clauses = " OR ".join(
            "(LOWER(content) LIKE ? OR LOWER(tags) LIKE ? OR LOWER(category) LIKE ?)"
            for _ in tokens
        )
        parameters: list[Any] = [self.namespace]
        for token in tokens:
            pattern = f"%{token}%"
            parameters.extend([pattern, pattern, pattern])
        with closing(self._connect()) as connection:
            rows = connection.execute(
                f"""
                SELECT id, category, content, tags, source, importance, created_at
                FROM knowledge_memories
                WHERE namespace = ? AND ({clauses})
                ORDER BY importance DESC, id DESC
                LIMIT ?
                """,
                (*parameters, limit * 8),
            ).fetchall()

        scored = []
        for row in rows:
            item = dict(row)
            searchable = (
                f"{item['content']} {item['tags']} {item['category']}"
            ).lower()
            score = sum(1 for token in tokens if token in searchable)
            item["rank"] = -score
            scored.append(item)
        scored.sort(
            key=lambda item: (
                item["rank"], -item["importance"], -item["id"]
            )
        )
        return scored[:limit]

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Return locally matched notes; FTS5 is preferred, LIKE is the fallback."""
        query = str(query).strip()
        limit = max(1, min(int(limit), 20))
        if not query:
            return []
        try:
            if self._fts_enabled:
                return self._search_fts(query, limit)
            return self._search_like(query, limit)
        except sqlite3.OperationalError:
            # A malformed/unsupported FTS query should not disable memory retrieval.
            return self._search_like(query, limit)

    def list_recent(self, limit: int = 20) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 100))
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT id, category, content, tags, source, importance, created_at
                FROM knowledge_memories
                WHERE namespace = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (self.namespace, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def delete(self, memory_id: int) -> bool:
        with closing(self._connect()) as connection:
            with connection:
                if self._fts_enabled:
                    fts_rows = connection.execute(
                        "SELECT rowid FROM knowledge_fts WHERE memory_id = ?",
                        (str(int(memory_id)),),
                    ).fetchall()
                    for fts_row in fts_rows:
                        connection.execute(
                            "DELETE FROM knowledge_fts WHERE rowid = ?",
                            (fts_row["rowid"],),
                        )
                cursor = connection.execute(
                    """
                    DELETE FROM knowledge_memories
                    WHERE id = ? AND namespace = ?
                    """,
                    (int(memory_id), self.namespace),
                )
                return cursor.rowcount > 0

    def count(self) -> int:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS total FROM knowledge_memories WHERE namespace = ?",
                (self.namespace,),
            ).fetchone()
        return int(row["total"])
