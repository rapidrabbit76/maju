"""에이전트가 로봇을 쓰는 문(MCP). 도구 설명과 실행이 여기 있다. 몸의 한계와 권한은 server와 body가 지킨다."""
import asyncio
import json
from itertools import count
import time

from aiohttp import ClientError, web

from .i18n import tr
from .plugins import ALLOWS
from .mind import NEED, Photo, TEXT, TOOLS as MIND, tool
from .screen import KINDS, clean, stay, words

VERSIONS = ('2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05')
SCREEN_APP = 9
ABOUT = ('마주는 책상 위 로봇이다. 팔 끝에 달린 폰이 얼굴이자 화면이다. 사람은 떨어져서 본다. '
         '결과나 진행 상황은 show_screen으로 띄우고 같은 id로 고쳐 보낸다. 결정이 필요하면 ask_person으로 묻는다. 말은 say로 한두 문장만 한다.')

BLOCK = dict(type='object', required=['type'], properties=dict(
    type=dict(type='string', enum=list(KINDS), description=(
        'text: text / number: value(12자), label / list: items / table: rows(첫 줄은 제목) / progress: value(0~100), label / '
        'chart: values, labels, style, label / image: source / buttons: items(4개까지, 화면에 하나만)')),
    text=TEXT, value=dict(type=['string', 'number']), label=TEXT, items=dict(type='array', items=TEXT),
    rows=dict(type='array', items=dict(type='array', items=TEXT), description='12줄 4칸까지'),
    values=dict(type='array', items=dict(type='number')), labels=dict(type='array', items=TEXT),
    style=dict(type='string', enum=['line', 'bar']),
    source=dict(type='string', description='이 Mac에 있는 그림 파일의 전체 경로, 또는 data:image 주소')))
WAIT = dict(type='number', description='기다릴 초. 기본 45, 최대 50')

OWN = [
    tool('robot_status', '로봇의 지금 상태: 폰 연결, 자세, 앞에 사람이 보이는지, 띄워 둔 화면'),
    tool('say', '로봇이 소리 내어 말하고 자막으로도 보인다. 한두 문장. 마크다운과 주소는 넣지 않는다', ('text',), text=TEXT),
    tool('show_screen', '폰에 화면을 띄운다. 같은 id로 다시 부르면 그 자리에서 바뀐다. 그사이 사람이 누른 단추가 있으면 함께 알려준다', ('id', 'title', 'blocks'),
         id=dict(type='string', description='이 화면의 이름. 예: deploy'), title=TEXT, blocks=dict(type='array', items=BLOCK, description='위에서 아래로. 12개까지'),
         seconds=dict(type='number', description='생략하면 사람이 정해 둔 시간 뒤에 저절로 닫힌다. 더 빨리 닫을 때만 적는다. 고쳐 보내면 시간을 다시 센다'),
         layout=dict(type='string', enum=['auto', 'portrait', 'landscape'], description='auto는 길면 세로로 돌린다')),
    tool('close_screen', '띄운 화면을 닫는다. id를 빼면 네가 띄운 것을 모두 닫는다', id=TEXT),
    tool('ask_person', '사람에게 묻고 폰에서 누른 답을 받는다. 답이 늦으면 id를 돌려주니 wait_press로 이어서 기다린다', ('question', 'options'),
         question=TEXT, options=dict(type='array', items=TEXT, description='2~4개. 하나에 16자까지'), detail=dict(type='string', description='고르는 데 필요한 설명'), seconds=WAIT),
    tool('wait_press', '띄워 둔 화면에서 사람이 단추를 누를 때까지 기다린다', ('id',), id=TEXT, seconds=WAIT)]
TOOLS = OWN+[t for t in MIND if t['name'] in ('act', 'look', 'move_head', 'set_posture', 'set_speed')]
# 말로 시킨 에이전트는 기본 대화가 하는 일을 모두 한다. 밖에서 붙은 에이전트가 이름이나 얼굴을 바꾸지는 못한다.
VOICE = [t for t in TOOLS if t['name'] != 'say']+[t for t in MIND if t['name'] in ('set_face', 'set_names', 'get_weather', 'set_timer', 'remember', 'recall', 'forget_memory')]


class Gate:
    def __init__(self, brain):
        self.brain, self.asks = brain, count(1)
        self.photo_prompt = asyncio.Lock()

    def who(self, request):
        kind, _, token = request.headers.get('Authorization', '').partition(' ')
        return self.brain.guest(token.strip()) if kind.lower() == 'bearer' and token else None

    def tools(self, who):
        off = {t for k, names in NEED.items() if not getattr(self.brain.settings, k) for t in names}
        # 말로 시킨 에이전트는 대답이 곧 말이라 say가 없다.
        if who.startswith('plugin:'):
            may = self.brain.plugins.items.get(who[7:], {}).get('permissions', ())
            return [t for t in TOOLS if t['name'] not in off and any(t['name'] in ALLOWS[p] for p in may)]
        given = [self.brain.mind.with_faces(t) for t in (VOICE if who == 'voice' else TOOLS) if t['name'] not in off]
        return self.brain.plugins.over(given) if who == 'voice' else given

    async def handle(self, request):
        guest = self.who(request)
        if not guest:
            raise web.HTTPUnauthorized(headers={'WWW-Authenticate': 'Bearer'})
        try:
            m = await request.json()
        except ValueError:
            m = None
        if not isinstance(m, dict):
            return self.back(None, error=dict(code=-32600, message=tr('요청 하나를 JSON 객체로 보내야 한다')), status=400)
        if 'id' not in m:
            return web.Response(status=202)
        method, p = m.get('method'), m.get('params') or {}
        if method == 'initialize':
            asked = p.get('protocolVersion')
            return self.back(m['id'], dict(protocolVersion=asked if asked in VERSIONS else VERSIONS[0], capabilities=dict(tools={}),
                                           serverInfo=dict(name='maju', title='Maju', version='1'), instructions=tr(ABOUT)))
        if method == 'tools/list':
            return self.back(m['id'], dict(tools=[dict(name=t['name'], description=t['description'], inputSchema=t['input_schema'], _meta={'anthropic/alwaysLoad': True}) for t in self.tools(guest[0])]))
        if method == 'tools/call':
            return self.back(m['id'], await self.call(guest, p.get('name'), p.get('arguments') or {}))
        if method == 'ping':
            return self.back(m['id'], {})
        return self.back(m['id'], error=dict(code=-32601, message=tr('없는 요청')))

    def back(self, key, result=None, error=None, status=200):
        body = dict(jsonrpc='2.0', id=key) | (dict(error=error) if error else dict(result=result))
        return web.json_response(body, status=status, dumps=lambda d: json.dumps(d, ensure_ascii=False))

    async def call(self, guest, name, given):
        bad = False
        try:
            if name not in [t['name'] for t in self.tools(guest[0])]:
                raise ValueError(tr('없거나 콘솔의 권한에서 꺼 둔 도구: {0}', name))
            run = getattr(self, 'do_'+name, None)
            # 말로 시킨 에이전트에게는 플러그인이 바꾼 도구가 보인다.
            out = await self.brain.plugins.tool(name, given) if run and guest[0] == 'voice' else None
            if out is None:
                out = await run(guest, given) if run else await self.brain.use_tool(name, given)
        except KeyError as e:
            out, bad = tr('빠진 값: {0}', e.args[0]), True
        except (ValueError, TypeError, RuntimeError, ClientError, asyncio.TimeoutError) as e:
            out, bad = str(e) or type(e).__name__, True
        if isinstance(out, Photo):
            return dict(content=[dict(type='text', text=tr('방금 찍은 사진이다')), dict(type='image', data=out.data, mimeType='image/jpeg')], isError=False)
        text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        return dict(content=[dict(type='text', text=text)], isError=bad)

    def screen_ready(self):
        """폰이 없으면 띄워만 두고, 옛 앱이면 알려준다."""
        b = self.brain
        if not b.phone or b.phone.closed:
            return False
        b.need_app(SCREEN_APP)
        return True

    # 도구

    async def do_robot_status(self, guest, given):
        b = self.brain
        s = b.body.snapshot()
        return dict(name=b.settings.names[0], phone=tr('연결됨') if b.phone and not b.phone.closed else tr('끊김'), posture=s['state'],
                    person_in_front=bool(s['face']), voice=tr('삐쀼 소리와 자막') if b.settings.voice == 'beep' else tr('사람 목소리와 자막'),
                    talking=bool(b.talk and not b.talk.done()), hot=bool(s['hot']), note=s['note'],
                    my_screens=[x['name'] for x in b.screens.items.values() if x['who'] == guest[0]])

    async def do_look(self, guest, given):
        """사람이 말로 시킨 것이 아니면 폰에서 허락을 눌러야만 찍는다."""
        b = self.brain
        if guest[0] == 'voice':
            return await b.look()
        if self.photo_prompt.locked() or b.shot:
            raise ValueError(tr('이미 사진을 찍는 중이다'))
        async with self.photo_prompt:
            b.need_app(12)
            phone, yes, name = b.phone, tr('찍기'), f'ask-{next(self.asks)}'
            try:
                await b.screens.put('look', guest[1], name, tr('사진을 찍어도 될까요?'), clean([
                    dict(type='text', text=tr('{0}에게 카메라 사진 한 장을 보내요.', guest[1])), dict(type='buttons', items=[yes, tr('안 돼요')])]), 60, 'auto')
                got = await b.screens.wait('look', name, 45)
            finally:
                await b.screens.close('look', name)
            if got != yes or phone is not b.phone:
                raise ValueError(tr('사람이 사진을 허락하지 않았다. 다시 조르지 마라'))
            who = guest[0]

            def allowed():
                if who.startswith('plugin:'):
                    return who[7:] in b.plugins.runners and any(tool['name'] == 'look' for tool in self.tools(who))
                return who in b.clients.items
            return await b.look(allowed)

    async def do_say(self, guest, given):
        await self.brain.utter(guest[1], words(given['text'], 300, 'text'))
        return tr('말했다')

    async def do_show_screen(self, guest, given):
        name, title = words(given['id'], 40, 'id'), words(given['title'], 40, 'title')
        seconds, layout = float(given.get('seconds') or 0), given.get('layout') or 'auto'
        if not name:
            raise ValueError(tr('id가 비어 있다'))
        if not 0 <= seconds <= 86400:
            raise ValueError(tr('seconds는 0에서 86400까지다'))
        if layout not in ('auto', 'portrait', 'landscape'):
            raise ValueError(tr('layout은 auto, portrait, landscape 가운데 하나다'))
        blocks, seen = await asyncio.to_thread(clean, given['blocks']), self.screen_ready()
        pressed = await self.brain.screens.put(*guest, name, title, blocks, stay(blocks, seconds, self.brain.settings.screen_seconds), layout)
        top = self.brain.screens.top
        note = tr('띄웠다') if seen else tr('폰이 끊겨 있다. 다시 붙으면 보인다')
        if seen and top['upright'] and self.brain.settings.screen == 'landscape':
            note += tr('. 화면이 가로로 고정돼 있어 세로로 돌지 않았다. 사람이 원하면 set_face의 screen을 auto나 portrait로 바꿔라')
        elif seen and self.brain.body.snapshot()['state'] != 'standing' and top['upright']:
            note += tr('. 팔이 누워 있어 세로로 돌지 않았다')
        if seen and (top['who'], top['name']) != (guest[0], name):
            note = tr('바꿨다. 지금은 나중에 뜬 "{0}" 화면이 위에 있다', top["title"])
        return note+(tr('. 사람이 누른 단추: {0}', ", ".join(pressed)) if pressed else '')

    async def do_close_screen(self, guest, given):
        return tr('닫았다') if await self.brain.screens.close(guest[0], given.get('id') or None) else tr('열려 있는 화면이 없다')

    async def do_ask_person(self, guest, given):
        options = given['options']
        if not isinstance(options, list) or not 2 <= len(options) <= 4:
            raise ValueError(tr('options는 2개에서 4개까지다'))
        question = words(given['question'], 120, 'question')
        blocks = [dict(type='text', text=given['detail'])] if given.get('detail') else []
        blocks = clean([*blocks, dict(type='buttons', items=options)])
        if not self.screen_ready():
            raise ValueError(tr('폰이 끊겨 있어 물어볼 수 없다'))
        name = f'ask-{next(self.asks)}'
        await self.brain.screens.put(*guest, name, question, blocks, 1800, 'auto')
        await self.brain.react('thinking', 'tilt')
        return await self.await_press(guest, name, given)

    async def do_wait_press(self, guest, given):
        return await self.await_press(guest, str(given['id']), given)

    async def await_press(self, guest, name, given):
        seconds = min(max(float(given.get('seconds') or 45), 0), 50)
        got = await self.brain.screens.wait(guest[0], name, seconds)
        if got is None:
            return tr('아직 안 눌렀다. 더 기다리려면 wait_press에 id "{0}"을 넣는다', name)
        if got is False:
            return tr('사람이 고르지 않고 화면을 닫았다. 허락으로 여기지 마라')
        if name.startswith('ask-'):
            await self.brain.screens.close(guest[0], name)
        return tr('사람이 누른 단추: {0}', got)


def sample():
    """콘솔에서 눌러 보는 시험 화면."""
    return [dict(type='progress', value=68, label=tr('배포')), dict(type='table', rows=[[tr('검사'), tr('결과')], [tr('테스트'), tr('128개 통과')], [tr('빌드'), tr('42초')]]),
            dict(type='chart', style='bar', values=[3, 5, 4, 7, 6, 9, 8], labels=tr('월 화 수 목 금 토 일').split(), label=tr('이번 주')),
            dict(type='text', text=tr('{0}에 띄운 시험 화면이에요.', time.strftime("%H:%M"))), dict(type='buttons', items=[tr('좋아요'), tr('닫기')])]
