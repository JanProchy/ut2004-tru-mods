"""Check beam-time core alignment in a fixed-delay, lossless local run."""
import math
from pathlib import Path
import statistics
import sys


def rows(path, event):
    for line in path.read_text('latin1').splitlines():
        if line.startswith('ScriptLog: ' + event + ' '):
            yield dict(field.split('=', 1) for field in line.split()[2:] if '=' in field)


def check(folder):
    client = folder / 'client.log'
    server = folder / 'server.log'
    # The client can disconnect with a final unpaired alt-fire in flight.
    fired = [r['n'] for r in rows(client, 'NBSHOT') if r['mode'] == '0']
    spawned = [r['shot'] for r in rows(server, 'NBPROJ')]
    beams = {r['n']: float(r['t']) for r in rows(server, 'NBSSHOT') if r['mode'] == '0'}
    if fired != spawned[:len(fired)] or fired != list(beams):
        raise ValueError(f'{folder}: missing or extra shots; cannot pair by ordinal')
    aims = {r['n']: r for r in rows(client, 'NBCOREAIM') if r['onCore'] == 'True' and r['n'] in beams}
    errors = []
    for end in rows(server, 'NBPEND'):
        aim = aims.get(end['id'])
        # Exclude impacts before the beam and cores that flew past it.
        if aim and abs(float(end['t']) - beams[end['id']]) <= 0.011:
            errors.append(math.dist([float(v) for v in aim['pos'].split(',')],
                                    [float(end[k]) for k in 'xyz']))
    if len(errors) < 10:
        raise ValueError(f'{folder}: only {len(errors)} paired beam endpoints')
    median = statistics.median(errors)
    print(f'{folder.name}: {len(errors)}/{len(aims)} beam endpoints, median error {median:.1f} UU')
    # Two server ticks of core travel at 72 Hz, including endpoint sampling.
    return median <= 32 and len(errors) >= 0.9 * len(aims)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit('Usage: combo.py RUN_DIR ...')
    sys.exit(not all([check(Path(path)) for path in sys.argv[1:]]))
