import json
import os
import unittest
from threading import Event
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from job_client import Client, enqueue, envelope
import status

with patch.dict(os.environ, UT_ADMIN_URL='https://invalid.test'):
    import runner


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(runner, 'call', side_effect=AssertionError('unexpected HTTP')))
        self.enterContext(patch.object(runner.subprocess, 'Popen', side_effect=AssertionError('unexpected launch')))

    def test_envelope(self):
        self.assertEqual(envelope({'id': 'a', 'attempt': 'b'}, 'r', 1, 'running')['attempt'], 'b')

    def test_restart_replays_unacknowledged_event_before_new_claim(self):
        with TemporaryDirectory(dir='.') as root:
            spool = Path(root) / 'events.db'
            sent = []

            def transport(path, body):
                sent.append((path, body))
                if len(sent) == 1:
                    raise OSError('ack dropped')
                return {'accepted': False} if path.endswith('events') else {'job': None}

            event = envelope({'id': 'a', 'attempt': 'b'}, 'r', 2, 'done')
            enqueue(spool, event)
            with self.assertRaises(OSError):
                Client(transport, spool).claim()
            client = Client(transport, spool)
            self.assertIsNone(client.claim())
            client.flush()
            self.assertEqual(client.unresolved(), [event])
            self.assertEqual(sent, [('/api/runner/v2/events', event)] * 2 + [('/api/runner/v2/claim', {})])

    def test_script_waits_for_exact_grant_and_reports_its_run(self):
        with TemporaryDirectory(dir='.') as root:
            sleeps, calls = [], []
            grant = dict(id='mine', attempt='b', runs=[dict(id='r')], allocation=[1])
            replies = iter([{'id': 'mine'}, {'job': None}, {'job': grant}, {'accepted': True}, {'accepted': True}])

            def post(path, body, **kwargs):
                calls.append((path, body, kwargs))
                return next(replies)

            client = Client(post, Path(root) / 'events.db')
            j = client.wait_for_grant({'revision': 'x'}, 'k', busy=lambda: False, sleep=sleeps.append)
            self.assertEqual(j, grant)
            self.assertEqual(sleeps, [30])
            self.assertEqual(calls[0], ('/api/netbench/v2/jobs', {'revision': 'x'}, {'headers': {'Idempotency-Key': 'k'}}))
            self.assertEqual(calls[1:3], [('/api/runner/v2/claim', {'job': 'mine'}, {})] * 2)
            client.report(j, 'r', 1, 'running')
            client.report(j, 'r', 2, 'done')
            self.assertEqual(calls[-1][1], envelope(j, 'r', 2, 'done'))
            client.post = lambda *a, **kw: {'id': 'mine', 'job': dict(grant, id='other')}
            with self.assertRaises(ValueError):
                client.wait_for_grant({}, 'k', busy=lambda: False, sleep=sleeps.append)

    def test_frozen_map_and_sparse_parallel_parts_use_row_ordinal(self):
        with patch.dict(os.environ, UT_ADMIN_URL='https://invalid.test', NB_NO_FEED='1', PB='synthetic'):
            with TemporaryDirectory(dir='.') as root:
                tmp = Path(root)
                settings = dict(label='repeated', mode='stock', aim='body', seed=1, tick=90)
                grant = dict(id='abc', attempt='def', allocation=[2, 4], runs=[
                    dict(id=rid, part=part, settings=settings, map='DM-NetBench', secs=240)
                    for rid, part in [('r1', 2), ('r2', 4), ('r3', 2)]])
                commands = runner.commands(grant, tmp)
                self.assertEqual([env['BENCH_INSTANCE'] for args, env in commands], ['2', '4'])
                args, env = commands[0]
                self.assertEqual(env['NB_MAP'], 'DM-NetBench')
                spool = tmp / 'events.db'
                Client(lambda *_: {'job': grant}, spool).claim()
                with patch.dict(os.environ, env, NB_EVENT_SPOOL=str(spool)):
                    status.main(['status', 'init', root, args[-1], '240'])
                    status.main(['status', 'run', root, '1', 'running'])
                    status.main(['status', 'run', root, '1', 'done'])
                    with patch.dict(os.environ, NB_NO_FEED=''), patch.object(status.subprocess, 'run') as push:
                        status.main(['status', 'drain', root])
                    final = json.loads((tmp / 'status.json').read_text())
                    self.assertEqual(final, json.loads(push.call_args.kwargs['input']))
                    self.assertEqual(final['state'], 'aborted')
                    self.assertEqual([r['state'] for r in final['runs']], ['pending', 'done'])
                rows = final['runs']
                self.assertEqual([r['run'] for r in rows], ['r1', 'r3'])
                events = []
                Client(lambda path, body: events.append(body) or {'accepted': True}, spool).flush()
                self.assertEqual(events, [envelope(grant, 'r3', 1, 'running'), envelope(grant, 'r3', 2, 'done')])

    def test_registered_loop_launches_only_validated_matrix_and_waits_for_exit(self):
        grant = dict(id='abc', attempt='def', allocation=[2], command='not-an-executable', runs=[
            dict(id='r', part=2, map='DM-Rankin', secs=240,
                 settings=dict(label='x', mode='stock', aim='body', seed=1, tick=90))])
        calls = []
        pulse = Event()

        def post(path, body):
            calls.append((path, body))
            if path.endswith('heartbeat'):
                pulse.set()
            return {'job': grant, 'accepted': True}

        class Process:
            returncode = None

            def poll(self):
                return self.returncode

            def wait(self, timeout):
                if not hasattr(self, 'waited'):
                    self.waited = True
                    if not pulse.wait(2):
                        raise AssertionError('no heartbeat')
                    raise runner.subprocess.TimeoutExpired('fake', timeout)
                calls.append(('exit', {}))
                self.returncode = 0

        def launch(args, **kwargs):
            self.assertEqual(args[:3], ['bash', str(runner.HERE / 'matrix.sh'), '240'])
            spool = Path(kwargs['env']['NB_EVENT_SPOOL'])
            enqueue(spool, envelope(grant, 'r', 1, 'running'))
            enqueue(spool, envelope(grant, 'r', 2, 'done'))
            return Process()

        self.enterContext(patch.object(runner, 'HEARTBEAT_INTERVAL', 0.01))
        with TemporaryDirectory(dir='.') as root, patch.object(runner.subprocess, 'Popen', launch):
            client = Client(post, Path(root) / 'pending.db')
            runner.run_registered(client)
        self.assertEqual([body.get('state', p.rsplit('/', 1)[-1]) for p, body in calls if not p.endswith('heartbeat')],
                         ['claim', 'running', 'exit', 'done'])

    def test_malformed_grant_cannot_enter_legacy_command_path(self):
        with TemporaryDirectory(dir='.') as root, patch.object(runner, 'commands', side_effect=AssertionError):
            client = Client(lambda *_: {'job': {'kind': 'run', 'secs': 30}}, Path(root) / 'pending.db')
            with self.assertRaises((KeyError, ValueError)):
                runner.run_registered(client)

    def test_heartbeat_during_four_short_waits(self):
        grant = dict(id='a', attempt='b', allocation=[1, 2, 3, 4], runs=[
            dict(id=str(i), part=i, map='DM-Rankin', secs=240,
                 settings=dict(label='x', mode='stock', aim='body', seed=1, tick=90)) for i in range(1, 5)])
        pulse = Event()
        clock = [0]
        beats = []

        def post(path, body):
            if path.endswith('heartbeat'):
                beats.append(clock[0])
                pulse.set()
            return {'job': grant, 'accepted': True}

        class Child:
            returncode = None
            def poll(self):
                return self.returncode
            def wait(self, timeout):
                clock[0] += 50
                if not pulse.wait(2):
                    raise AssertionError('missing heartbeat during short wait')
                pulse.clear()
                self.returncode = 0

        with TemporaryDirectory(dir='.') as root, patch.object(runner.subprocess, 'Popen', side_effect=lambda *a, **kw: Child()), \
                patch.object(runner.time, 'sleep', side_effect=lambda n: clock.__setitem__(0, clock[0]+n)), \
                patch.object(runner, 'HEARTBEAT_INTERVAL', 0.01):
            runner.run_registered(Client(post, Path(root) / 'events.db'))
        self.assertGreaterEqual(len(beats), 4)
        self.assertLess(max(b-a for a, b in zip([0] + beats, beats + clock)), 180)

    def test_rejected_heartbeat_stops_next_row_and_preserves_active_result(self):
        with TemporaryDirectory(dir='.') as root:
            spool = Path(root) / 'events.db'
            grant = dict(id='a', attempt='b')
            client = Client(lambda *_: {'job': grant, 'accepted': False}, spool)
            client.claim()
            start = envelope(grant, 'r1', 1, 'running')
            done = envelope(grant, 'r1', 2, 'done')
            enqueue(spool, start)
            self.assertFalse(client.heartbeat(grant))
            enqueue(spool, done)
            with self.assertRaises(RuntimeError):
                enqueue(spool, envelope(grant, 'r2', 1, 'running'))
            client.flush()
            self.assertEqual(Client(None, spool).unresolved(), [start, done])

    def test_ownership_lost_during_status_push_does_not_start_row(self):
        grant = dict(id='a', attempt='b', allocation=[1], runs=[
            dict(id='r', part=1, map='DM-Rankin', secs=240,
                 settings=dict(label='x', mode='stock', aim='body', seed=1, tick=90))])
        with TemporaryDirectory(dir='.') as root:
            args, env = runner.commands(grant, Path(root))[0]
            client = Client(lambda *_: {'job': grant, 'accepted': False}, Path(root) / 'outbox.db')
            client.claim()
            with patch.dict(os.environ, env, NB_EVENT_SPOOL=str(client.spool), NB_NO_FEED='1', PB='synthetic'):
                status.main(['status', 'init', root, args[-1], '240'])
                with patch.object(status, 'save', side_effect=lambda *_: client.heartbeat(grant)):
                    with self.assertRaises(RuntimeError):
                        status.main(['status', 'run', root, '0', 'running'])

    def test_blocked_heartbeat_cannot_extend_expired_lease_or_discard_evidence(self):
        from job_client import owned
        with TemporaryDirectory(dir='.') as root, patch('job_client.time.clock_gettime', return_value=10) as clock:
            spool = Path(root) / 'events.db'
            grant = dict(id='a', attempt='b')
            client = Client(lambda *_: {'job': grant, 'accepted': True}, spool)
            self.assertEqual(client.claim(), grant)
            clock.return_value = 70
            self.assertTrue(client.heartbeat(grant))
            start = envelope(grant, 'r1', 1, 'running')
            done = envelope(grant, 'r1', 2, 'done')
            enqueue(spool, start)
            clock.return_value = 130
            client.post = lambda *_: self.fail('unexpected transport')
            with patch.object(client, 'post', side_effect=OSError('offline')):
                with self.assertRaises(OSError):
                    client.heartbeat(grant)

            def delayed_reply(path, body):
                # Simulate a separate status process checking while renewal is still in flight.
                clock.return_value = 249
                self.assertTrue(owned(spool, 'b'))
                clock.return_value = 250
                self.assertFalse(owned(spool, 'b'))
                with self.assertRaises(RuntimeError):
                    enqueue(spool, envelope(grant, 'r2', 1, 'running'))
                enqueue(spool, done)
                return {'accepted': True}

            clock.return_value = 190
            with patch.object(client, 'post', delayed_reply):
                self.assertFalse(client.heartbeat(grant))
            self.assertFalse(owned(spool, 'b'))
            client.flush()
            self.assertEqual(Client(None, spool).unresolved(), [start, done])

    def test_suspend_consumes_lease_while_monotonic_is_stopped(self):
        import time
        from job_client import owned
        grant = dict(id='a', attempt='b')
        with TemporaryDirectory(dir='.') as root, patch('job_client.time.monotonic', return_value=10), \
                patch('job_client.time.clock_gettime', return_value=50) as clock:
            spool = Path(root) / 'events.db'
            client = Client(lambda *_: {'job': grant, 'accepted': True}, spool)
            client.claim()
            clock.return_value = 90
            self.assertTrue(client.heartbeat(grant))
            clock.return_value = 269
            self.assertTrue(owned(spool, 'b'))
            clock.return_value = 270
            self.assertFalse(owned(spool, 'b'))
            with self.assertRaises(RuntimeError):
                enqueue(spool, envelope(grant, 'r', 1, 'running'))
            self.assertTrue(all(call.args == (time.CLOCK_BOOTTIME,) for call in clock.call_args_list))

    def test_old_monotonic_lease_is_fenced_on_upgrade(self):
        import sqlite3
        from contextlib import closing
        from job_client import owned
        with TemporaryDirectory(dir='.') as root, patch('job_client.time.monotonic', return_value=10), \
                patch('job_client.time.clock_gettime', return_value=10):
            spool = Path(root) / 'events.db'
            with closing(sqlite3.connect(spool)) as conn, conn:
                conn.execute('CREATE TABLE leases(attempt TEXT PRIMARY KEY, renewed REAL NOT NULL)')
                conn.execute("INSERT INTO leases VALUES ('old', 9)")
            self.assertFalse(owned(spool, 'old'))
            self.assertFalse(Client(None, spool).heartbeat(dict(id='a', attempt='old')))
            Client(lambda *_: {'job': dict(id='a', attempt='new')}, spool).claim()
            self.assertTrue(owned(spool, 'new'))

    def test_boundary_requires_explicit_permission_and_finishes_after_exit(self):
        from job_client import may_start
        self.assertFalse(may_start('pausing'))
        grant = dict(id='abc', attempt='def', boundaries=True, allocation=[1], runs=[
            dict(id='r', part=1, map='DM-Rankin', secs=240,
                 settings=dict(label='x', mode='stock', aim='body', seed=1, tick=90))])
        calls = []

        def post(path, body):
            calls.append(path.split('/')[-1])
            if path.endswith('claim'):
                self.assertTrue(body['boundaries'])
                return {'job': grant}
            if path.endswith('boundary'):
                self.assertEqual(body, dict(job='abc', attempt='def', run='r'))
                return {'state': 'pausing'}
            return {'accepted': True}

        def launch(args, **kwargs):
            env = kwargs['env']
            manifest = json.loads(Path(env['NB_MANIFEST']).read_text())
            self.assertFalse(client.boundary(manifest, 0))
            calls.append('exit')
            from unittest.mock import Mock
            return Mock(returncode=0)

        with TemporaryDirectory(dir='.') as root, patch.object(runner.subprocess, 'Popen', launch):
            client = Client(post, Path(root) / 'outbox.db')
            runner.run_registered(client)
        self.assertEqual(calls, ['claim', 'boundary', 'exit', 'finish'])

    def test_boundary_flushes_only_own_part_and_fails_closed(self):
        grant = dict(id='j', attempt='a', ids=['one', 'two'])
        calls = []

        def post(path, body):
            calls.append(body.get('run'))
            if path.endswith('claim'):
                return {'job': grant}
            return {'accepted': True}

        with TemporaryDirectory(dir='.') as root:
            client = Client(post, Path(root) / 'pending.db')
            client.claim()
            for key in ('one', 'other'):
                enqueue(client.spool, envelope(grant, key, 2, 'done'))
            with self.assertRaises(RuntimeError):
                client.boundary(grant, 1)
            self.assertEqual(calls, [None, 'one', 'two'])
            enqueue(client.spool, envelope(grant, 'two', 2, 'done'))
            client.flush_row(grant, 1)
            self.assertEqual(calls[-2:], ['two', 'two'])
            client.flush()
            self.assertEqual(calls[-1], 'other')

    def test_script_reports_explicit_validation_independent_of_completion(self):
        with TemporaryDirectory(dir='.') as root:
            sent = []
            client = Client(lambda path, body: sent.append(body) or {'accepted': True}, Path(root) / 'events.db')
            client.report(dict(id='a', attempt='b'), 'r', 2, 'done', valid=False)
            self.assertIs(sent[-1]['valid'], False)


class MaintenanceTests(unittest.TestCase):
    def test_one_shot_idle_report_never_polls_or_reports_failed_probe_as_idle(self):
        for status in (0, 1, 2):
            with self.subTest(status=status), patch.object(runner.subprocess, 'run') as probe, \
                    patch.object(runner, 'call', return_value={'maintenance_idle': True}) as call:
                probe.return_value.returncode = status
                self.assertEqual(runner.report_idle(), status == 1)
                call.assert_called_once_with('/api/runner/ping', {'maintenance_idle': status == 1})

    def test_legacy_ping_ack_is_not_confirmation(self):
        with patch.object(runner, 'bench_busy', return_value=False), patch.object(runner, 'call', return_value={'ok': True}):
            self.assertFalse(runner.report_idle())

    def test_probe_error_sends_only_negative_maintenance_evidence(self):
        with patch.object(runner, 'bench_busy', side_effect=OSError('missing process probe')), \
                patch.object(runner, 'call', return_value={'maintenance_idle': False}) as call:
            self.assertFalse(runner.report_idle())
            call.assert_called_once_with('/api/runner/ping', {'maintenance_idle': False})
