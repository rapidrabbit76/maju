"""Collect the license files shipped with the resolved macOS dependencies."""
import json
from pathlib import Path
import subprocess
import sys


def notices():
    meta = json.loads(subprocess.check_output([
        'cargo', 'metadata', '--offline', '--locked', '--format-version', '1',
        '--filter-platform', 'aarch64-apple-darwin',
    ], cwd=Path(__file__).resolve().parent))
    nodes = {node['id']: node for node in meta['resolve']['nodes']}
    pending, runtime = [meta['resolve']['root']], set()
    while pending:
        key = pending.pop()
        if key in runtime:
            continue
        runtime.add(key)
        pending.extend(d['pkg'] for d in nodes[key]['deps'] if any(k['kind'] is None for k in d['dep_kinds']))

    texts = {}
    for pkg in meta['packages']:
        if pkg['id'] not in runtime or not pkg['source']:
            continue
        name = f"{pkg['name']} {pkg['version']}"
        yield f"{name} | {pkg['license']} | https://crates.io/crates/{pkg['name']}/{pkg['version']}"
        directory = Path(pkg['manifest_path']).parent
        for file in sorted(directory.iterdir()):
            if file.is_file() and file.name.upper().startswith(('LICENSE', 'COPYING', 'NOTICE')):
                texts.setdefault(file.read_text(encoding='utf-8').strip(), []).append(name)
    for text, crates in texts.items():
        yield '\n' + ', '.join(crates) + '\n\n' + text + '\n'


if __name__ == '__main__':
    Path(sys.argv[1]).write_text('\n'.join(notices()) + '\n', encoding='utf-8')
