"""Account storage: MongoDB transactions, SQLite demo, or hybrid auto-detection.

All writes serialize on one state document so last-admin checks and token
consumption remain atomic across processes. Explicit 'mongo' keeps strict
MongoDB behavior without silent fallback; 'auto' selects MongoDB when
configured and reachable, otherwise falls back to local SQLite.
"""
import copy
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path


DEFAULT_SQLITE_PATH = str(Path(__file__).resolve().parents[1] / 'data/auth_demo/accounts.sqlite3')


class AccountStore:
    def __init__(self, sqlite_path=None):
        self.sqlite_path = sqlite_path

    @property
    def mode(self) -> str:
        """Return 'sqlite' when backed by SQLite, otherwise 'mongo'."""
        return 'sqlite' if self.sqlite_path else 'mongo'

    @contextmanager
    def _sqlite(self):
        path = Path(self.sqlite_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(path, timeout=15)
        try:
            db.execute('CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, doc TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS account_state (id INTEGER PRIMARY KEY, doc TEXT NOT NULL)')
            db.commit()
            yield db
        finally:
            db.close()

    def run(self, callback):
        if self.sqlite_path:
            with self._sqlite() as db:
                try:
                    db.execute('BEGIN IMMEDIATE')
                    users = [json.loads(row[0]) for row in db.execute('SELECT doc FROM accounts')]
                    row = db.execute('SELECT doc FROM account_state WHERE id=1').fetchone()
                    state = json.loads(row[0]) if row else {}
                    result = callback(users, state)
                    db.execute('DELETE FROM accounts')
                    db.executemany('INSERT INTO accounts VALUES (?, ?)',
                                   [(str(u['_id']), json.dumps(u)) for u in users])
                    db.execute('INSERT OR REPLACE INTO account_state VALUES (1, ?)', (json.dumps(state),))
                    db.commit()
                    return result
                except Exception:
                    db.rollback()
                    raise
        from core.mongo_connector import get_database
        db = get_database()
        def transaction(session):
            # A write conflict retries the complete callback on a fresh snapshot.
            state_doc = db.account_state.find_one_and_update(
                {'_id': 'accounts'}, {'$inc': {'revision': 1}}, upsert=True,
                return_document=True, session=session)
            state = state_doc.get('data', {})
            users = list(db.users.find({}, session=session))
            original = {str(u['_id']): copy.deepcopy(u) for u in users}
            result = callback(users, state)
            retained = {str(u['_id']) for u in users}
            for key, old in original.items():
                if key not in retained:
                    db.users.delete_one({'_id': old['_id']}, session=session)
            for user in users:
                if original.get(str(user['_id'])) != user:
                    db.users.replace_one({'_id': user['_id']}, user, upsert=True, session=session)
            db.account_state.update_one({'_id': 'accounts'}, {'$set': {'data': state}}, session=session)
            return result
        with db.client.start_session() as session:
            return session.with_transaction(transaction)

    def snapshot(self):
        if self.sqlite_path:
            with self._sqlite() as db:
                return [json.loads(row[0]) for row in db.execute('SELECT doc FROM accounts')]
        from core.mongo_connector import get_database
        return list(get_database().users.find({}))

    def page(self, search, page, size):
        if self.sqlite_path:
            with self._sqlite() as db:
                pattern = '%' + search.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
                where = "WHERE (json_extract(doc, '$.username') || ' ' || coalesce(json_extract(doc, '$.email'), '') || ' ' || json_extract(doc, '$.full_name')) LIKE ? ESCAPE '\\'"
                total = db.execute('SELECT count(*) FROM accounts ' + where, (pattern,)).fetchone()[0]
                rows = db.execute('SELECT doc FROM accounts ' + where + " ORDER BY json_extract(doc, '$.username'), id LIMIT ? OFFSET ?", (pattern, size, (page - 1) * size))
                return [json.loads(row[0]) for row in rows], total
        from core.mongo_connector import get_database
        col = get_database().users
        query = {'$or': [{key: {'$regex': re.escape(search), '$options': 'i'}}
                          for key in ('username', 'email', 'full_name')]} if search else {}
        return list(col.find(query).sort([('username', 1), ('_id', 1)]).skip((page - 1) * size).limit(size)), col.count_documents(query)

    def ensure_indexes(self):
        if self.sqlite_path:
            return
        from core.mongo_connector import get_database
        col = get_database().users
        col.create_index('username_key', unique=True)
        col.create_index('email_key', unique=True, partialFilterExpression={'email_key': {'$type': 'string'}})


def get_store():
    # Import loads existing .env configuration; never connects until requested.
    from core import mongo_connector
    backend = os.getenv('AUTH_BACKEND', 'auto').strip().lower()
    if backend not in ('auto', 'sqlite', 'mongo'):
        raise ValueError('AUTH_BACKEND phải là auto, mongo hoặc sqlite.')
    if backend == 'sqlite':
        sqlite_path = os.getenv('AUTH_SQLITE_PATH') or DEFAULT_SQLITE_PATH
        return AccountStore(sqlite_path)
    if backend == 'auto':
        if mongo_connector.is_mongo_available():
            return AccountStore()
        sqlite_path = os.getenv('AUTH_SQLITE_PATH') or DEFAULT_SQLITE_PATH
        return AccountStore(sqlite_path)
    return AccountStore()


def get_storage_mode() -> str:
    """Return 'mongo' or 'sqlite' reflecting the currently active account backend."""
    return get_store().mode
