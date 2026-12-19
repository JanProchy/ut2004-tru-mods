"""Stage fresh admin-selected snapshots alongside the suite visibility list."""
import json
import os
from pathlib import Path
import re
import sys
import urllib.request


def visibility_list(keys):
    if not isinstance(keys, list) or not all(isinstance(k, str) and re.fullmatch(r'[A-Za-z0-9_.-]+', k) for k in keys):
        raise ValueError('invalid visibility list')
    return ','.join(sorted(keys))


def stage(previous, private, studies):
    url = os.environ.get('UT_ADMIN_URL', '').rstrip('/')
    token = Path(os.environ.get('RUNNER_TOKEN_FILE', Path.home() / '.config/ut-netbench/runner_token'))
    snapshots = []
    try:
        if not url:
            raise OSError('no admin URL')
        request = urllib.request.Request(f'{url}/api/runner/visibility',
            headers={'Authorization': f'Bearer {token.read_text().strip()}'})
        with urllib.request.urlopen(request, timeout=15) as response:
            data = json.load(response)
    except OSError as exc:
        # An empty legacy cache may itself have come from a failed first fetch.
        if not previous.is_file():
            raise ValueError('visibility unavailable and no prior list') from exc
        visibility = visibility_list(previous.read_text().removesuffix('\n').split(','))
        print(f'visibility fetch failed (keeping previous list): {exc}', file=sys.stderr)
    else:
        if not isinstance(data, dict) or not isinstance(data.get('studies', []), list):
            raise ValueError('invalid visibility response')
        visibility = visibility_list(data.get('private'))
        snapshots = data.get('studies', [])
    # A fallback list can preserve suite filtering but cannot prove a study wasn't withdrawn.
    studies.write_text(json.dumps(snapshots) + '\n')
    private.write_text(visibility + '\n')


if __name__ == '__main__':
    stage(*map(Path, sys.argv[1:]))
