"""Stage fresh admin-selected snapshots alongside the suite visibility list."""
import json
import os
from pathlib import Path
import sys
import urllib.request


def stage(previous, private, studies):
    url = os.environ.get('UT_ADMIN_URL', '').rstrip('/')
    token = Path(os.environ.get('RUNNER_TOKEN_FILE', Path.home() / '.config/ut-netbench/runner_token'))
    visibility = previous.read_text().strip() if previous.exists() else ''
    snapshots = []
    if url and token.exists():
        try:
            request = urllib.request.Request(f'{url}/api/runner/visibility',
                headers={'Authorization': f'Bearer {token.read_text().strip()}'})
            with urllib.request.urlopen(request, timeout=15) as response:
                data = json.load(response)
            keys = data['private']
            if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
                raise ValueError('invalid visibility list')
            visibility = ','.join(sorted(k for k in keys if k))
            if isinstance(data.get('studies'), list):
                snapshots = data['studies']
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(f'visibility fetch failed (keeping previous list): {exc}', file=sys.stderr)
    # A fallback list can preserve suite filtering but cannot prove a study wasn't withdrawn.
    studies.write_text(json.dumps(snapshots) + '\n')
    private.write_text(visibility + '\n')


if __name__ == '__main__':
    stage(*map(Path, sys.argv[1:]))
