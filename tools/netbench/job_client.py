"""NetBench attempt protocol shared by registered scripts and the runner."""
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

LEASE_SECONDS = 180


def _lease_clock():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def envelope(job: dict, run: str, seq: int, state: str) -> dict:
    return dict(job=job['id'], attempt=job['attempt'], run=run, seq=seq, state=state)


def _open(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute('CREATE TABLE IF NOT EXISTS pending(id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS leases(attempt TEXT PRIMARY KEY, renewed REAL NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS fenced(attempt TEXT PRIMARY KEY)')
    conn.execute('CREATE TABLE IF NOT EXISTS unresolved(id INTEGER PRIMARY KEY, payload TEXT NOT NULL)')
    # Version 0 timestamps excluded suspend; never interpret them as boot time.
    if conn.execute('PRAGMA user_version').fetchone()[0] == 0:
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            if conn.execute('PRAGMA user_version').fetchone()[0] == 0:
                conn.execute('INSERT OR IGNORE INTO fenced SELECT attempt FROM leases')
                conn.execute('PRAGMA user_version = 1')
    return conn


def _fenced(conn, attempt, *, require_lease=False):
    if conn.execute('SELECT 1 FROM fenced WHERE attempt=?', (attempt,)).fetchone():
        return True
    row = conn.execute('SELECT renewed FROM leases WHERE attempt=?', (attempt,)).fetchone()
    if not row:
        return require_lease  # Pre-upgrade pending events may still be replayed.
    return not 0 <= _lease_clock() - row[0] < LEASE_SECONDS


def owned(path, attempt):
    with closing(_open(path)) as conn:
        return not _fenced(conn, attempt, require_lease=True)


def _confirm(path, attempt, sent, accepted):
    # Time from request start, not reply: transport delay must never extend a lease.
    with closing(_open(path)) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        if accepted and not _fenced(conn, attempt) and _lease_clock() - sent < LEASE_SECONDS:
            conn.execute('INSERT OR REPLACE INTO leases VALUES (?, ?)', (attempt, sent))
            return True
        conn.execute('INSERT OR IGNORE INTO fenced VALUES (?)', (attempt,))
        return False


def enqueue(path: Path, event: dict):
    with closing(_open(path)) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        if event['state'] == 'running' and _fenced(conn, event['attempt'], require_lease=True):
            raise RuntimeError('attempt no longer owns the bench')
        conn.execute('INSERT INTO pending(payload) VALUES (?)', (json.dumps(event),))


class Client:
    def __init__(self, post, spool: Path):
        self.post = post
        self.spool = spool

    def flush(self, defer=None):
        with closing(_open(self.spool)) as conn:
            after = 0
            while row := conn.execute('SELECT id,payload FROM pending WHERE id>? ORDER BY id LIMIT 1', (after,)).fetchone():
                after, payload = row
                event = json.loads(payload)
                # Keep one terminal outcome until every parallel part has exited.
                if defer == (event['attempt'], event['run']) and event['state'] != 'running':
                    continue
                accepted = False
                if not _fenced(conn, event['attempt']):
                    accepted = self.post('/api/runner/v2/events', event).get('accepted')
                    if type(accepted) is not bool:
                        raise ValueError('missing event acknowledgment')
                with conn:
                    if not accepted:
                        conn.execute('INSERT OR IGNORE INTO unresolved VALUES (?, ?)', (after, payload))
                    conn.execute('DELETE FROM pending WHERE id=?', (row[0],))

    def unresolved(self):
        with closing(_open(self.spool)) as conn:
            return [json.loads(r[0]) for r in conn.execute('SELECT payload FROM unresolved ORDER BY id')]

    def claim(self, job=None):
        self.flush()
        sent = _lease_clock()
        grant = self.post('/api/runner/v2/claim', {'job': job} if job else {})['job']
        if grant and not _confirm(self.spool, grant['attempt'], sent, True):
            raise RuntimeError('grant expired before delivery')
        return grant

    def wait_for_grant(self, request, key, *, busy, sleep=time.sleep):
        receipt = self.post('/api/netbench/v2/jobs', request, headers={'Idempotency-Key': key})
        job = receipt['id']
        if not job:
            raise ValueError('missing script registration')
        while True:
            if not busy():
                grant = self.claim(job)
                if grant:
                    if grant['id'] != job or not grant['attempt']:
                        raise ValueError('unexpected script grant')
                    return grant
            sleep(30)

    def report(self, grant, run, seq, state):
        enqueue(self.spool, envelope(grant, run, seq, state))
        self.flush()

    def heartbeat(self, grant):
        contact = {'job': grant['id'], 'attempt': grant['attempt']}
        sent = _lease_clock()
        if not owned(self.spool, grant['attempt']):
            return False
        accepted = self.post('/api/runner/v2/heartbeat', contact).get('accepted') is True
        return _confirm(self.spool, grant['attempt'], sent, accepted)
