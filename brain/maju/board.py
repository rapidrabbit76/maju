"""작업 알림판. 이 Mac의 에이전트들이 일하는 중인지, 허락을 기다리는지, 끝났는지 모은다. LLM은 부르지 않는다."""
import asyncio
from contextlib import suppress
import json
from pathlib import Path
import time

from .i18n import tr
from .tasks import hide

ORDER = ('wait', 'failed', 'work', 'done')
EVENTS = dict(UserPromptSubmit='start', PostToolUse='tool', PostToolUseFailure='tool', PermissionRequest='wait', Stop='done', StopFailure='failed', SessionEnd='gone')
OPENCODE = {'session.execution.started': 'start', 'session.tool.success': 'tool', 'session.tool.failed': 'tool', 'permission.asked': 'wait', 'form.created': 'wait',
            'session.execution.succeeded': 'done', 'session.execution.failed': 'failed', 'session.execution.interrupted': 'gone', 'session.deleted': 'gone'}
# 이보다 짧은 일은 끝났다고 알리지 않는다. 바로 앞에서 보고 있었을 테니까.
LONG = 20
# 스스로 풀리는 허락도 있어서 잠깐 기다렸다가 알린다.
PATIENCE = 3
KEEP = dict(done=600, failed=1800, work=7200, wait=7200)


class Board:
    def __init__(self, changed, ring, mine=lambda session: False, clock=time.time):
        """changed()는 목록이 바뀌었을 때, ring(항목)은 사람에게 알려야 할 때 부른다. mine은 로봇이 스스로 시킨 일이다."""
        self.changed, self.ring, self.mine, self.clock = changed, ring, mine, clock
        self.items = {}

    def public(self):
        rows = sorted(self.items.values(), key=lambda i: (ORDER.index(i['state']), -i['at']))
        return [{k: i[k] for k in ('key', 'agent', 'project', 'what', 'state', 'since')} for i in rows][:8]

    async def hear(self, agent, data):
        """Claude Code와 Codex의 훅이 보낸 것."""
        what = EVENTS.get(data.get('hook_event_name'))
        # 하위 에이전트의 소식은 본 일의 상태가 아니다.
        if what and data.get('session_id') and not data.get('agent_id'):
            said = data.get('prompt') if what == 'start' else data.get('tool_name') if what == 'wait' else None
            await self.move(agent, str(data['session_id']), what, Path(str(data.get('cwd') or '')).name, said)

    async def move(self, agent, session, what, project='', said=None):
        key, now = f'{agent}/{session}', self.clock()
        if self.mine(session):
            return
        i = self.items.get(key)
        if what == 'gone':
            # 끝나고 닫은 것은 사람이 볼 때까지 남겨 둔다.
            if i and i['state'] not in ('done', 'failed') and self.items.pop(key, None):
                await self.changed()
            return
        if what == 'tool':
            # 늦게 도착한 소식이 끝난 일을 되살리지 않게 한다.
            if i and i['state'] in ('done', 'failed') and now-i['at'] < 3:
                return
            what = 'start' if not i or i['state'] in ('done', 'failed') else 'work'
        before = i and i['state']
        i = i or dict(key=key, agent=agent, project='', what='', state='', since=now, began=now)
        state = 'work' if what in ('start', 'work') else what
        if what == 'start':
            i.update(began=now, what='')
        if said and state == 'work':
            i['what'] = hide(' '.join(str(said).split()))[:80]
        i.update(project=project or i['project'] or '?', state=state, at=now, asks=str(said or '')[:40] if state == 'wait' else '')
        if state != before or what == 'start':
            i['since'] = now
        self.items[key] = i
        if state == before and what != 'start':
            return
        await self.changed()
        if state == 'wait':
            asyncio.get_running_loop().call_later(PATIENCE, self._still, key, now)
        elif state in ('done', 'failed') and now-i['began'] >= LONG:
            await self.ring(i)

    async def rename(self, key, title):
        i = self.items.get(key)
        if i and title:
            i['what'] = hide(' '.join(str(title).split()))[:80]
            await self.changed()

    def _still(self, key, since):
        i = self.items.get(key)
        if i and i['state'] == 'wait' and i['since'] == since:
            self.job = asyncio.ensure_future(self.ring(i))

    async def tidy(self):
        now = self.clock()
        old = [k for k, i in self.items.items() if now-i['at'] > KEEP[i['state']]]
        for k in old:
            del self.items[k]
        if old:
            await self.changed()

    async def clear(self):
        """끝난 것만 치운다."""
        self.items = {k: i for k, i in self.items.items() if i['state'] in ('work', 'wait')}
        await self.changed()


def words(i):
    """소리 내어 알릴 말."""
    return dict(wait=tr('{0}에서 허락을 기다리고 있어요', i['project']), done=tr('{0} 작업이 끝났어요', i['project']), failed=tr('{0} 작업이 실패했어요', i['project']))[i['state']]


async def follow_opencode(board, api, on):
    """OpenCode는 훅을 깔지 않아도 소식을 흘려보낸다. on()이 참인 동안만 듣는다."""
    known = {}
    while True:
        if not on():
            await asyncio.sleep(3)
            continue
        process = None
        try:
            process = await asyncio.create_subprocess_exec('opencode', 'api', 'get', '/api/event', stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                                                           stderr=asyncio.subprocess.DEVNULL, limit=2**24)
            while on():
                line = await asyncio.wait_for(process.stdout.readline(), 90)
                if not line:
                    break
                if not line.startswith(b'data:'):
                    continue
                e = json.loads(line[5:])
                if e.get('type') == 'session.renamed':
                    await board.rename(f'opencode/{e["data"]["sessionID"]}', e['data'].get('title'))
                    continue
                what, session = OPENCODE.get(e.get('type')), (e.get('data') or {}).get('sessionID')
                if not what or not session:
                    continue
                if session not in known:
                    known[session] = (await api('get', f'/api/session/{session}'))['data'] if what != 'gone' else {}
                about = known[session]
                if about.get('parentID'):
                    continue
                where = (about.get('location') or {}).get('directory') or about.get('directory') or ''
                await board.move('opencode', session, what, Path(where).name, about.get('title') if what == 'start' else None)
                if what in ('done', 'failed', 'gone'):
                    known.pop(session, None)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, asyncio.TimeoutError):
            pass
        finally:
            if process:
                if process.returncode is None:
                    with suppress(ProcessLookupError):
                        process.kill()
                await process.communicate()
        await asyncio.sleep(5)
