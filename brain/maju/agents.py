"""Claude Code, Codex, OpenCode를 뇌로 쓴다. 각자의 설정과 도구는 그대로 두고, 로봇의 몸만 MCP 도구로 더해 준다."""
import asyncio
from contextlib import suppress
from functools import partial
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import sys
import time
import uuid

from .i18n import tr
from .mcp import TOOLS
from .quota import window
from .settings import DATA
from .storage import read_private, write_private

TITLES = dict(claude='Claude Code', codex='Codex', opencode='OpenCode', acp='내 에이전트')
STOP = re.compile(r'^\W*(?:이제\s*)?(?:그만(?:해|둬|하자)?|멈춰|중단(?:해)?|취소(?:해)?|스톱|스탑|stop(?: it)?|cancel|never ?mind|(?:やめ|止め|とめ)て|ストップ|キャンセル|停(?:下|止)?|取消|别(?:说|做)了)(?:\s*줘|라|ください|吧)?\W*$', re.I)
NAMES = '|'.join(t['name'] for t in TOOLS)
OWN = re.compile(rf'(?:mcp__)?maju(?:__|[_./: ])(?:{NAMES})|(?:{NAMES}) \(maju MCP Server\)')
# 이보다 오래 쉬었으면 새 대화로 시작한다.
KEEP = 12*3600
ASKS = [dict(action=a, resource='*', effect='ask') for a in ('edit', 'shell', 'external_directory')]
STYLE = '''너는 지금 책상 위 로봇의 뇌다. 사람은 말로 시키고, 네 글은 화면 자막과 목소리로 나간다.
- 말은 한국어로 한두 문장, 짧게 한다. 마크다운, 이모지, 주소, 코드는 말로 하지 않는다. 여러 줄, 표, 숫자, 진행 상황, 그림은 maju 도구의 show_screen으로 띄우고 같은 id로 고쳐 보낸다.
- 이 Mac에서 네가 평소 할 수 있는 일은 여기서도 모두 한다. 맞는 스킬이 있으면 불러 쓰고 MCP, 셸, 파일도 그대로 쓴다. 프로젝트 이름만 들으면 그 폴더를 찾아 거기 있는 안내(AGENTS.md, CLAUDE.md)를 먼저 읽고 그 폴더에서 일한다. 할 수 없다고 말하기 전에 도구를 찾아본다.
- 오래 걸리는 일은 먼저 짧게 말하고 시작한다. 끝나면 결과를 한두 문장으로 말한다.
- 대답할 때 maju 도구의 act로 어울리는 표정과 몸짓을 하나 고른다. 고개와 자세는 move_head, set_posture로 움직인다.
- 글은 음성인식 결과라 틀릴 수 있다. 지우거나 보내거나 되돌리기 어려운 일은 뜻이 분명할 때만 한다.
- 로봇의 화면 방향, 얼굴, 목소리, 이름은 set_face와 set_names로 바꾼다. 도구가 했다고 답한 것만 했다고 말한다.
- 사람이 골라야 할 일은 ask_person으로 묻는다. 화면 단추를 누르면 그 말이 너에게 온다.
- [상황]은 사람이 한 말이 아니라 로봇이 느낀 것이다.'''


def environment():
    """이 서버가 다른 에이전트 안에서 켜졌어도 그 흔적을 물려주지 않는다."""
    return {k: v for k, v in os.environ.items() if not k.startswith(('CLAUDECODE', 'CLAUDE_CODE', 'OPENCODE', 'CODEX_', 'MAJU'))} | dict(MAJU_SELF='1')


def mine(call):
    """진행 알림에서 생략할 도구 이름. 승인 판단에는 쓰지 않는다."""
    return bool(OWN.fullmatch(str(call.get('title') or '')))


def brief(given):
    """허락을 구할 때 보여줄 내용."""
    if not isinstance(given, dict):
        return str(given)[:800]
    for k in ('command', 'file_path', 'path', 'url', 'query', 'pattern', 'prompt'):
        if given.get(k):
            v = given[k]
            return (' '.join(map(str, v)) if isinstance(v, list) else str(v))[:800]
    return json.dumps(given, ensure_ascii=False)[:800]


class Pipe:
    """한 줄에 JSON 하나를 주고받는 프로세스."""

    def __init__(self, heard, ended):
        self.heard, self.ended, self.process, self.waiting, self.ids = heard, ended, None, {}, 0

    async def open(self, *args, folder, env=None):
        self.process = await asyncio.create_subprocess_exec(
            *args, cwd=folder, env=environment() | (env or {}), limit=2**25, start_new_session=True,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        self.last = ''
        self.jobs = [asyncio.create_task(self._read()), asyncio.create_task(self._complain())]

    @property
    def alive(self):
        return bool(self.process and self.process.returncode is None)

    async def _complain(self):
        async for line in self.process.stderr:
            self.last = line.decode(errors='replace').strip() or self.last

    async def _read(self):
        try:
            while line := await self.process.stdout.readline():
                with suppress(ValueError):
                    await self.heard(json.loads(line))
        finally:
            for f in self.waiting.values():
                if not f.done():
                    f.set_exception(RuntimeError(self.last[:200] or tr('에이전트가 꺼졌어요')))
            self.waiting = {}
            self.ended(self.last[:200] or tr('에이전트가 꺼졌어요'))

    async def send(self, message):
        if not self.alive:
            raise RuntimeError(self.last[:200] if self.process else tr('에이전트가 꺼져 있어요'))
        self.process.stdin.write((json.dumps(message, ensure_ascii=False)+'\n').encode())
        await self.process.stdin.drain()

    async def ask(self, method, params, wait=60, **more):
        self.ids += 1
        key = self.ids
        self.waiting[key] = asyncio.get_running_loop().create_future()
        await self.send(more | dict(id=key, method=method, params=params))
        return await asyncio.wait_for(self.waiting[key], wait)

    def answered(self, m):
        f = self.waiting.pop(m.get('id'), None) if 'method' not in m else None
        if f and not f.done():
            e = m.get('error')
            f.set_exception(RuntimeError(f'{e.get("message", e)} {e.get("data") or ""}'.strip()[:200])) if e else f.set_result(m.get('result'))
        return bool(f)

    async def close(self):
        if self.alive:
            with suppress(ProcessLookupError):
                os.killpg(self.process.pid, 15)
            try:
                await asyncio.wait_for(self.process.wait(), 3)
            except asyncio.TimeoutError:
                with suppress(ProcessLookupError):
                    os.killpg(self.process.pid, 9)
        for j in getattr(self, 'jobs', []):
            j.cancel()


class Agent:
    """한 대화. ask(제목, 내용, 고를 것)는 폰에서 누른 답을, doing(글)은 지금 하는 일을 알린다."""

    def __init__(self, folder, model, free, manner, mcp, ask, doing):
        self.folder, self.model, self.free, self.manner, self.mcp = str(folder), model, free, manner, mcp
        self.ask, self.doing = ask, doing
        self.pipe, self.done, self.say, self.spoke = Pipe(self._heard, self._ended), None, None, False
        self.side = set()
        self.spent = lambda model, **n: None

    async def answer(self, text, say):
        if not self.pipe.alive:
            await self.start()
        self.say, self.spoke, self.done = say, False, asyncio.get_running_loop().create_future()
        await self._prompt(text)
        await self.done

    def _ended(self, why):
        self._finish(RuntimeError(why))

    def _finish(self, error=None):
        if self.done and not self.done.done():
            self.done.set_exception(error) if error else self.done.set_result(None)

    async def _speak(self, piece):
        if piece and self.say and self.done and not self.done.done():
            self.spoke = True
            await self.say(piece)

    async def _pause(self):
        if self.spoke:
            await self._speak(' ')
            self.spoke = False

    def _later(self, job):
        """사람 답을 기다리는 동안에도 에이전트 말은 계속 듣는다."""
        async def run():
            with suppress(RuntimeError, ConnectionError, OSError):
                await job
        t = asyncio.create_task(run())
        self.side.add(t)
        t.add_done_callback(self.side.discard)
        return t

    async def close(self):
        for t in list(self.side):
            t.cancel()
        await self.pipe.close()


class Claude(Agent):
    async def start(self):
        self.counted = {}
        args = ['claude', '--print', '--input-format', 'stream-json', '--output-format', 'stream-json', '--include-partial-messages', '--verbose',
                '--permission-prompt-tool', 'stdio', '--mcp-config', self.mcp['file'], '--allowedTools', 'mcp__maju',
                '--append-system-prompt', self.manner]
        if not self.free:
            args += ['--permission-mode', 'default']
        if self.model:
            args += ['--model', self.model]
        if getattr(self, 'id', None):
            args += ['--resume', self.id]
        else:
            self.id = str(uuid.uuid4())
            args += ['--session-id', self.id]
        await self.pipe.open(*args, folder=self.folder)

    async def _prompt(self, text):
        await self.pipe.send(dict(type='user', message=dict(role='user', content=text)))

    async def stop(self):
        await self.pipe.send(dict(type='control_request', request_id=str(uuid.uuid4()), request=dict(subtype='interrupt')))

    async def _heard(self, m):
        kind = m.get('type')
        if kind == 'stream_event' and not m.get('parent_tool_use_id'):
            e = m['event']
            if e.get('type') == 'content_block_start' and e['content_block'].get('type') == 'text':
                await self._pause()
            elif e.get('type') == 'content_block_delta':
                await self._speak(e['delta'].get('text', ''))
        elif kind == 'assistant':
            for b in m['message'].get('content', []):
                if b.get('type') == 'tool_use' and not b['name'].startswith('mcp__maju'):
                    await self.doing(f'{b["name"].split("__")[-1]} {brief(b.get("input"))}')
        elif kind == 'control_request' and m['request'].get('subtype') == 'can_use_tool':
            self._later(self._allow(m['request_id'], m['request']))
        elif kind == 'rate_limit_event':
            self._limit(m.get('rate_limit_info') or {})
        elif kind == 'result':
            # 켜진 뒤로 쓴 합계가 오므로 늘어난 만큼만 센다. 하위 에이전트가 쓴 것도 들어 있다.
            for model, u in (m.get('modelUsage') or {}).items():
                now = dict(input=u.get('inputTokens', 0), cached=u.get('cacheReadInputTokens', 0), written=u.get('cacheCreationInputTokens', 0), output=u.get('outputTokens', 0))
                old = self.counted.get(model, {})
                self.counted[model] = now
                if now != old:
                    self.spent(model, **{k: v-old.get(k, 0) for k, v in now.items()})
            bad = m.get('is_error') and m.get('subtype') != 'error_during_execution'
            self._finish(RuntimeError(str(m.get('result') or m.get('errors') or m.get('subtype'))[:200]) if bad else None)

    def _limit(self, i):
        """구독 한도. 얼마나 썼는지는 알려줄 때만 온다."""
        minutes = dict(five_hour=300, seven_day=10080).get(i.get('rateLimitType'))
        if minutes and isinstance(i.get('utilization'), (int, float)):
            new = window(minutes, i['utilization']*100, i.get('resetsAt'))
            self.left = [w for w in getattr(self, 'left', []) if w['name'] != new['name']]+[new]

    async def _allow(self, key, r):
        name, given = r['tool_name'], r.get('input') or {}
        if name == 'AskUserQuestion':
            answers = {}
            for q in given.get('questions', []):
                answers[q['question']] = await self.ask(q.get('header') or tr('질문'), q['question'], [o['label'] for o in q.get('options', [])])
            good = all(answers.values())
            back = dict(behavior='allow', updatedInput=given | dict(answers=answers)) if good else dict(behavior='deny', message=tr('사람이 답하지 않았다'))
        elif await self.ask(name.split('__')[-1], given.get('plan', '')[:800] or brief(given), kind=name):
            back = dict(behavior='allow', updatedInput=given)
        else:
            back = dict(behavior='deny', message=tr('사람이 폰에서 거절했다. 다른 방법으로 우회하지 말고 물어봐라.'))
        await self.pipe.send(dict(type='control_response', response=dict(subtype='success', request_id=key, response=back)))


class Codex(Agent):
    def __init__(self, *args):
        super().__init__(*args)
        self.counted = {}

    async def start(self):
        await self.pipe.open('codex', 'app-server', folder=self.folder, env=dict(MAJU_MCP=self.mcp['token']))
        await self.pipe.ask('initialize', dict(clientInfo=dict(name='maju', title='maju', version='1')))
        await self.pipe.send(dict(method='initialized'))
        ask = dict(cwd=self.folder, developerInstructions=self.manner, config=dict(mcp_servers=dict(maju=dict(
            url=self.mcp['url'], bearer_token_env_var='MAJU_MCP', default_tools_approval_mode='approve'))))
        if not self.free:
            # 읽기는 그냥 하고, 고치거나 실행하는 일은 묻는다.
            ask |= dict(approvalPolicy='untrusted', sandbox='read-only', approvalsReviewer='user')
        if self.model:
            ask['model'] = self.model
        old = getattr(self, 'id', None)
        got = await self.pipe.ask('thread/resume' if old else 'thread/start', ask | (dict(threadId=old) if old else {}))
        self.id, self.turn, self.changes, self.using = got['thread']['id'], None, {}, got.get('model', '')

    async def _prompt(self, text):
        self.turn = None
        got = await self.pipe.ask('turn/start', dict(threadId=self.id, input=[dict(type='text', text=text)]))
        self.turn = got['turn']['id']

    async def stop(self):
        if self.turn:
            await self.pipe.ask('turn/interrupt', dict(threadId=self.id, turnId=self.turn), 10)

    async def _heard(self, m):
        if self.pipe.answered(m):
            return
        method, p = m.get('method', ''), m.get('params') or {}
        if 'id' in m:
            return self._later(self._request(m['id'], method, p))
        if method == 'thread/tokenUsage/updated':
            # 이어서 켜면 지난 합계가 다시 오므로 늘어난 만큼만 센다.
            u, old = p['tokenUsage']['total'], self.counted.get(p['threadId'], {})
            now = dict(input=u['inputTokens']-u.get('cachedInputTokens', 0), cached=u.get('cachedInputTokens', 0), written=0, output=u['outputTokens'])
            self.counted[p['threadId']] = now
            if now != old:
                self.spent(self.using, **{k: v-old.get(k, 0) for k, v in now.items()})
            return
        if p.get('threadId', getattr(self, 'id', None)) != getattr(self, 'id', None):
            return
        item = p.get('item') or {}
        if method == 'item/agentMessage/delta':
            await self._speak(p['delta'])
        elif method == 'item/started':
            if item.get('type') == 'agentMessage':
                await self._pause()
            elif item.get('type') == 'commandExecution':
                await self.doing(str(item.get('command', ''))[:200])
            elif item.get('type') == 'fileChange':
                self.changes[item['id']] = [c.get('path', '') for c in item.get('changes', [])]
                await self.doing(tr('파일 고치기 ')+', '.join(self.changes[item['id']])[:200])
            elif item.get('type') == 'mcpToolCall' and item.get('server') != 'maju':
                await self.doing(f'{item.get("server")} {item.get("tool")}')
            elif item.get('type') == 'webSearch':
                await self.doing(tr('검색 ')+str(item.get('query', '')))
        elif method == 'turn/completed':
            t = p.get('turn') or {}
            self._finish(RuntimeError(str((t.get('error') or {}).get('message', tr('실패했어요')))[:200]) if t.get('status') == 'failed' else None)

    async def _request(self, key, method, p):
        yes = dict(decision='accept')
        no = dict(decision='decline')
        active = self.done and not self.done.done() and self.turn and p.get('threadId') == self.id and p.get('turnId') == self.turn
        if method == 'item/commandExecution/requestApproval':
            back = yes if active and await self.ask(tr('명령 실행'), str(p.get('command') or p.get('reason') or '')[:800], kind='command') else no
        elif method == 'item/fileChange/requestApproval':
            back = yes if active and await self.ask(tr('파일 수정'), '\n'.join(self.changes.get(p.get('itemId'), [])) or p.get('reason') or '', kind='file') else no
        elif method == 'item/permissions/requestApproval':
            requested = p.get('permissions') or {}
            details = json.dumps(requested, ensure_ascii=False)
            good = active and len(details) <= 800 and await self.ask(tr('더 넓은 권한'), details+'\n'+(p.get('reason') or ''))
            back = dict(permissions=requested if good else {})
        elif method == 'mcpServer/elicitation/request':
            back = dict(action='accept', content={}) if active and await self.ask(p.get('serverName', tr('도구')), str(p.get('message', ''))[:800]) else dict(action='decline')
        elif method == 'item/tool/requestUserInput':
            back = dict(answers={q['id']: dict(answers=[a] if (a := await self.ask(
                q.get('header') or tr('질문'), q['question'], [o['label'] for o in q.get('options') or []])) else []) for q in p.get('questions', [])} if active else {})
        else:
            return await self.pipe.send(dict(id=key, error=dict(code=-32601, message='not supported')))
        await self.pipe.send(dict(id=key, result=back))


class Acp(Agent):
    """Agent Client Protocol을 쓰는 에이전트면 무엇이든. 실행 명령만 알면 된다."""
    fresh = True

    def words(self):
        return shlex.split(self.command)

    async def begin(self, can, hands):
        """대화를 새로 열거나, 할 수 있으면 하던 대화를 잇는다."""
        given = dict(cwd=self.folder, mcpServers=[hands])
        if getattr(self, 'id', None) and can.get('loadSession'):
            return await self.pipe.ask('session/load', given | dict(sessionId=self.id), jsonrpc='2.0')
        self.fresh = True
        got = await self.pipe.ask('session/new', given, jsonrpc='2.0')
        self.id = got['sessionId']
        return got

    async def start(self):
        self.asks, self.loading = {}, True
        await self.pipe.open(*self.words(), folder=self.folder)
        about = await self.pipe.ask('initialize', dict(protocolVersion=1, clientCapabilities={}, clientInfo=dict(name='maju', version='1')), jsonrpc='2.0')
        can = (about or {}).get('agentCapabilities') or {}
        if (can.get('mcpCapabilities') or {}).get('http'):
            hands = dict(type='http', name='maju', url=self.mcp['url'], headers=[dict(name='Authorization', value='Bearer '+self.mcp['token'])])
        else:
            hands = dict(name='maju', command=sys.executable, args=[str(Path(__file__).with_name('bridge.py'))],
                         env=[dict(name='MAJU_URL', value=self.mcp['url']), dict(name='MAJU_TOKEN', value=self.mcp['token'])])
        got = await self.begin(can, hands)
        self.using = self.model
        for o in (got or {}).get('configOptions') or []:
            if o.get('category') == 'model' or o.get('id') == 'model':
                self.using = self.model or str(o.get('currentValue') or '')
                if self.model:
                    await self.pipe.ask('session/set_config_option', dict(sessionId=self.id, configId=o['id'], value=self.model), jsonrpc='2.0')
        self.loading = False

    async def _prompt(self, text):
        # ACP에는 말투를 따로 넣을 자리가 없어 첫 말 앞에 붙인다.
        text = tr('<로봇 안내>\n{0}\n</로봇 안내>\n\n{1}', self.manner, text) if self.fresh else text
        self.fresh = False

        async def run():
            try:
                got = await self.pipe.ask('session/prompt', dict(sessionId=self.id, prompt=[dict(type='text', text=text)]), 3600, jsonrpc='2.0')
                self._finish()
                await self.count((got or {}).get('usage') or {})
            except (RuntimeError, asyncio.TimeoutError) as e:
                self._finish(RuntimeError(str(e)))
        self._later(run())

    async def count(self, u):
        """알려주지 않는 에이전트도 있다. 그러면 세지 않는다."""
        self.spent(self.using, input=u.get('inputTokens') or 0, cached=u.get('cachedReadTokens') or 0, written=u.get('cachedWriteTokens') or 0,
                   output=(u.get('outputTokens') or 0)+(u.get('thoughtTokens') or 0))

    async def stop(self):
        await self.pipe.send(dict(jsonrpc='2.0', method='session/cancel', params=dict(sessionId=self.id)))
        # 기다리던 허락에 답해 주지 않으면 에이전트가 멈추지 못한다.
        for key, job in list(self.asks.items()):
            job.cancel()
            await self.pipe.send(dict(jsonrpc='2.0', id=key, result=dict(outcome=dict(outcome='cancelled'))))
        self.asks.clear()

    async def _heard(self, m):
        if self.pipe.answered(m):
            return
        p = m.get('params') or {}
        if m.get('method') == 'session/request_permission':
            if self.loading or p.get('sessionId') != self.id or not self.done or self.done.done():
                return await self.pipe.send(dict(jsonrpc='2.0', id=m['id'], result=dict(outcome=dict(outcome='cancelled'))))
            self.asks[m['id']] = self._later(self._allow(m['id'], p))
            return
        if 'id' in m and 'method' in m:
            return await self.pipe.send(dict(jsonrpc='2.0', id=m['id'], error=dict(code=-32601, message='not supported')))
        u = p.get('update') or {}
        if self.loading or p.get('sessionId') != self.id:
            return
        if u.get('sessionUpdate') == 'agent_message_chunk':
            await self._speak((u.get('content') or {}).get('text', ''))
        elif u.get('sessionUpdate') == 'tool_call':
            await self._pause()
            if not mine(u):
                await self.doing(f'{u.get("title", "")} {brief(u["rawInput"]) if u.get("rawInput") else ""}')

    async def _allow(self, key, p):
        call, options = p.get('toolCall') or {}, p.get('options') or []
        kind = call.get('kind')
        good = await self.ask(call.get('title') or tr('도구 사용'), brief(call.get('rawInput') or {}), kind=kind if kind in ('edit', 'execute', 'delete', 'move', 'read', 'search', 'fetch') else '')
        found = next((o['optionId'] for o in options if o.get('kind') == ('allow_once' if good else 'reject_once')), None)
        if self.asks.pop(key, None):
            await self.pipe.send(dict(jsonrpc='2.0', id=key, result=dict(outcome=dict(outcome='selected', optionId=found) if found else dict(outcome='cancelled'))))


class OpenCode(Acp):
    def __init__(self, *args):
        super().__init__(*args)
        self.seen = set()

    async def count(self, u):
        from .tasks import opencode, spent_in
        for model, n in spent_in((await opencode('get', f'/api/session/{self.id}/message?limit=100&order=desc'))['data'], self.seen):
            self.spent(model, **n)

    def words(self):
        return ['opencode', 'acp']

    async def begin(self, can, hands):
        # 물어보기 규칙은 대화를 만들 때만 넣을 수 있다.
        if not getattr(self, 'id', None):
            from .tasks import opencode
            made = dict(title=tr('마주와 대화'), location=dict(directory=self.folder))
            if not self.free:
                made['permissions'] = ASKS
            self.id = (await opencode('post', '/api/session', made))['data']['id']
        return await self.pipe.ask('session/load', dict(sessionId=self.id, cwd=self.folder, mcpServers=[hands]), jsonrpc='2.0')


KINDS = dict(claude=Claude, codex=Codex, opencode=OpenCode, acp=Acp)


class Agents:
    """고른 에이전트 하나를 켜 두고 말을 전한다."""

    def __init__(self, settings, token, url, manner, ask, doing, folder=DATA, spent=lambda who, model, **n: None):
        self.settings, self.token, self.url, self.manner = settings, token, url, manner
        self.ask, self.doing, self.data, self.spent = ask, doing, folder, spent
        self.now, self.key, self.lock = None, None, asyncio.Lock()
        # 빌려 쓸 도구가 바뀌면 달라지는 값. 달라지면 하던 대화를 이어서 다시 켠다.
        self.hands = str

    @property
    def on(self):
        return self.settings.brain in KINDS

    def place(self):
        """고른 폴더가 없으면 홈에서 시작한다. 그래야 어느 프로젝트든 이름만 말해도 된다."""
        return Path(self.settings.agent_folder or Path.home())

    def _file(self):
        """토큰이 명령줄에 보이지 않게 파일로 건넨다."""
        path = self.data/'agent-mcp.json'
        maju = dict(type='http', url=self.url, alwaysLoad=True, headers=dict(Authorization='Bearer '+self.token))
        write_private(path, json.dumps(dict(mcpServers=dict(maju=maju))))
        return str(path)

    def program(self):
        if self.settings.brain != 'acp':
            return self.settings.brain
        words = shlex.split(self.settings.agent_command)
        if not words:
            raise RuntimeError(tr('에이전트 실행 명령을 적어 주세요'))
        return words[0]

    async def ready(self):
        s = self.settings
        key = s.brain, s.agent_command, s.agent_model, s.agent_folder, s.agent_access, self.manner(), self.hands()
        async with self.lock:
            if self.key != key:
                await self._drop()
                program = self.program()
                if not shutil.which(program):
                    raise RuntimeError(tr('{0} 명령이 이 Mac에 없어요', program))
                self.now = KINDS[s.brain](self.place(), s.agent_model, s.agent_access == 'own', self.manner(),
                                          dict(url=self.url, token=self.token, file=self._file() if s.brain == 'claude' else None), self.ask, self.doing)
                self.now.command, self.now.spent = s.agent_command, partial(self.spent, s.brain)
                if s.agent_resume:
                    self._recall(self.now)
                self.key = key
            if not self.now.pipe.alive:
                try:
                    await self.now.start()
                except BaseException:
                    # 반쯤 켜진 채로 두면 다음 말을 받지 못한다.
                    await self._drop()
                    self._note(None)
                    raise
            self._note(self.now)
            return self.now

    def _which(self):
        s = self.settings
        return [s.brain, s.agent_command, str(self.place()), s.agent_access]

    def _note(self, agent):
        """서버를 껐다 켜도 하던 대화를 잇게 적어 둔다."""
        path = self.data/'agent-session.json'
        if not self.settings.agent_resume or agent is None or not getattr(agent, 'id', None):
            path.unlink(missing_ok=True)
            return
        write_private(path, json.dumps(dict(which=self._which(), id=agent.id, at=time.time())))

    def _recall(self, agent):
        try:
            old = json.loads(read_private(self.data/'agent-session.json'))
            if old['which'] == self._which() and time.time()-old['at'] < KEEP:
                agent.id, agent.fresh = old['id'], False
        except (OSError, ValueError, KeyError, TypeError):
            pass

    async def answer(self, text, situation, say):
        agent = await self.ready()
        await agent.answer(tr('[상황] {0}\n\n{1}', situation, text), say)

    async def stop(self):
        agent = self.now
        done = agent and agent.done
        if not done or done.done() or not agent.pipe.alive:
            return
        with suppress(RuntimeError, ConnectionError, OSError, asyncio.TimeoutError):
            await agent.stop()
        if not done.done():
            await asyncio.wait({done}, timeout=5)
        if not done.done():
            # 말을 듣지 않으면 끈다. 다음에 말을 걸면 하던 대화를 이어서 켠다.
            agent._finish()
            await agent.pipe.close()

    async def _drop(self):
        old, self.now, self.key = self.now, None, None
        if old:
            self.token = secrets.token_urlsafe(24)
            await old.close()
            if old.mcp['file']:
                Path(old.mcp['file']).unlink(missing_ok=True)

    async def close(self):
        """서버를 끌 때. 대화는 남겨 둔다."""
        async with self.lock:
            await self._drop()

    async def forget(self):
        async with self.lock:
            await self._drop()
            self._note(None)

    def remember_session(self):
        self._note(self.now)

    async def models(self):
        """고를 수 있는 모델. 비어 있어도 이름을 직접 적을 수 있다."""
        kind = self.settings.brain
        if kind == 'acp':
            return []
        if kind == 'claude':
            return ['sonnet', 'opus', 'haiku']
        if kind == 'codex':
            pipe = Pipe(lambda m: self._pass(pipe, m), lambda why: None)
            try:
                await pipe.open('codex', 'app-server', folder=str(self.place()))
                await pipe.ask('initialize', dict(clientInfo=dict(name='maju', title='maju', version='1')), 20)
                await pipe.send(dict(method='initialized'))
                return [m['id'] for m in (await pipe.ask('model/list', dict(includeHidden=False), 20))['data']]
            finally:
                await pipe.close()
        p = await asyncio.create_subprocess_exec('opencode', 'models', env=environment(), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        out, _ = await asyncio.wait_for(p.communicate(), 20)
        return [x.strip() for x in out.decode().splitlines() if '/' in x and ' ' not in x.strip()]

    async def limits(self):
        """Codex 구독의 남은 한도. 켜져 있는 대화가 있으면 거기에 묻는다."""
        if isinstance(self.now, Codex) and self.now.pipe.alive:
            return await self.now.pipe.ask('account/rateLimits/read', {}, 15)
        pipe = Pipe(lambda m: self._pass(pipe, m), lambda why: None)
        try:
            await pipe.open('codex', 'app-server', folder=str(self.place()))
            await pipe.ask('initialize', dict(clientInfo=dict(name='maju', title='maju', version='1')), 20)
            await pipe.send(dict(method='initialized'))
            return await pipe.ask('account/rateLimits/read', {}, 15)
        finally:
            await pipe.close()

    async def _pass(self, pipe, m):
        pipe.answered(m)
