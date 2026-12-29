"""Claude Code와 Codex가 하는 일을 알려주는 훅을 깔고 지운다. 사람이 콘솔에서 눌렀을 때만 설정 파일을 고친다."""
import json
import os
from pathlib import Path
import secrets
import time

from .i18n import tr

EVENTS = dict(claude=('UserPromptSubmit', 'PostToolUse', 'PostToolUseFailure', 'PermissionRequest', 'Stop', 'StopFailure', 'SessionEnd'),
              codex=('UserPromptSubmit', 'PostToolUse', 'PermissionRequest', 'Stop'))
SCRIPT = '''#!/bin/sh
# Tells Maju, the desk robot, what this agent is doing. Installed from its console.
[ -n "$MAJU_SELF" ] && exit 0
/usr/bin/curl -q --noproxy '*' -s -m 1 -o /dev/null -X POST --data-binary @- -H "Content-Type: application/json" -H @"$HOME/.maju/hook" "http://127.0.0.1:{port}/hook/$1" >/dev/null 2>&1
exit 0
'''
COMMAND = '"$HOME/.maju/event" '


def _replace(path, text, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f'.{path.name}.{secrets.token_hex(4)}')
    with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), 'w') as f:
        f.write(text)
    temp.chmod(mode)
    temp.replace(path)


class Hooks:
    def __init__(self, port, home=None):
        self.port, self.home = port, Path(home) if home else Path.home()
        self.place = self.home/'.maju'

    def config(self, agent):
        return self.home/'.claude/settings.json' if agent == 'claude' else (
            Path(os.environ['CODEX_HOME']) if os.environ.get('CODEX_HOME') else self.home/'.codex')/'hooks.json'

    def token(self):
        try:
            return (self.place/'hook').read_text().strip().removeprefix('X-Maju-Hook: ')
        except OSError:
            return ''

    def _group(self, agent):
        hook = dict(type='command', command=COMMAND+agent, timeout=2)
        return dict(hooks=[hook | dict({'async': True} if agent == 'claude' else {})])

    def _ours(self, group):
        return any(str(h.get('command', '')).startswith(COMMAND) for h in group.get('hooks', []) if isinstance(h, dict)) if isinstance(group, dict) else False

    def _read(self, agent):
        path = self.config(agent)
        text = path.read_text() if path.exists() else ''
        data = json.loads(text or '{}')
        hooks = data.get('hooks', {}) if isinstance(data, dict) else None
        if not isinstance(hooks, dict) or not all(isinstance(v, list) for v in hooks.values()):
            raise ValueError(tr('{0}의 모양이 달라서 건드리지 않았어요', path))
        return path, text, data

    def on(self, agent):
        try:
            _, _, data = self._read(agent)
        except (OSError, ValueError):
            return False
        return all(any(self._ours(g) for g in data.get('hooks', {}).get(e, [])) for e in EVENTS[agent])

    def set(self, agent, on):
        if agent not in EVENTS:
            raise ValueError(tr('모르는 에이전트 종류'))
        if self.config(agent).is_symlink():
            raise ValueError(tr('{0}은 링크라서 건드리지 않았어요', self.config(agent)))
        path, text, data = self._read(agent)
        hooks = {e: [g for g in groups if not self._ours(g)] for e, groups in data.get('hooks', {}).items()}
        if on:
            self.prepare()
            for e in EVENTS[agent]:
                hooks[e] = hooks.get(e, [])+[self._group(agent)]
        hooks = {e: g for e, g in hooks.items() if g or e not in EVENTS[agent]}
        new = {k: v for k, v in data.items() if k != 'hooks'} | (dict(hooks=hooks) if hooks else {})
        if new == data:
            return
        if text:
            _replace(self.place/'backups'/f'{agent}-{time.strftime("%Y%m%d-%H%M%S")}-{secrets.token_hex(2)}.json', text, 0o600)
        if (path.read_text() if path.exists() else '') != text:
            raise ValueError(tr('그사이 설정이 바뀌었어요. 다시 눌러 주세요'))
        _replace(path, json.dumps(new, ensure_ascii=False, indent=2)+'\n', path.stat().st_mode & 0o777 if path.exists() else 0o600)

    def prepare(self):
        """훅이 부르는 작은 스크립트와 토큰. 토큰은 명령줄에 보이지 않게 파일로 건넨다."""
        self.place.mkdir(mode=0o700, exist_ok=True)
        if not self.token():
            _replace(self.place/'hook', f'X-Maju-Hook: {secrets.token_urlsafe(24)}\n', 0o600)
        script = SCRIPT.replace('{port}', str(self.port))
        path = self.place/'event'
        if not path.exists() or path.read_text() != script:
            _replace(path, script, 0o700)
