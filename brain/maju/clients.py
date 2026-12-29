"""마주에 붙은 에이전트들. 토큰은 해시로만 적어 두고 하나씩 끊을 수 있다."""
import hashlib
import json
from pathlib import Path
import secrets
import shlex
import shutil
import time

from .i18n import tr
from .storage import read_private, write_private

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent.parent/'skills/maju'
# 스킬 폴더: (이름, 누가 읽는지, 홈 아래 자리)
SHELVES = dict(agents=('공용 폴더', 'Codex, OpenCode, Gemini CLI 등', '.agents/skills'), claude=('Claude Code', 'Claude Code', '.claude/skills'))
KINDS = dict(claude='Claude Code', codex='Codex', opencode='OpenCode', gemini='Gemini CLI', http='다른 에이전트 (HTTP)', stdio='다른 에이전트 (명령 실행)')


def mark(token):
    return hashlib.sha256(token.encode()).hexdigest()


def recipe(kind, url, token):
    """붙여 넣을 곳과 내용."""
    bearer, bridge = f'Bearer {token}', str(HERE/'bridge.py')
    shell = lambda *a: ' '.join(shlex.quote(x) for x in a)
    pretty = lambda d: json.dumps(d, ensure_ascii=False, indent=2)
    if kind == 'claude':
        return tr('터미널에서 한 번 실행하세요'), shell('claude', 'mcp', 'add', '--transport', 'http', '--scope', 'user', 'maju', url, '--header', 'Authorization: '+bearer)
    if kind == 'gemini':
        return tr('터미널에서 한 번 실행하세요'), shell('gemini', 'mcp', 'add', '--transport', 'http', '--scope', 'user', 'maju', url, '--header', 'Authorization: '+bearer)
    if kind == 'codex':
        return tr('~/.codex/config.toml 맨 아래에 붙여 넣으세요'), f'[mcp_servers.maju]\nurl = "{url}"\nhttp_headers = {{ Authorization = "{bearer}" }}\ntool_timeout_sec = 90'
    if kind == 'opencode':
        return tr('~/.config/opencode/opencode.json의 "mcp" 안에 넣으세요'), '"maju": '+pretty(dict(type='remote', url=url, enabled=True, headers=dict(Authorization=bearer)))
    if kind == 'http':
        return tr('에이전트의 MCP 설정에 넣으세요'), pretty(dict(mcpServers=dict(maju=dict(type='http', url=url, headers=dict(Authorization=bearer)))))
    return tr('에이전트의 MCP 설정에 넣으세요'), pretty(dict(mcpServers=dict(maju=dict(command='python3', args=[bridge], env=dict(MAJU_URL=url, MAJU_TOKEN=token)))))


class Clients:
    def __init__(self, folder, home=None):
        self.path, self.home = Path(folder)/'agents.json' if folder else None, Path(home) if home else Path.home()
        self.items = json.loads(read_private(self.path)) if self.path and self.path.exists() else {}
        self.seen = {}

    def _save(self):
        if self.path:
            write_private(self.path, json.dumps(self.items, ensure_ascii=False))

    def add(self, kind, url):
        if kind not in KINDS:
            raise ValueError(tr('모르는 에이전트 종류'))
        if len(self.items) >= 20:
            raise ValueError(tr('20개까지 연결할 수 있어요. 안 쓰는 연결을 먼저 끊어 주세요'))
        token, key = secrets.token_urlsafe(24), secrets.token_hex(4)
        title = tr(KINDS[kind]).split(' (')[0]
        same = sum(c['title'].startswith(title) for c in self.items.values())
        self.items[key] = dict(title=f'{title} {same+1}' if same else title, hash=mark(token), made=time.time())
        self._save()
        where, text = recipe(kind, url, token)
        return dict(id=key, where=where, text=text)

    def drop(self, key):
        self.items.pop(key, None)
        self.seen.pop(key, None)
        self._save()

    def who(self, token):
        """(열쇠, 이름) 또는 None."""
        given = mark(token)
        for key, c in self.items.items():
            if secrets.compare_digest(c['hash'], given):
                self.seen[key] = time.time()
                return key, c['title']
        return None

    def public(self):
        return [dict(id=k, title=c['title'], seen=self.seen.get(k)) for k, c in self.items.items()]

    # 스킬

    def skills(self):
        now = (SKILL/'SKILL.md').read_bytes()
        out = []
        for key, (title, who, place) in SHELVES.items():
            path = self.home/place/'maju/SKILL.md'
            out.append(dict(name=key, title=tr(title), who=tr(who), path=f'~/{place}/maju', state='none' if not path.exists() else 'same' if path.read_bytes() == now else 'old'))
        return out

    def teach(self, name, on):
        here = self.home/SHELVES[name][2]/'maju'
        if here.is_symlink():
            raise ValueError(tr('{0}은 링크라서 건드리지 않았어요', here))
        if on:
            shutil.copytree(SKILL, here, dirs_exist_ok=True)
        elif here.exists():
            shutil.rmtree(here)
