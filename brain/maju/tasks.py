"""긴 일을 이 Mac의 OpenCode 서비스에 맡긴다. 시작과 허락은 폰 화면을 눌러야만 된다."""
import asyncio
from contextlib import suppress
from itertools import count
import json
from pathlib import Path
import re
import time

from .i18n import tr

SECRET = re.compile(r'(?i)(sk-[\w-]{12,}|gh[pousr]_\w{16,}|xox\w-[\w-]{10,}|AKIA\w{12,}|eyJ[\w-]{20,}[\w.-]*'
                    r'|(?<=bearer )\S{8,})')
ASSIGNMENT = re.compile(r'''(?i)((?:password|api[-_]?key|token|client_secret|x-management-key)["']?\s*[:=]\s*)(?:"[^"\n]*"|'[^'\n]*'|[^\s,;]+)''')
RULES = [dict(action=a, resource='*', effect='ask') for a in ('edit', 'shell', 'external_directory')]
LIVE = ('running', 'permission', 'question')


def hide(text):
    return SECRET.sub('●●●', ASSIGNMENT.sub(r'\1●●●', text))


def spent_in(messages, seen):
    """끝난 답마다 한 번씩 (모델, 토큰)을 준다."""
    for m in messages:
        n = m.get('tokens')
        if m['type'] != 'assistant' or not n or m['id'] in seen or not m.get('time', {}).get('completed'):
            continue
        seen.add(m['id'])
        cache = n.get('cache') or {}
        yield (m.get('model') or {}).get('id', ''), dict(input=n.get('input', 0), cached=cache.get('read', 0), written=cache.get('write', 0),
                                                         output=n.get('output', 0)+n.get('reasoning', 0))


async def opencode(method, path, body=None):
    args = ['opencode', 'api', method, path]
    if body is not None:
        args += ['--data', json.dumps(body, ensure_ascii=False)]
    process = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(process.communicate(), 20)
    except asyncio.TimeoutError:
        raise RuntimeError(tr('OpenCode가 대답하지 않아요'))
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            await process.communicate()
    if process.returncode:
        raise RuntimeError((err or out).decode()[:300] or tr('OpenCode 요청 실패'))
    return json.loads(out) if out.strip() else None


class Tasks:
    def __init__(self, settings, changed, api=opencode, spent=lambda who, model, **n: None):
        self.settings, self.changed, self.api, self.spent, self.seen = settings, changed, api, spent, set()
        self.items, self.ids = {}, count(1)

    def names(self):
        return {Path(p).name: p for p in self.settings.projects}

    def public(self):
        return [{k: v for k, v in t.items() if k not in ('session', 'path', 'waiting')} for t in self.items.values()]

    def propose(self, project, instruction):
        if not isinstance(instruction, str) or not instruction.strip():
            raise ValueError(tr('맡길 일을 입력하세요.'))
        names = self.names()
        if project:
            if not isinstance(project, str) or project not in names:
                raise ValueError(tr('등록하지 않은 폴더예요. 프로젝트를 생략하면 기본 폴더에서 시작해요.'))
            path = names[project]
        elif self.settings.projects:
            path = self.settings.projects[0]
            project = Path(path).name
        else:
            path = self.settings.agent_folder or str(Path.home())
            project = Path(path).name if self.settings.agent_folder else tr('홈 폴더')
        if not Path(path).is_dir():
            raise ValueError(tr('없는 폴더: {0}', path))
        key = next(self.ids)
        self.items[key] = dict(id=key, project=project, path=path, instruction=hide(instruction)[:2000],
                               state='confirm', now='', result='', files=[], ask=None, began=time.time(), ended=None)
        while len(self.items) > 12:
            old = next((k for k, t in self.items.items() if t['state'] not in LIVE), None)
            if old is None:
                break
            del self.items[old]
        return self.items[key]

    async def press(self, key, button, choice=None):
        """폰 화면에서 누른 단추. 말이나 LLM은 이 함수를 부르지 않는다."""
        t = self.items.get(key)
        if not t:
            return
        if t['state'] == 'confirm':
            if button != 'start' or not self.settings.allow_tasks:
                t['state'] = 'cancelled'
            else:
                t['state'], t['began'] = 'running', time.time()
                try:
                    body = dict(title=tr('마주: {0}', t["instruction"][:40]), location=dict(directory=t['path']),
                                permissions=RULES)
                    if self.settings.agent:
                        body['agent'] = self.settings.agent
                    t['session'] = (await self.api('post', '/api/session', body))['data']['id']
                    if self.settings.allow_tasks:
                        await self.api('post', f'/api/session/{t["session"]}/prompt', dict(text=t['instruction']))
                    else:
                        self._end(t, 'cancelled', '')
                except (RuntimeError, KeyError, OSError) as e:
                    self._end(t, 'failed', str(e))
        elif button == 'stop':
            await self.stop(key)
        elif t['state'] == 'permission' and button in ('once', 'reject'):
            if not self.settings.allow_tasks:
                button = 'reject'
            request, t['waiting'], t['ask'], t['state'] = t['waiting'], None, None, 'running'
            await self.api('post', f'/api/session/{t["session"]}/permission/{request}/reply', dict(decision=button))
        elif t['state'] == 'question' and button == 'answer':
            if not self.settings.allow_tasks or not t['waiting'] or choice not in [o['value'] for o in t['ask']['options']]:
                return
            form, name = t['waiting']
            t['waiting'], t['ask'], t['state'] = None, None, 'running'
            await self.api('post', f'/api/session/{t["session"]}/form/{form}/reply', dict(answer={name: choice}))
        await self.changed(t)

    async def tell(self, key, text):
        t = self.items.get(key)
        if not t or not t.get('session') or t['state'] == 'permission':
            raise ValueError(tr('지금은 그 작업에 말을 보낼 수 없어요'))
        await self.api('post', f'/api/session/{t["session"]}/prompt', dict(text=text))
        t['state'], t['ended'], t['began'] = 'running', None, time.time()

    async def stop(self, key):
        t = self.items.get(key)
        if t and t['state'] in LIVE:
            await self.api('post', f'/api/session/{t["session"]}/interrupt')
            self._end(t, 'stopped', tr('중단했어요'))
            await self.changed(t)

    def _end(self, t, state, result):
        t.update(state=state, result=hide(result)[:6000], ask=None, waiting=None, now='', ended=time.time())

    async def _look(self, t):
        base = f'/api/session/{t["session"]}'
        waiting = (await self.api('get', base+'/permission'))['data']
        if waiting:
            w = waiting[0]
            what = {'shell': tr('명령 실행'), 'edit': tr('파일 수정'), 'external_directory': tr('프로젝트 밖 폴더 사용')}
            t.update(state='permission', waiting=w['id'], ask=dict(
                title=what.get(w['action'], w['action']), text=hide('\n'.join(w['resources']) or w.get('message', ''))[:800]))
            return
        forms = (await self.api('get', base+'/form'))['data']
        if forms:
            q = next((f for f in forms[0]['fields'] if f.get('type') == 'string' and f.get('options')), None)
            if q and len(forms[0]['fields']) == 1:
                options = [o if isinstance(o, dict) else dict(value=o, label=o) for o in q['options']]
                t.update(state='question', waiting=(forms[0]['id'], q['key']), ask=dict(
                    title=forms[0]['title'], text=hide(q.get('description') or q.get('title') or '')[:600],
                    options=[dict(value=o['value'], label=o.get('label') or o['value']) for o in options][:4]))
            else:
                t.update(state='question', waiting=None, ask=dict(
                    title=forms[0]['title'], text=tr('답이 길어서 터미널의 OpenCode에서 답해 주세요'), options=[]))
            return
        t.update(state='running', ask=None, waiting=None)
        info = (await self.api('get', base))['data']
        messages = (await self.api('get', base+'/message?limit=6&order=desc'))['data']
        for model, n in spent_in(messages, self.seen):
            self.spent('task', model, **n)
        mine = [m for m in messages if m['type'] == 'assistant']
        for part in reversed(mine[0]['content'] if mine else []):
            if part['type'] == 'tool':
                given = part.get('state', {}).get('input') or {}
                given = given if isinstance(given, dict) else {}
                detail = given.get('path') or given.get('command') or given.get('pattern') or given.get('description') or ''
                t['now'] = hide(f'{part["name"].split("__")[-1]} {Path(detail).name if given.get("path") else detail}')[:80].strip()
                break
        t['files'] = sorted({*t['files'], *(f for m in mine for f in m.get('snapshot', {}).get('files', []))})[:40]
        when = info['time']
        if when.get('idle', 0) >= max(when.get('busy', 0), t['began']*1000):
            texts = [p['text'] for m in mine for p in m['content'] if p['type'] == 'text']
            good = info.get('outcome') == 'succeeded'
            self._end(t, 'done' if good else 'failed', texts[0] if texts else (tr('끝났어요') if good else tr('실패했어요')))

    async def watch(self):
        while True:
            for t in list(self.items.values()):
                if t['state'] not in LIVE or not t.get('session'):
                    continue
                before = json.dumps(t, ensure_ascii=False, default=str)
                try:
                    await self._look(t)
                except (RuntimeError, KeyError, TypeError, ValueError) as e:
                    t['misses'] = t.get('misses', 0)+1
                    if t['misses'] > 20:
                        self._end(t, 'failed', tr('OpenCode와 연결이 끊겼어요: {0}', e))
                else:
                    t['misses'] = 0
                if json.dumps(t, ensure_ascii=False, default=str) != before:
                    await self.changed(t)
            await asyncio.sleep(1.2)
