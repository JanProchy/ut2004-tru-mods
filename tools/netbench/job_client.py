"""NetBench attempt protocol shared by registered scripts and the runner."""
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path


def envelope(job: dict, run: str, seq: int, state: str) -> dict:
    return dict(job=job['id'], attempt=job['attempt'], run=run, seq=seq, state=state)


def _open(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute('CREATE TABLE IF NOT EXISTS pending(id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL)')
    return conn


def enqueue(path: Path, event: dict):
    with closing(_open(path)) as conn, conn:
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
                reply = self.post('/api/runner/v2/events', event)
                # False acknowledges an ignored duplicate, stale attempt or rejected transition.
                if type(reply.get('accepted')) is not bool:
                    raise ValueError('missing event acknowledgment')
                with conn:
                    conn.execute('DELETE FROM pending WHERE id=?', (row[0],))

    def claim(self, job=None):
        self.flush()
        return self.post('/api/runner/v2/claim', {'job': job} if job else {})['job']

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
        return self.post('/api/runner/v2/heartbeat', {'job': grant['id'], 'attempt': grant['attempt']})['accepted']
