"""폰, 웹 콘솔, 몸, 생각, 작업을 잇는다. 이 Mac에서만 접속된다.

uv run python -m maju.server          실제 팔
uv run python -m maju.server --fake   가짜 모터
uv run python -m maju.server --fake --no-phone   임시 데이터로 콘솔만 체험
"""
import argparse
import asyncio
import base64
from collections import deque
from contextlib import suppress
from datetime import datetime
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import signal
import sqlite3
import tempfile
import threading
import time
from urllib.parse import quote

from aiohttp import ClientError, WSMsgType, web

from . import faces, storage
from .agents import KINDS as AGENTS, STOP, STYLE, TITLES, Agents
from .air import Air
from .auth import CALLBACK, Auth
from .board import Board, follow_opencode, words as board_words
from .body import GESTURES, MOVING, Body
from .calibrate import Calibrator
from .clients import KINDS as CLIENT_KINDS, Clients
from .directions import EXPIRE
from .ears import RATE, Ears
from .i18n import LANGUAGES, NAMES, book, current, deep, source, tr, use
from .hooks import EVENTS as HOOKED, Hooks
from .llm import Links, local_proxy, models as llm_models, nearby
from .mcp import Gate, sample
from .memory import RULE, Memory, alike
from .mind import ALOUD, BEEPS, EYES, MOODS, NEED, Mind, Photo, known_weather, weather
from .models import ALL as MODELS, Shelf, ready
from .motors import CALIBRATION, FakeMotors, FakeRaw, MotorCheckFailed, Motors, NeedsCalibration, boards
from .mouth import Mouth
from . import quota
from .packs import Packs
from .plugins import Plugins, pack as pack_plugin
from .screen import Screens, picture
from .settings import CHOICES, DATA, RANGES, Settings, load, save
from .space import FrameClock, scene
from .tasks import Tasks, hide, opencode
from .usage import Usage
from .wake import called, find

PORT = int(os.environ.get('MAJU_PORT', 8420))
MCP = f'http://127.0.0.1:{PORT}/mcp'
COOKIE, ASKED = 'maju_session', 'maju_oidc'
APP = 'dev.yslee.dumdum'
HERE = Path(__file__).resolve().parent
APK = Path(os.environ.get('MAJU_APK') or HERE.parent.parent/'phone/app/build/outputs/apk/debug/app-debug.apk')
# 말을 끊고 이 말만 했으면 대답하지 않고 조용히 한다.
HUSH = re.compile(r'^\W*(?:그만(?:해|하자)?|잠깐(?:만)?|됐어|조용(?:히\s*해?)?|쉿|멈춰|알았어|stop|quiet|shh+|enough|やめて|静かに|ストップ|停|别说了|安静)\W*(?:줘|요)?\W*$', re.I)
SEARCH_FACE = dict(seek=('suspicious', 'look_around'), peek=(None, 'widen'), scan=(None, 'look_around'), puzzled=('thinking', 'double_blink'),
                   tired=('bored', 'squint'), found=('happy', 'widen'), cheer=('excited', 'sparkle'))
TO_PHONE = ('subtitles', 'subtitle_size', 'subtitle_background', 'subtitle_opacity',
            'beep', 'touch', 'proximity', 'light', 'dark_lux', 'motion', 'auto_listen', 'startle', 'follow', 'sharp', 'face',
            'voice', 'voice_volume', 'speech_speed', 'barge')


ORIGINS = f'http://127.0.0.1:{PORT}', f'http://localhost:{PORT}'


def private(name, make=lambda: ''):
    """본인만 읽는 파일에서 비밀 값을 읽는다."""
    path = DATA/name
    value = storage.read_private(path).strip() if path.exists() else ''
    if not value and (value := make()):
        write_private(name, value)
    return value


def write_private(name, value):
    storage.write_private(DATA/name, value)


class Brain:
    demo = False

    def __init__(self, motors, settings, token, store=save, auth=None, arm=FakeMotors, cal=None, links=None):
        self.settings, self.token, self.store = settings, token, store
        self.auth, self.arm = auth or Auth(None), arm
        self.cal = cal or Calibrator(FakeRaw, HERE/'none.json')
        self.busy, self.pairing, self.linked, self.boards = asyncio.Lock(), None, '', []
        self.differs, self.wireless = False, False
        self.motor_replies = None
        self.sleeping_phone = None
        self.body = Body(motors, settings)
        self.space_file = self.auth.folder/'space-map.json' if self.auth.folder else None
        self.body.space.saved = bool(self.space_file and self.space_file.is_file())
        self.ears = Ears(self.eleven_key)
        self.usage = Usage(self.auth.folder and self.auth.folder/'usage.db')
        self.mind = Mind(settings, self.use_tool, links, self.usage.add)
        self.shelf = Shelf(self.tell_models)
        self.clients, self.gate, self.screens = Clients(self.auth.folder), Gate(self), Screens(self.screen_changed, self.screen_loose)
        self.uttering, self.quiet_at = asyncio.Lock(), 0
        self.phone_version, self.screen_up = 0, False
        self.agents = Agents(settings, secrets.token_urlsafe(24), MCP, self.manner, self.ask_person, self.doing,
                             self.auth.folder or Path(tempfile.gettempdir())/'maju-test', self.usage.add)
        self.work, self.reply, self.queued = None, None, None
        self.trusted, self.asked = set(), ''
        self.memory, self.memo = Memory(self.auth.folder and self.auth.folder/'memory.db'), None
        self.body.directions = self.memory.load_directions(self.body.clock(), time.time())
        self.direction_lock = asyncio.Lock()
        self.mouth = Mouth(settings, self.ears.eleven_key, lambda: self.show(t='voice'), self.sound,
                           lambda text: self.note('오류', text), mlx_pool=self.ears.pool)
        self.tasks = Tasks(settings, self.task_changed, spent=self.usage.add)
        self.phone, self.consoles = None, set()
        self.observer = self.observer_ticket = None
        self.observer_deadline = 0.
        self.observer_serial = ''
        self.space_command = None
        self.main_clock, self.observer_clock = FrameClock(), FrameClock()
        self.space_lock = asyncio.Lock()
        self.review = self.review_key = self.review_task = None
        self.board = Board(self.tell_board, self.ring_board, self.own_session)
        self.hooks, self.shot = Hooks(PORT, self.clients.home), None
        self.air = Air(self.auth.folder or Path(tempfile.gettempdir())/'maju-test', PORT+1, self.phone_socket, self.app_file, self.leave_air, self.face_file)
        self.packs = Packs((self.auth.folder or Path(tempfile.mkdtemp(prefix='maju-')))/'faces')
        self.mind.packs = self.packs.public
        self.plugins = Plugins((self.auth.folder or Path(tempfile.mkdtemp(prefix='maju-')))/'plugins', self.plugin_does, lambda: self.spawn(self.tell_plugins()), self)
        self.mind.plugs, self.agents.hands = self.plugins.over, self.plugins.mark
        self.mouth.change = self.ears.change = self.plugins.change
        self.audio, self.senses, self.log = None, {}, deque(maxlen=40)
        self.recordings = set()
        self.talk, self.jobs = None, set()
        self.last_talk, self.face_since, self.away_since = time.monotonic(), None, None
        self.returned = 0
        self.bumps = deque(maxlen=4)
        self.open_until, self.voiced, self.present = 0, '', False
        self.quota, self.asking, self.locked, self.spent_kept = [], asyncio.Lock(), '', {}
        self.lids, self.drowsy, self.dozed_at, self.smiled_at = deque(maxlen=400), False, -1e9, -1e9
        self.called_as, self.warned = '', False
        self.checked = settings.signs_checked

    def eleven_key(self):
        return private('elevenlabs') or os.environ.get('ELEVENLABS_API_KEY', '')

    def spawn(self, job):
        task = asyncio.create_task(job)
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)
        return task

    async def show(self, **message):
        if message['t'] in ('mood', 'eyes', 'say'):
            await self.tell_consoles(t='mirror', say=message)
        if self.phone and not self.phone.closed:
            try:
                await self.phone.send_str(json.dumps(message, ensure_ascii=False))
            except (ConnectionError, RuntimeError, ClientError):
                pass

    async def sound(self, pcm):
        if self.phone and not self.phone.closed:
            try:
                await self.phone.send_bytes(pcm)
            except (ConnectionError, RuntimeError, ClientError):
                pass

    async def tell_consoles(self, **message):
        text = json.dumps(message, ensure_ascii=False)
        for ws in list(self.consoles):
            try:
                await asyncio.wait_for(ws.send_str(text), 1)
            except (ConnectionError, RuntimeError, asyncio.TimeoutError, ClientError):
                self.drop_console(ws)

    def drop_console(self, ws):
        self.consoles.discard(ws)
        if not self.consoles and self.body.space.scanning:
            self.body.space_action('cancel')

    async def note(self, who, text, **more):
        entry = dict(who=who, text=hide(text), at=time.strftime('%H:%M:%S'), **more)
        self.log.append(entry)
        if who in ('나', '로봇'):
            self.plugins.tell('heard' if who == '나' else 'said', text=text)
        await self.tell_consoles(t='log', entry=entry)

    async def react(self, mood=None, move=None):
        if mood:
            await self.show(t='mood', name=mood)
        if move in GESTURES:
            self.body.play(move)

    async def show_search(self):
        """얼굴을 찾는 몸짓에 눈과 표정을 맞춘다. 대화하는 동안의 표정은 건드리지 않는다."""
        busy = self.talk and not self.talk.done()
        while self.body.events:
            mood, eyes = SEARCH_FACE[self.body.events.popleft()]
            if busy:
                continue
            if mood:
                await self.show(t='mood', name=mood)
            await self.show(t='eyes', name=eyes)

    # 생각

    async def use_tool(self, name, given):
        if any(name in names and not getattr(self.settings, k) for k, names in NEED.items()):
            raise ValueError(tr('콘솔의 권한에서 꺼 둔 일이다'))
        if (changed := await self.plugins.tool(name, given)) is not None:
            return changed
        if name == 'act':
            if given['mood'] not in MOODS:
                raise ValueError(tr('없는 표정'))
            await self.react(given['mood'], given['move'])
            if given.get('eyes') in EYES:
                await self.show(t='eyes', name=given['eyes'])
            return tr('했다')
        if name == 'show_page':
            await self.page(str(given['title'])[:40], [str(x)[:200] for x in given['lines']][:14])
            return tr('보여줬다')
        if name == 'set_face':
            late = ''
            values = {k: given[k] for k in ('face', 'screen', 'voice', 'rise') if given.get(k) is not None}
            if values.get('voice') == 'on':
                values['voice'] = 'supertonic' if self.settings.voice == 'beep' else self.settings.voice
            if 'rise' in values:
                values['rise'] = float(values['rise'])
            if given.get('stay') is not None:
                values['screen_seconds'] = float(given['stay'])
            if given.get('talk') is not None:
                values['speech_speed'] = float(given['talk'])
            if isinstance(given.get('nudge'), bool):
                values['nudge'] = given['nudge']
            self.settings.update(values)
            self.store(self.settings)
            if 'screen' in values and self.body.snapshot()['state'] != 'standing':
                late = tr('. 팔이 누워 있어서 화면은 일어난 뒤에 돈다')
            self.mouth.warm()
            await self.show(**self.phone_config())
            await self.tell_consoles(t='settings', settings=self.settings.dump())
            return tr('바꿨다')+late
        if name == 'set_posture':
            if given['posture'] not in ('stand', 'lie'):
                raise ValueError(tr('없는 자세'))
            if given['posture'] == 'lie':
                self.body.lie()
                return tr('눕는 중이다. 다 누우면 힘이 꺼진다')
            self.body.stand()
            return tr('일어서는 중이다. 몇 초 걸린다')
        if name == 'set_speed':
            values = {k: float(given[n]) for n, k in dict(stand='stand_speed', lie='lie_speed', follow='speed').items() if given.get(n) is not None}
            if not values:
                raise ValueError(tr('바꿀 빠르기가 없다'))
            self.settings.update(values)
            self.store(self.settings)
            await self.tell_consoles(t='settings', settings=self.settings.dump())
            s = self.settings
            return tr('이제 일어나기 {0:.0f}, 눕기 {1:.0f}, 따라가기 {2:.0f}이다', s.stand_speed, s.lie_speed, s.speed)
        if name == 'set_names':
            self.settings.update(dict(names=given['names']))
            self.store(self.settings)
            await self.tell_consoles(t='settings', settings=self.settings.dump())
            return tr('이제 {0}(으)로 부르면 된다', ", ".join(self.settings.names))
        if name == 'move_head':
            moves = [(m['way'], min(max(float(m.get('degrees', 30)), 0), 140)) for m in given['moves']][:8]
            if any(way == 'follow' for way, _ in moves):
                self.body.release()
                return tr('다시 얼굴을 따라간다')
            cut = self.body.aim(moves, float('inf') if given.get('stay') else 15)
            return tr('돌리는 중이다')+(tr('. 끝까지 돌려서 더는 못 간다') if cut else '')
        if name == 'show_card':
            await self.show(t='card', title=str(given['title'])[:30], value=str(given['value'])[:12],
                            lines=[str(x)[:40] for x in given.get('lines', [])][:4], seconds=8)
            return tr('보여줬다')
        if name == 'look':
            return await self.look()
        if name == 'get_weather':
            return await weather(given.get('city') or self.settings.city)
        if name == 'search_web':
            await self.show(t='mood', name='thinking')
            await self.show(t='eyes', name='look_around')
            return await self.mind.search(str(given['query'])[:300])
        if name == 'remember':
            note, new = self.memory.put(given['text'], given.get('due'), given.get('replaces'))
            like = [n for n in self.memory.find(note['text'], 4) if n['id'] != note['id'] and alike(n['text'], note['text']) > .5]
            await self.show_memo(note)
            return tr('적었다: {0}', self.memory.line(note))+(tr('. 비슷한 기억이 있다. 같은 이야기면 하나를 지워라: {0}', ' / '.join(map(self.memory.line, like))) if like else '')
        if name == 'recall':
            found = self.memory.find(str(given['query'])[:300])
            return '\n'.join(map(self.memory.line, found)) or tr('기억에 없다')
        if name == 'forget_memory':
            gone = self.memory.drop(given['id'])
            await self.tell_memory()
            return tr('지웠다: {0}', gone['text'])
        if name == 'set_timer':
            seconds = int(given['seconds'])
            if not 1 <= seconds <= 86400:
                raise ValueError(tr('1초에서 24시간 사이만 돼요'))
            self.spawn(self.timer(seconds, str(given['label'])[:30]))
            return tr('맞췄다')
        if name == 'start_task':
            t = self.tasks.propose(given.get('project'), given['instruction'])
            await self.task_changed(t)
            return tr('폰에 확인 단추를 띄웠다. 작업 번호 {0}. 아직 시작 안 함', t["id"])
        if name == 'task_status':
            return [dict(id=t['id'], project=t['project'], instruction=t['instruction'][:80], state=t['state'],
                         now=t['now'], result=t['result'][:600]) for t in self.tasks.public()]
        if name == 'message_task':
            await self.tasks.tell(int(given['id']), given['text'])
            return tr('전했다')
        if name == 'stop_task':
            await self.tasks.stop(int(given['id']))
            return tr('멈췄다')
        raise ValueError(tr('없는 도구: {0}', name))

    async def plugin_does(self, face, what, given):
        """플러그인이 로봇에게 시킨 일. 밖에서 붙은 에이전트와 같은 문을 지나고, 허락한 것만 된다."""
        for b in given.get('blocks') or () if isinstance(given.get('blocks'), list) else ():
            if isinstance(b, dict) and b.get('type') == 'image' and not str(b.get('source')).startswith('data:image/'):
                return dict(error=tr('플러그인은 이 Mac의 파일을 띄울 수 없다. 그림은 data:image 주소로 보내라'))
        out = await self.gate.call((f'plugin:{face["id"]}', face['name']), what, given)
        text = '\n'.join(c['text'] for c in out['content'] if c['type'] == 'text')
        if out['isError']:
            return dict(error=text)
        return dict(text=text, **{'image': c['data'] for c in out['content'] if c['type'] == 'image'})

    async def plugin_file(self, request):
        path = self.plugins.file(request.match_info['id'], request.match_info['file'])
        if not path:
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': "default-src 'none'; frame-ancestors 'none'"})

    async def tell_plugins(self):
        await self.tell_consoles(t='plugins', items=self.plugins.public(), pages=self.plugins.pages())

    async def page(self, title, lines):
        """세로로 보여준다. 다 읽을 때를 아는 폰이 closed를 보내면 돌아온다. 5분 반은 그 소식을 놓쳤을 때를 위한 한도다."""
        seconds = round(min(max(8+sum(len(x) for x in lines)*.12+len(lines), 12), 60))
        self.body.upright(330)
        await self.show(t='page', title=title, lines=lines, seconds=seconds)

    async def timer(self, seconds, label):
        await asyncio.sleep(seconds)
        await self.react('surprised', 'nod')
        await self.show(t='card', title=tr('타이머'), value=tr('끝!'), lines=[label], seconds=15)
        await self.note('로봇', tr('타이머 끝: {0}', label))

    async def leave_air(self):
        if self.wireless and self.phone and not self.phone.closed:
            await self.phone.close()

    async def health(self, request):
        """Mac 앱이 서버가 살아 있는지 본다."""
        return web.json_response(dict(app='maju', phone=bool(self.phone and not self.phone.closed), arm=self.body.snapshot()['state']))

    def need_app(self, version):
        if self.phone_version < version:
            raise ValueError(tr('폰 앱이 옛 버전이라 화면을 못 띄운다. 폰에서 "새 버전 설치"를 눌러 달라고 해라'))

    async def look(self, allowed=lambda: True):
        """폰 카메라로 한 장 찍는다. 찍기 전에 폰이 잠깐 알리고, 찍은 것을 잠깐 보여준다."""
        phone = self.phone
        if not phone or phone.closed:
            raise ValueError(tr('폰이 끊겨 있어 볼 수 없다'))

        def check():
            if phone is not self.phone or phone.closed or not self.settings.allow_look or not allowed():
                raise ValueError(tr('사람이 사진 찍기를 취소했다'))

        check()
        self.need_app(12)
        if self.body.space.held or self.body.space.scanning:
            raise ValueError(tr('공간과 안전에서 감지 상태를 확인하세요.'))
        if self.shot:
            raise ValueError(tr('이미 사진을 찍는 중이다'))
        self.shot = asyncio.get_running_loop().create_future()
        try:
            if self.body.snapshot()['state'] == 'standing':
                # 고개가 돌면 사진이 흔들린다.
                self.body.aim([('right', 0)], 6)
                until = time.monotonic()+6
                while not self.body.settled() and time.monotonic() < until:
                    await asyncio.sleep(.05)
            check()
            await self.show(t='photo')
            data = await asyncio.wait_for(self.shot, 12)
        except asyncio.TimeoutError:
            raise ValueError(tr('사진을 찍지 못했다')) from None
        finally:
            self.shot = None
        if not data:
            raise ValueError(tr('사람이 사진 찍기를 취소했다'))
        made = await asyncio.to_thread(picture, 'data:image/jpeg;base64,'+data)
        check()
        await self.screens.put('look', tr('카메라'), 'seen', tr('이걸 봤어요'), [dict(type='image', **made)], 6, 'landscape')
        check()
        return Photo(made['data'])

    # 작업 알림판

    def own_session(self, session):
        """로봇이 스스로 맡긴 일은 작업 카드가 이미 보여준다."""
        return session == getattr(self.agents.now, 'id', None) or any(t.get('session') == session for t in self.tasks.items.values())

    def board_shown(self):
        now = time.time()
        w = self.work
        mine = [dict(key='voice', agent=self.settings.brain, project=self.settings.names[0], what=w['instruction'][:80], state='work', since=w['began'])] if w and w.get('told') else []
        return [i | dict(ago=round(now-i['since'])) for i in mine+self.board.public()]

    async def show_memo(self, note):
        """무엇을 적었는지 폰 위쪽에 잠깐 보여준다. 누르면 그 기억을 지운다."""
        await self.tell_memory()
        if self.phone_version < 16:
            return
        self.memo = memo = dict(key=f'memo-{note["id"]}', project=note['text'], state='memo', ago=0, id=note['id'])
        await self.tell_board()

        async def hide():
            await asyncio.sleep(9)
            if self.memo is memo:
                self.memo = None
                await self.tell_board()
        self.spawn(hide())

    async def tell_memory(self):
        await self.tell_consoles(t='memory', items=self.memory.all())

    async def save_directions(self):
        async with self.direction_lock:
            with self.body.lock:
                profile = self.body.directions
                if not profile.dirty:
                    return
                snapshot = profile.snapshot(self.body.clock(), time.time())
                revision = profile.revision
            try:
                await asyncio.to_thread(self.memory.save_directions, snapshot)
            except sqlite3.Error:
                return
            with self.body.lock:
                profile.saved_revision = revision

    async def tell_board(self):
        await self.show(t='board', items=([self.memo] if self.memo else [])+(self.board_shown() if self.settings.board else []))
        await self.tell_consoles(t='board', items=self.board_shown())

    async def ring_board(self, i):
        if not self.settings.board:
            return
        quiet = self.settings.is_quiet()
        if not quiet:
            await self.react(*dict(wait=('surprised', 'tilt'), done=('happy', 'nod'), failed=('sad', 'droop'))[i['state']])
        value = dict(wait=tr('허락?'), done=tr('끝!'), failed=tr('실패'))[i['state']]
        await self.show(t='card', title=i['project'][:30], value=value, lines=[x for x in (i['what'][:40], TITLES[i['agent']]) if x], seconds=6)
        if self.settings.board_say and not quiet:
            with suppress(ValueError):
                await self.utter(TITLES[i['agent']], board_words(i), automatic=True)

    async def hook(self, request):
        """에이전트의 훅이 보내는 소식. 훅을 깔 때 만든 토큰이 있어야 한다."""
        token, agent = self.hooks.token(), request.match_info['agent']
        if not token or not secrets.compare_digest(request.headers.get('X-Maju-Hook', '').encode(), token.encode()) or agent not in HOOKED:
            raise web.HTTPUnauthorized()
        try:
            data = await request.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            await self.board.hear(agent, data)
        return web.Response(status=204)

    async def watch_board(self):
        while True:
            await asyncio.sleep(30)
            await self.board.tidy()

    # 에이전트

    def manner(self):
        s = self.settings
        style = tr(STYLE)+'\n- '+tr('프로젝트 선택이나 폴더 등록을 요구하지 않는다. 현재 세션에서 도구와 MCP를 바로 사용하고, 작업 대상이 모호할 때만 확인한다.')
        return tr('{0}\n네 이름은 "{1}"다.\n{2}\n- {3}', tr(s.persona), s.names[0], style, tr(BEEPS if s.voice == "beep" else ALOUD)+('\n- '+tr(RULE) if s.memory else ''))

    def jobs_shown(self):
        stay, now = self.settings.screen_seconds, time.time()
        return [t for t in self.tasks.public() if not (stay and t['ended'] and now-t['ended'] > stay)]+([self.work] if self.work and self.work['state'] != 'hidden' else [])

    async def tell_work(self):
        await self.show(t='tasks', items=self.jobs_shown())
        await self.tell_consoles(t='tasks', items=self.jobs_shown())

    async def doing(self, text):
        if self.work and self.work['state'] in ('hidden', 'running'):
            self.work['now'] = hide(text)[:120]
            # 얼굴을 가리지 않게 위쪽에 작게만 알린다. 큰 카드는 사람이 골라야 할 때만 띄운다.
            if not self.work.get('told') and time.time()-self.work['began'] > 6:
                self.work['told'] = True
                await self.tell_board()
        await self.show(t='mood', name='thinking')

    async def ask_person(self, title, text, options=None, kind=''):
        """폰에서 누른 답을 기다린다. 5분 동안 답이 없으면 거절로 본다."""
        work, phone = self.work, self.phone
        while self.reply:
            await asyncio.sleep(.1)
        if not work or work is not self.work or phone is not self.phone:
            return None
        if kind and kind in self.trusted:
            return True
        self.reply = asyncio.get_running_loop().create_future()
        self.work.update(state='question' if options else 'permission', ask=dict(
            title=hide(title)[:60], text=hide(text)[:800], options=[dict(value=o, label=o) for o in (options or [])][:4], always=bool(kind)))
        self.asked = kind
        try:
            await self.tell_work()
            await self.react('thinking', 'tilt')
            await self.tell_consoles(t='status_note', text=tr('폰에서 허락을 기다리고 있어요'))
            return await asyncio.wait_for(self.reply, 300)
        except asyncio.TimeoutError:
            return None
        finally:
            self.reply, self.asked = None, ''
            if self.work is work:
                self.work.update(state='hidden', ask=None)
                await self.tell_work()

    async def press_agent(self, button, choice):
        if button == 'stop':
            await self.agents.stop()
        elif self.work and self.reply and not self.reply.done():
            if self.work['state'] == 'question':
                options = [o['value'] for o in self.work['ask']['options']]
                self.reply.set_result(choice if button == 'answer' and choice in options else None)
            elif self.work['state'] == 'permission':
                if button == 'always' and self.asked:
                    self.trusted.add(self.asked)
                    self.reply.set_result(True)
                else:
                    self.reply.set_result(True if button == 'once' else None)

    async def agent_answer(self, text, context, say):
        self.work = dict(id=0, project=tr(TITLES[self.settings.brain]), instruction=hide(text)[:300], state='hidden', now='', result='', files=[],
                         ask=None, began=time.time(), ended=None)
        try:
            await self.agents.answer(text, context, say)
        except BaseException:
            with suppress(Exception):
                await self.agents.stop()
            raise
        finally:
            if self.reply and not self.reply.done():
                self.reply.set_result(None)
            told, self.work = self.work.get('told'), None
            await self.tell_work()
            if told:
                await self.tell_board()

    async def halt(self):
        talk = self.talk
        await self.agents.stop()
        # 아직 켜지는 중이면 멈추라는 말을 들을 상대가 없다. 기다리는 일을 접는다.
        if talk and not talk.done():
            await asyncio.wait({talk}, timeout=1)
            talk.cancel()
        await self.show(t='heard', text=tr('멈췄어요'))
        await self.note('로봇', tr('하던 일을 멈췄어'))

    async def keep_agent(self):
        """고른 에이전트를 늘 켜 둔다. 꺼지면 다시 켜고, 자꾸 안 되면 점점 뜸하게 해 본다."""
        wait = 5
        while True:
            await asyncio.sleep(wait)
            if not self.agents.on or self.agents.lock.locked() or self.agents.now and self.agents.now.pipe.alive:
                wait = 5
                continue
            try:
                await self.agents.ready()
                wait = 5
            except (RuntimeError, OSError, asyncio.TimeoutError, KeyError):
                wait = min(wait*3, 600)

    async def warm_agent(self):
        try:
            await self.agents.ready()
        except (RuntimeError, OSError, asyncio.TimeoutError, KeyError) as e:
            await self.note('오류', tr('{0}를 켜지 못했어요: {1}', tr(TITLES[self.settings.brain]), e)[:240])

    @property
    def voice_token(self):
        return self.agents.token

    def guest(self, token):
        """MCP로 들어온 에이전트의 (열쇠, 이름). 콘솔을 여는 토큰으로는 들어올 수 없다."""
        if secrets.compare_digest(token.encode(), self.voice_token.encode()):
            return 'voice', tr(TITLES.get(self.settings.brain, '에이전트'))
        return self.clients.who(token)

    def reading(self, text):
        """다 읽는 데 걸릴 시간(초)."""
        return len(text)/(17 if self.settings.voice == 'beep' else 6*self.settings.speech_speed/100)

    async def utter(self, who, text, *, automatic=False):
        """에이전트가 시킨 말. 사람과 나누던 말이나 앞의 말이 끝난 뒤에 한다."""
        async with self.uttering:
            until = time.monotonic()+30
            while (self.talk and not self.talk.done()) or time.monotonic() < self.quiet_at:
                if time.monotonic() > until:
                    raise ValueError(tr('지금 다른 말을 하는 중이다. 조금 뒤에 다시 해라'))
                await asyncio.sleep(.1)
            if automatic and (self.settings.is_quiet() or not self.settings.board_say or not self.settings.board):
                return
            self.quiet_at = time.monotonic()+min(self.reading(text), 25)
            self.voiced = (self.voiced+text)[-1500:]
            await self.show(t='say', start=True, text='')
            self.mouth.start(automatic=automatic)
            self.mouth.feed(text)
            await self.show(t='say', text=text)
            await self.show(t='say', end=True, text='')
            self.mouth.end()
            await self.note('로봇', text, by=who)

    async def screen_changed(self):
        top = self.screens.top
        item = top and {k: top[k] for k in ('key', 'by', 'title', 'blocks')}
        await self.show(t='screen', item=item)
        await self.tell_consoles(t='screen', item=item)
        up = bool(top and top['upright'])
        if up != self.screen_up:
            self.screen_up = up
            self.body.upright(86400 if up else 0)

    async def screen_loose(self, s, label):
        """기다리는 도구가 없을 때 눌린 단추. 말로 시킨 에이전트에게는 말처럼 전한다."""
        if s['who'] == 'console':
            await self.screens.close('console')
        elif s['who'] == 'voice' and self.agents.on:
            said = tr('"{0}" 화면에서 "{1}" 단추를 눌렀어', s["title"], label)
            await self.note('나', said)
            self.start_talk(said)
        else:
            return False
        return True

    async def tell_nearby(self):
        await self.tell_consoles(t='nearby', items=await nearby())

    async def tell_agents(self):
        await self.tell_consoles(t='agents', hooks={a: self.hooks.on(a) for a in HOOKED}, clients=self.clients.public(), skills=self.clients.skills(), kinds=deep(CLIENT_KINDS),
                                 here={k: bool(shutil.which(k)) for k in ('claude', 'codex', 'opencode')})

    def remembered(self, text):
        """이번 말과 함께 보낼 기억."""
        notes = self.memory.near(text) if self.settings.memory else []
        return tr('\n[기억] 오늘은 {0:%Y-%m-%d}\n{1}', datetime.now(), '\n'.join(map(self.memory.line, notes))) if notes else ''

    def situation(self):
        s, own = self.body.snapshot(), self.agents.on
        projects = ', '.join(self.tasks.names()) or tr('기본 폴더')
        busy = '; '.join(tr('{0}번 {1} {2}', t["id"], t["project"], t["state"]) for t in self.tasks.public()[-4:]) or tr('없음')
        sky = self.settings.city and known_weather(self.settings.city)
        heat = tr(', 모터 최고 {0}도', max(s["health"]["temperature"].values())) if s['health'] else ''
        return ((tr('방금 "{0}"(으)로 불렸다. ', self.called_as) if self.called_as in self.settings.names[1:] else '')+tr('네 몸: {0}{1}, 고개 왼쪽으로 {2:.0f}도 위로 {3:.0f}도{4}, 팔 높이 한도 {5:.0f}%. 말하는 방식: {6}. 앞에 사람 얼굴: {7}', tr("서 있음") if s["state"] == "standing" else tr("누워 있음"), heat, s["yaw"], s["pitch"], tr("(시킨 방향에 멈춤)") if s["aimed"] else "", self.settings.rise, tr("삐쀼 소리") if self.settings.voice == "beep" else tr("사람 목소리"), tr("보임") if s["face"] else tr("안 보임"))
                + self.settings.location()
                + ('' if own else tr('. 작업 폴더: {0}. 폴더를 따로 묻지 말고 기본값을 쓴다. 맡긴 일: {1}', projects, busy))
                + self.feeling()
                + (tr('. 남은 사용량: {0}', left) if (left := ', '.join(f'{q["title"]} {q["left_percent"]}%' for q in self.quota if q.get('left_percent') is not None)) else '')
                + (tr('. 지금 날씨: {0}', json.dumps(sky, ensure_ascii=False)) if sky else ''))

    def feeling(self):
        """폰 센서가 느낀 것 가운데 대화에 쓸모 있는 것."""
        s, felt = self.senses, []
        if s.get('face') and 'dist' in s['face']:
            felt.append(tr('사람까지 약 {0:.1f} m', s['face']['dist']))
        f = s.get('face') or {}
        if f.get('count', 1) > 1:
            felt.append(tr('사람이 {0}명 보임', f['count']))
        if f.get('facing'):
            felt.append(tr('사람이 너를 보고 있음'))
        if self.drowsy:
            felt.append(tr('사람이 눈을 감고 졸고 있음'))
        elif f.get('smile', 0) > .8:
            felt.append(tr('사람이 웃고 있음'))
        if s.get('near'):
            felt.append(tr('화면 바로 앞에 무언가 있음'))
        if self.body.snapshot()['asleep']:
            felt.append(tr('방이 어두움'))
        if s.get('battery') is not None:
            felt.append(tr('폰 배터리 {0}%', s['battery']))
        if (s.get('phone_temp') or 0) >= 42:
            felt.append(tr('폰이 뜨거움({0:.0f}도)', s['phone_temp']))
        if self.bumps and time.monotonic()-self.bumps[-1] < 60:
            felt.append(tr('조금 전에 누가 건드림'))
        return tr('. 폰이 느낀 것: {0}', ', '.join(felt)) if felt else ''

    def watch_eyes(self, face):
        """15초 동안 거의 계속 눈을 감고 있으면 조는 것으로 본다. 고개를 숙이면 눈이 감겨 보여서 앞을 볼 때만 센다."""
        now = time.monotonic()
        if face and face.get('facing') and 'eyes' in face:
            self.lids.append((now, face['eyes'] < .3))
        while self.lids and now-self.lids[0][0] > 15:
            self.lids.popleft()
        shut = sum(x for _, x in self.lids)
        was, self.drowsy = self.drowsy, len(self.lids) >= 20 and self.lids[-1][0]-self.lids[0][0] > 13 and shut > len(self.lids)*(.6 if self.drowsy else .9)
        if self.drowsy and not was and now-self.dozed_at > 600 and not (self.talk and not self.talk.done()) and not self.settings.is_quiet():
            self.dozed_at = now
            if self.settings.nudge:
                self.start_talk(tr('[상황] 앞에 있는 사람이 눈을 감고 졸고 있다. 졸면 깨워 달라고 했으니 짧게 깨워라.'), automatic=True)
            else:
                self.spawn(self.react('sleepy', 'droop'))

    async def speak(self, text, began=None, *, automatic=False):
        """글을 LLM에 보내고 대답을 자막으로 흘린다."""
        began = began or time.monotonic()
        self.last_talk = time.monotonic()
        said, first, last = [], None, 0
        phone = self.phone

        def suppressed():
            return phone is not self.phone or automatic and self.settings.is_quiet()

        async def say(piece):
            nonlocal first, last
            if suppressed():
                return
            now = time.monotonic()
            fresh, last = first is not None and now-last > 7 and piece.strip(), now
            if fresh:
                await self.show(t='say', start=True, text='')
            if first is None:
                first = time.monotonic()-began
                await self.show(t='say', start=True, text='')
                self.mouth.start(automatic=automatic)
            said.append(piece)
            self.voiced = (self.voiced+piece)[-1500:]
            self.mouth.feed(piece)
            await self.show(t='say', text=piece)

        text = await self.plugins.change('heard', text)
        if not text:
            return
        await self.show(t='mood', name='thinking')
        try:
            context = await self.plugins.change('context', self.situation()+self.remembered(text), text=text)
            if own := await self.plugins.change('answer', None, text=text, context=context):
                await say(str(own))
            elif self.agents.on:
                await self.agent_answer(text, context, say)
            elif not self.mind.links.data['active'] or not self.settings.model:
                await say(tr('아직 AI를 고르지 않았어. 콘솔에서 골라 줘'))
            else:
                await self.mind.answer(text, context, say)
            if not said:
                await self.show(t='mood', name='neutral')
        except (RuntimeError, ClientError, asyncio.TimeoutError, OSError) as e:
            if not suppressed():
                await self.show(t='mood', name='sad')
                await self.show(t='say', start=True, text=tr('지금은 생각이 잘 안 돼'))
                self.mouth.start(automatic=automatic)
                self.mouth.feed(tr('지금은 생각이 잘 안 돼'))
            await self.note('오류', str(e)[:200] or type(e).__name__)
        finally:
            await self.show(t='say', end=True, text='')
        self.mouth.end()
        if said:
            await self.note('로봇', ''.join(said).strip(), first=round(first, 2))
            if not suppressed():
                self.open_until = time.monotonic()+10+self.reading(''.join(said))
        self.last_talk = time.monotonic()
        if self.queued:
            text, self.queued = self.queued, None
            asyncio.get_running_loop().call_soon(self.start_talk, text)

    def start_talk(self, text, began=None, *, automatic=False):
        if automatic and (self.settings.is_quiet() or self.talk and not self.talk.done()):
            return
        # 에이전트가 일하는 중에 말하면 끊지 않고 이어서 전한다. 그만하라는 말만 바로 듣는다.
        if self.agents.on and self.talk and not self.talk.done():
            if STOP.match(text):
                self.queued = None
                self.spawn(self.halt())
            else:
                self.queued = f'{self.queued}\n{text}' if self.queued else text
                self.spawn(self.show(t='heard', text=tr('{0} (하던 일 끝나면 할게)', text)))
            return
        if self.talk and not self.talk.done():
            self.talk.cancel()
        self.mouth.stop()
        self.talk = self.spawn(self.speak(text, began, automatic=automatic))

    async def heard(self, pcm):
        began = time.monotonic()
        try:
            text, engine = await self.ears.hear(self.settings.stt, pcm)
        except Exception as e:
            await self.note('오류', tr('음성인식 실패: {0}', e)[:200])
            text = engine = ''
        await self.show(t='heard', text=text)
        if text:
            await self.note('나', text, stt=round(time.monotonic()-began, 2), engine=engine)
            self.start_talk(text, began)

    async def overheard(self, pcm, gaze=False):
        """이름을 불렀거나, 로봇을 보고 말했거나, 방금 나눈 대화에 이어진 말만 받는다. 나머지는 적지도 보내지도 않고 버린다."""
        if not ready('asr-1.7b'):
            if not self.warned:
                self.warned = True
                await self.note('오류', tr('이름을 알아듣는 모델이 없어요. 콘솔의 AI 모델에서 내려받아 주세요'))
            return
        began = time.monotonic()
        following = began < self.open_until
        engine = 'local'
        try:
            rest, text = await self.ears.wake(pcm, self.settings.names)
            gaze = gaze and self.settings.gaze and not self.body.snapshot()['asleep']
            if rest is None and (following or gaze):
                text, engine = await self.ears.hear(self.settings.stt, pcm)
        except Exception as e:
            await self.note('오류', tr('음성인식 실패: {0}', e)[:200])
            return
        if rest is None and not (following and len(text) > 1 or gaze and len(re.sub(r'\W', '', text)) > 3):
            return
        if rest is not None:
            self.called_as = (find(text, self.settings.names) or [''])[0]
        self.body.sleep(False)
        self.body.seek()
        await self.show(t='heard', text=text)
        await self.note('나', text, stt=round(time.monotonic()-began, 2), engine=engine)
        if rest == '':
            self.open_until = time.monotonic()+12
            await self.react('happy', 'nod')
            await self.show(t='wake')
        else:
            self.start_talk(text if rest is None else rest, began)

    async def butted(self, pcm):
        """로봇이 말하는 중에 들린 소리. 사람 말이면 하던 말을 멈추고 듣고, 자기 말이 되돌아온 것이면 이어서 말한다."""
        began, text, engine = time.monotonic(), '', 'local'
        try:
            text, engine = await self.ears.hear(self.settings.stt, pcm)
        except Exception as e:
            await self.note('오류', tr('음성인식 실패: {0}', e)[:200])
        if len(re.sub(r'\W', '', text)) < 2 or echoed(text, self.voiced):
            await self.show(t='go_on')
            return
        self.mouth.stop()
        self.quiet_at = 0
        await self.show(t='hush')
        self.body.sleep(False)
        self.body.seek()
        await self.show(t='heard', text=text)
        await self.note('나', text, stt=round(time.monotonic()-began, 2), engine=engine)
        rest = called(text, self.settings.names)
        self.open_until = time.monotonic()+12
        if rest == '':
            await self.show(t='wake')
        elif HUSH.match(rest or text) and not (self.agents.on and self.talk and not self.talk.done()):
            if self.talk and not self.talk.done():
                self.talk.cancel()
        else:
            self.start_talk(rest or text, began)

    async def task_changed(self, t):
        await self.tell_work()
        if t['ended'] and self.settings.screen_seconds:
            asyncio.get_running_loop().call_later(self.settings.screen_seconds+.5, lambda: self.spawn(self.tell_work()))
        if t.get('shown') != t['state']:
            t['shown'] = t['state']
            await self.react(*dict(permission=('thinking', 'tilt'), question=('thinking', 'tilt'), done=('happy', 'nod'),
                                   failed=('sad', 'droop')).get(t['state'], (None, None)))
            if t['state'] == 'done' and len(t['result']) > 120:
                await self.page(tr('{0} 작업 끝', t["project"]), [x for x in t['result'].splitlines() if x.strip()][:14])

    # 폰

    async def from_phone(self, m):
        kind = m['t']
        if kind in ('space', 'scan'):
            with self.body.lock:
                if self.phone_version >= 19 and self.space_command and self.space_command[0]:
                    now = self.body.clock()
                    delay = self.main_clock.delay(m, now)
                    if kind == 'scan':
                        self.body.space.scan_report(m, now, delay)
                    else:
                        self.body.space.report(m, now, delay)
        elif kind in ('face', 'imu'):
            if not self.body.phone(m):
                return
            if kind == 'face':
                self.senses['face'] = {k: m[k] for k in ('yaw', 'pitch', 'dist', 'facing', 'eyes', 'smile', 'count') if k in m} if m['seen'] else None
                self.watch_eyes(self.senses['face'])
        elif kind == 'senses':
            self.senses.update({k: m[k] for k in ('phone_temp', 'lux', 'near', 'loud', 'battery', 'fps', 'ms') if k in m})
        elif kind == 'listen':
            self.audio = bytearray()
        elif kind == 'audio_end':
            pcm, self.audio = self.audio, None
            if pcm and not m.get('cancel'):
                pcm = bytes(pcm)
                job = self.spawn(self.butted(pcm) if m.get('barge') else self.overheard(pcm, bool(m.get('gaze'))) if m.get('auto') else self.heard(pcm))
                self.recordings.add(job)
                job.add_done_callback(self.recordings.discard)
            if m.get('barge'):
                self.senses['echo'] = dict(gain=m.get('gain'), aec=m.get('aec'), sent=not m.get('cancel'))
        elif kind == 'hello':
            if type(m['version']) is not int:
                return
            self.phone_version = self.body.space.version = m['version']
            if self.body.space.enabled:
                await self.send_space()
            if newest_app() > m['version']:
                await self.show(t='update')
        elif kind == 'hush':
            self.mouth.stop()
        elif kind == 'closed':
            self.body.upright(86400 if self.screen_up else 0)
        elif kind == 'photo':
            if self.shot and not self.shot.done():
                self.shot.set_result(str(m.get('data') or ''))
        elif kind == 'memo_drop':
            with suppress(ValueError):
                self.memory.drop(m['id'])
            self.memo = None
            await self.tell_board()
            await self.tell_memory()
        elif kind == 'board_clear':
            await self.board.clear()
        elif kind == 'screen_press':
            await self.screens.press(str(m['key']), str(m['label']))
        elif kind == 'screen_close':
            await self.screens.shut(str(m['key']))
        elif kind == 'stand':
            self.command('stand')
        elif kind == 'lie':
            self.command('lie')
        elif kind == 'press':
            try:
                if m['id'] == 0:
                    await self.press_agent(m['button'], m.get('choice'))
                else:
                    await self.tasks.press(m['id'], m['button'], m.get('choice'))
            except RuntimeError as e:
                await self.note('오류', str(e))
        elif kind == 'feel':
            await self.feel(m['what'])

    async def feel(self, what):
        self.plugins.tell(what)
        if what == 'dark':
            self.body.sleep(True)
        elif what == 'bright':
            self.body.sleep(False)
        elif what == 'loud':
            self.body.play('startle')
        elif what == 'pet':
            self.body.play('tilt')
        elif what == 'smile':
            if time.monotonic()-self.smiled_at > 45 and not (self.talk and not self.talk.done()):
                self.smiled_at = time.monotonic()
                await self.react('happy', 'sway')
        elif what == 'bump':
            now = time.monotonic()
            self.bumps.append(now)
            if len(self.bumps) == 4 and now-self.bumps[0] < 2:
                self.bumps.clear()
                self.body.lie(tr('계속 흔들려서 누웠어요'))
            else:
                self.body.play('startle')

    def command(self, name):
        try:
            self.body.stand() if name == 'stand' else self.body.lie()
        except (ValueError, RuntimeError, ConnectionError) as e:
            self.body.note = str(e)

    def phone_config(self):
        s = self.settings
        mine = next((f for f in s.faces if f['id'] == s.face), None)
        return dict(t='config', **{k: getattr(s, k) for k in TO_PHONE}) | (dict(face='custom', mine=mine) if mine else {})

    def require_phone(self, request):
        token = request.headers.get('X-Maju', request.headers.get('X-DumDum', ''))
        if not token or not secrets.compare_digest(token.encode(), self.token.encode()):
            raise web.HTTPForbidden()

    async def face_file(self, request):
        self.require_phone(request)
        path = self.packs.path(request.match_info['id'])
        if not path:
            raise web.HTTPNotFound()
        return web.FileResponse(path)

    async def wear(self, key):
        self.settings.update(dict(face=key))
        self.store(self.settings)
        await self.show(**self.phone_config())
        await self.tell_consoles(t='settings', settings=self.settings.dump())

    async def app_file(self, request):
        self.require_phone(request)
        return web.FileResponse(APK)

    def reset_phone_observations(self):
        if self.shot and not self.shot.done():
            self.shot.set_result('')
        if self.reply and not self.reply.done():
            self.reply.set_result(None)
        self.trusted.clear()
        for job in self.recordings:
            job.cancel()
        self.audio, self.open_until, self.called_as = None, 0, ''
        self.mouth.stop()
        self.senses.clear()
        self.lids.clear()
        self.drowsy = False
        self.returned = 0
        self.face_since = self.away_since = None
        self.body.phone_lost()

    async def phone_socket(self, request):
        self.require_phone(request)
        ws = web.WebSocketResponse(heartbeat=5, max_msg_size=6*2**20)
        await ws.prepare(request)
        old, self.phone, self.phone_version, self.screen_up = self.phone, ws, 0, False
        self.sleeping_phone = None
        self.space_command = None
        self.reset_phone_observations()
        self.wireless = request.secure
        await self.screens.close('look')
        if old and not old.closed:
            await old.close()
        await self.show(**self.phone_config())
        await self.show(t='tasks', items=self.jobs_shown())
        await self.screen_changed()
        await self.tell_board()
        await self.show(t='air', **self.air.card())
        if self.pairing:
            await self.show_code()
        await self.tell_setup()
        try:
            async for msg in ws:
                if self.phone is not ws:
                    break
                if msg.type == WSMsgType.BINARY:
                    if self.audio is not None and len(self.audio) < RATE*2*30:
                        self.audio += msg.data
                elif msg.type == WSMsgType.TEXT:
                    try:
                        await self.from_phone(json.loads(msg.data))
                    except (KeyError, TypeError, ValueError) as e:
                        await self.note('오류', tr('폰 메시지: {0!r}', e)[:200])
        finally:
            if self.phone is ws:
                self.phone, self.audio = None, None
                self.phone_version = 0
                self.reset_phone_observations()
                await self.screens.close('look')
                self.body.upright(0)
                await self.tell_setup()
        return ws

    async def send_space(self):
        s = self.body.space
        command = (s.enabled and self.pairing is None, s.scan_id if s.scanning else 0)
        if self.phone_version >= 19 and command != self.space_command:
            if not self.space_command or self.space_command[0] != command[0]:
                self.main_clock = FrameClock()
            self.space_command = command
            await self.show(t='space', on=command[0], scan=command[1], manual=s.phase == 'manual',
                            split=self.phone_version >= 21 and s.scanning and not s.manual)

    async def space_clocks(self):
        observer_due = 0.
        while True:
            now = self.body.clock()
            if self.phone and self.space_command and self.space_command[0]:
                await self.show(**self.main_clock.challenge(now))
            ws = self.observer
            if ws and ws.prepared and not ws.closed and now >= observer_due:
                observer_due = now+.15
                with suppress(ConnectionError, RuntimeError, ClientError, asyncio.TimeoutError):
                    await asyncio.wait_for(ws.send_json(self.observer_clock.challenge(self.body.clock())), .1)
            await asyncio.sleep(.04 if self.body.space.scanning or self.body.space.guard else .15)

    async def observer_socket(self, request):
        ticket = request.headers.get('X-Maju-Observer', '')
        if (not self.observer_ticket or time.monotonic() >= self.observer_deadline
                or not secrets.compare_digest(ticket.encode(), self.observer_ticket.encode())):
            raise web.HTTPForbidden()
        self.observer_ticket = None
        self.observer_clock = FrameClock()
        ws = web.WebSocketResponse(heartbeat=5, max_msg_size=1024)
        self.observer = ws
        try:
            await ws.prepare(request)
            async for msg in ws:
                if self.observer is not ws or msg.type != WSMsgType.TEXT:
                    break
                try:
                    data = json.loads(msg.data)
                except (ValueError, RecursionError):
                    break
                with self.body.lock:
                    now = self.body.clock()
                    if not self.body.space.zone(data, now, self.observer_clock.delay(data, now)):
                        break
        finally:
            if self.observer is ws:
                self.observer = None
                with self.body.lock:
                    self.body.space.set_observer('lost')
        return ws

    async def space_control(self, m):
        action = m['do']
        if self.body.space.phase and action in ('save', 'load', 'clear'):
            raise ValueError(tr('먼저 스캔을 끝내세요.'))
        if action in ('save', 'load'):
            if not self.space_file:
                raise ValueError(tr('저장된 지도를 읽을 수 없어요.'))
            try:
                if action == 'save':
                    self.body.space.save_map(self.space_file)
                else:
                    self.body.space.load_map(self.space_file)
            except (OSError, json.JSONDecodeError, RecursionError) as e:
                raise ValueError(tr('저장된 지도를 읽을 수 없어요.')) from e
            return
        if action == 'clear' and self.space_file:
            try:
                self.space_file.unlink(missing_ok=True)
            except OSError as e:
                raise ValueError(tr('저장된 지도를 지우지 못했어요.')) from e
            self.body.space.saved = False
        if action in ('enable', 'scan', 'manual', 'auto'):
            self.need_app(19)
            if self.pairing:
                raise ValueError(tr('공간과 안전에서 감지 상태를 확인하세요.'))
        if action in ('scan', 'manual', 'auto') and self.shot:
            raise ValueError(tr('이미 사진을 찍는 중이다'))
        if action == 'observer':
            serial = m['serial']
            if (not isinstance(serial, str) or not serial or ':' in serial or '_adb-tls-connect' in serial
                    or not self.settings.phone_serial or not self.phone or self.pairing
                    or serial in (self.settings.phone_serial, self.linked) or self.observer or self.observer_ticket):
                raise ValueError(tr('주 폰을 먼저 페어링하고 다른 USB 폰을 선택하세요.'))
            found = next((p for p in await phones() if p['serial'] == serial and p['ready']), None)
            if not found or not found['app']:
                raise ValueError(tr('보조 폰에 최신 마주 앱을 설치하고 USB로 연결하세요.'))
        try:
            self.body.space_action(action, box=m.get('box'), index=m.get('index'))
        except OSError as e:
            raise ValueError(tr('팔이 연결되지 않았어요')) from e
        if action not in ('scan', 'manual', 'finish', 'cancel', 'reset', 'clear'):
            self.store(self.settings)
        if action in ('disable', 'disconnect'):
            self.observer_ticket, self.observer_serial = None, ''
            old, self.observer = self.observer, None
            if old:
                await old.close()
        if action == 'observer':
            self.observer_serial = serial
            self.observer_ticket = secrets.token_hex(32)
            self.observer_deadline = time.monotonic()+90
            try:
                await launch_observer(serial, self.observer_ticket)
            except (OSError, RuntimeError):
                self.observer_ticket = None
                with self.body.lock:
                    self.body.space.set_observer('lost')
                raise ValueError(tr('보조 폰에 최신 마주 앱을 설치하고 USB로 연결하세요.')) from None
        await self.send_space()

    # 콘솔

    async def console_socket(self, request):
        if request.headers.get('Origin') not in ORIGINS:
            raise web.HTTPForbidden()
        if self.auth.exists and not self.signed(request):
            raise web.HTTPUnauthorized()
        # 얼굴 꾸러미(20MB까지)를 글자로 바꿔 받는다.
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=30*2**20)
        await ws.prepare(request)
        self.consoles.add(ws)
        await ws.send_json(dict(t='hello', demo=self.demo, build=build_id(), packs=self.packs.public(), settings=self.settings.dump(), choices=CHOICES, ranges=RANGES, moods=MOODS,
                                moves=list(GESTURES), eyes=EYES, log=list(self.log), eleven=bool(self.ears.eleven_key())))
        await ws.send_json(dict(t='tasks', items=self.jobs_shown()))
        await ws.send_json(dict(t='setup', **self.setup()))
        if not self.demo:
            self.spawn(self.send_models(ws))
            self.spawn(self.send_voices())
        await ws.send_json(dict(t='llm', **self.mind.links.public()))
        self.spawn(self.tell_models())
        await self.screen_changed()
        await self.tell_agents()
        await self.tell_board()
        await ws.send_json(dict(t='quota', items=self.quota))
        if not self.demo:
            self.spawn(self.look_quota())
        self.spawn(self.tell_nearby())
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        back = await self.from_console(json.loads(msg.data))
                        if back:
                            await ws.send_json(back)
                    except (KeyError, TypeError, ValueError, RuntimeError) as e:
                        await ws.send_json(dict(t='error', text=hide(str(e))))
        finally:
            self.drop_console(ws)
        return ws

    async def send_models(self, ws):
        try:
            items = await self.mind.models()
        except (ClientError, OSError, asyncio.TimeoutError, KeyError, RuntimeError, ValueError):
            items = []
        if not ws.closed:
            with suppress(ConnectionError, RuntimeError, ClientError):
                await ws.send_json(dict(t='models', items=items))

    async def send_voices(self, check=False):
        """check는 키를 바꿨거나 사람이 확인을 눌렀을 때만."""
        items = []
        try:
            if check:
                await self.mouth.check()
            items = await self.mouth.voices()
        except (ClientError, OSError, asyncio.TimeoutError, KeyError):
            pass
        await self.tell_consoles(t='voices', items=items, used=self.mouth.used(), trouble=self.mouth.trouble)

    async def from_console(self, m):
        kind = m['t']
        if kind == 'space':
            async with self.space_lock:
                await self.space_control(m)
        elif kind == 'set':
            values = {k: v for k, v in m['values'].items() if not k.startswith('space_') and not k.endswith('_sign') and k not in ('signs_checked', 'phone_serial', 'onboarded', 'faces', 'air')}
            for path in values.get('projects', []):
                if not isinstance(path, str) or not Path(path).is_absolute() or not Path(path).is_dir():
                    raise ValueError(tr('없는 폴더: {0}', path))
            if values.get('agent_folder') and not (Path(values['agent_folder']).is_absolute() and Path(values['agent_folder']).is_dir()):
                raise ValueError(tr('없는 폴더: {0}', values["agent_folder"]))
            shlex.split(values.get('agent_command', ''))
            if 'persona' in values:
                values['persona'] = source(values['persona'])
            before, spoke = self.settings.stt, current()
            if any(k in values and values[k] != getattr(self.settings, k) for k in ('brain', 'agent_command', 'agent_model', 'agent_folder', 'agent_access')):
                self.trusted.clear()
            if values.get('brain', self.settings.brain) != self.settings.brain:
                values = dict(agent_model='') | values
                self.queued = None
                await self.agents.forget()
                await self.screens.close('voice')
            self.settings.update(values)
            if {'learn_directions', 'follow', 'memory'} & values.keys() and not self.settings.remembers_directions:
                self.body.pause_learning()
            if 'agent_resume' in values:
                self.agents.remember_session()
            if 'board' in values:
                await self.tell_board()
            use(self.settings.language)
            if current() != spoke:
                if self.settings.names == [NAMES[spoke]]:
                    self.settings.names = [NAMES[current()]]
                self.mind.history.clear()
                self.spawn(self.tell_agents())
            if self.agents.on and {'brain', 'agent_command', 'agent_model', 'agent_folder', 'agent_access'} & set(values):
                self.spawn(self.warm_agent())
            self.store(self.settings)
            if self.settings.stt != before:
                self.warm_ears()
            self.mouth.warm()
            self.spawn(self.tell_models())
            await self.show(**self.phone_config())
            await self.tell_consoles(t='settings', settings=self.settings.dump())
        elif kind == 'recheck':
            self.settings.signs_checked = False
            self.checked = False
            self.store(self.settings)
            await self.tell_setup()
        elif kind in ('phones', 'pair', 'paired', 'install'):
            await self.pair(kind, str(m.get('serial', '')), bool(m.get('ok')))
        elif kind in ('llm_list', 'llm_save'):
            await self.connect_llm(kind, m)
        elif kind == 'nearby':
            await self.tell_nearby()
        elif kind == 'hook':
            await asyncio.to_thread(self.hooks.set, m['agent'], bool(m['on']))
            await self.tell_agents()
        elif kind == 'board_clear':
            await self.board.clear()
        elif kind == 'air':
            await self.air.set(bool(m['on']))
            self.settings.air = self.air.on
            self.store(self.settings)
            await self.show(t='air', **self.air.card())
            await self.tell_consoles(t='settings', settings=self.settings.dump())
        elif kind == 'plugins':
            await self.tell_plugins()
        elif kind == 'plugin_add':
            try:
                raw = base64.b64decode(m['data'], validate=True)
            except ValueError:
                raise ValueError(tr('zip 파일이 아니에요')) from None
            return dict(t='plugin_added', id=await self.plugins.add(raw))
        elif kind == 'plugin_link':
            folder = str(m['folder']).strip()
            return dict(t='plugin_added', id=await self.plugins.add(await asyncio.to_thread(pack_plugin, folder), folder))
        elif kind == 'plugin_reload':
            await self.plugins.reload(m['id'])
        elif kind == 'plugin_turn':
            await self.plugins.turn(m['id'], bool(m['on']), m.get('granted') or ())
        elif kind == 'plugin_set':
            await self.plugins.set(m['id'], m['values'])
        elif kind == 'plugin_say':
            r = self.plugins.runners.get(m['id'])
            if not r or r.face['way'] != 'inside':
                raise ValueError(tr('없는 플러그인이에요'))
            return dict(t='plugin_reply', id=m['id'], ask=m.get('ask'), data=await r.answer(str(m['name']), m.get('data')))
        elif kind == 'plugin_drop':
            await self.plugins.drop(m['id'])
        elif kind == 'pack_get':
            if self.packs.path(m['id']):
                return dict(t='pack', **await asyncio.to_thread(self.packs.whole, m['id']))
        elif kind == 'pack_add':
            try:
                raw = base64.b64decode(m['data'], validate=True)
            except ValueError:
                raise ValueError(tr('zip 파일이 아니에요')) from None
            key = await asyncio.to_thread(self.packs.add, raw)
            await self.tell_consoles(t='packs', items=self.packs.public())
            await self.wear(key)
        elif kind == 'pack_drop':
            self.packs.drop(m['id'])
            if self.settings.face == m['id']:
                await self.wear('round')
            await self.tell_consoles(t='packs', items=self.packs.public())
        elif kind == 'face_read':
            return dict(t='face_code', face=faces.read(m['code']))
        elif kind in ('face_save', 'face_drop'):
            if kind == 'face_save':
                made, key = faces.put(self.settings.faces, m['face'], str(m.get('id') or ''))
            else:
                made, key = [f for f in self.settings.faces if f['id'] != m['id']], 'round' if self.settings.face == m['id'] else self.settings.face
            self.settings.update(dict(faces=made))
            self.settings.update(dict(face=key))
            self.store(self.settings)
            await self.show(**self.phone_config())
            await self.tell_consoles(t='settings', settings=self.settings.dump())
        elif kind == 'quota':
            self.spawn(self.look_quota())
        elif kind == 'quota_key':
            write_private('cliproxy-management', m['key'].strip())
            self.locked = ''
            self.spawn(self.look_quota())
        elif kind == 'usage':
            return dict(t='usage', **self.usage.view(m['unit'], await self.voice_spent(m['unit'])))
        elif kind == 'agents':
            await self.tell_agents()
        elif kind == 'agent_add':
            made = self.clients.add(m['kind'], MCP)
            await self.tell_agents()
            return dict(t='agent_made', kind=m['kind'], **made)
        elif kind == 'agent_drop':
            self.clients.drop(m['id'])
            await self.screens.close(m['id'])
            await self.tell_agents()
        elif kind == 'skill':
            self.clients.teach(m['name'], bool(m['on']))
            await self.tell_agents()
        elif kind == 'screen_test':
            self.gate.screen_ready()
            await self.screens.put('console', tr('콘솔'), 'test', tr('블로그 배포'), sample(), 60, 'auto')
        elif kind == 'agent_new':
            if not self.agents.on:
                raise ValueError(tr('말로 시킬 에이전트를 먼저 골라 주세요.'))
            if self.work or self.reply or self.queued or (self.talk and not self.talk.done()):
                raise ValueError(tr('진행 중인 일을 마친 뒤 새 세션을 시작하세요.'))
            self.trusted.clear()
            await self.agents.forget()
            await self.screens.close('voice')
            try:
                await self.agents.ready()
            except (OSError, asyncio.TimeoutError, RuntimeError, KeyError) as e:
                raise ValueError(tr('{0}를 켜지 못했어요: {1}', tr(TITLES[self.settings.brain]), hide(str(e))[:180])) from e
            return dict(t='agent_started')
        elif kind == 'agent_models':
            try:
                items = await self.agents.models() if self.agents.on else []
            except (RuntimeError, OSError, asyncio.TimeoutError, KeyError):
                items = []
            await self.tell_consoles(t='agent_models', brain=self.settings.brain, items=items)
        elif kind == 'shelf':
            await self.keep_model(m['do'], m['name'])
        elif kind in ('rights', 'open_right', 'back_to_app'):
            await self.rights(kind, m.get('name'))
        elif kind in ('arm', 'cal'):
            await self.fit(kind, m['do'])
        elif kind == 'onboard':
            self.settings.onboarded = bool(m['done'])
            self.store(self.settings)
            await self.tell_setup()
        elif kind == 'look':
            if m['way'] == 'follow':
                self.body.release()
            else:
                self.body.aim([(m['way'], min(max(float(m.get('degrees', 15)), 0), 60))], 15)
        elif kind == 'eleven':
            write_private('elevenlabs', m['key'].strip())
            await self.tell_consoles(t='eleven', saved=bool(self.ears.eleven_key()))
            self.spent_kept = {}
            await self.send_voices(check=True)
        elif kind == 'voice_check':
            await self.send_voices(check=True)
        elif kind == 'voice_find':
            try:
                items = await self.mouth.library(m.get('gender', ''), m.get('search', ''))
            except (ClientError, OSError, asyncio.TimeoutError, KeyError):
                raise ValueError(tr('ElevenLabs에 연결하지 못했어요')) from None
            await self.tell_consoles(t='voice_found', items=items)
        elif kind == 'voice_add':
            try:
                voice = await self.mouth.adopt(m['id'], m['owner'], m['name'])
            except (ClientError, OSError, asyncio.TimeoutError, KeyError):
                raise ValueError(tr('ElevenLabs에 연결하지 못했어요')) from None
            self.settings.update(dict(voice='elevenlabs', voice_id=voice))
            self.store(self.settings)
            await self.tell_consoles(t='settings', settings=self.settings.dump())
            await self.send_voices()
        elif kind in ('stand', 'lie'):
            self.command(kind)
        elif kind == 'react':
            await self.react(m.get('mood'), m.get('move'))
            if m.get('eyes') in EYES:
                await self.show(t='eyes', name=m['eyes'])
        elif kind == 'page':
            await self.page(tr('세로 화면 시험'), [tr('화면이 세로로 돌아가요'), tr('긴 내용은 이렇게 보여줘요'), tr('1. 물 550 ml를 끓인다'), tr('2. 면과 스프를 넣는다'), tr('3. 4분 뒤에 불을 끈다'), tr('화면을 두드리면 닫혀요')])
        elif kind == 'say':
            if m['text'].strip():
                await self.note('나', m['text'].strip()[:1000])
                self.start_talk(m['text'].strip()[:1000])
        elif kind == 'beep':
            text = tr('삐쀼삐쀼! 이런 소리는 어때?') if self.settings.voice == 'beep' else tr('안녕! 내 이름은 {0}. 이 목소리는 어때?', self.settings.names[0])
            await self.show(t='say', start=True, text=text)
            await self.show(t='say', end=True, text='')
            self.mouth.start()
            self.mouth.feed(text)
            self.mouth.end()
        elif kind == 'memory':
            await self.tell_memory()
        elif kind == 'memory_put':
            self.memory.put(m['text'], m.get('due'), m.get('id'))
            await self.tell_memory()
        elif kind == 'memory_drop':
            self.memory.drop(m['id'])
            await self.tell_memory()
        elif kind in ('directions_clear', 'memory_clear'):
            async with self.direction_lock:
                if kind == 'memory_clear':
                    self.memory.clear()
                else:
                    self.memory.save_directions(None)
                self.body.forget_directions()
            await self.tell_memory()
        elif kind == 'forget':
            self.queued = None
            if self.talk and not self.talk.done():
                self.talk.cancel()
                await asyncio.gather(self.talk, return_exceptions=True)
            self.mouth.stop()
            self.voiced, self.called_as, self.open_until = '', '', 0
            self.log.clear()
            await self.tell_consoles(t='log_clear')
            self.mind.history.clear()
            self.trusted.clear()
            await self.agents.forget()
            await self.screens.close('voice')
        elif kind == 'stop_task':
            await self.tasks.stop(m['id'])

    # AI 모델

    async def connect_llm(self, kind, m):
        """고른 서비스에서 모델 목록을 받거나, 모델에 한마디 시켜 보고 되면 저장한다."""
        link = self.mind.links.draft(str(m['name']), str(m.get('url', '')), str(m.get('kind', '')), str(m.get('key', '')))
        try:
            if kind == 'llm_list':
                items = await llm_models(link)
                return await self.tell_consoles(t='llm_models', name=link['name'], items=items)
            model = str(m['model']).strip()[:200]
            if not model:
                raise ValueError(tr('모델을 골라 주세요'))
            took, tools = await self.mind.trial(link, model)
        except (RuntimeError, ClientError, OSError, asyncio.TimeoutError, KeyError, ValueError) as e:
            text = str(e) if isinstance(e, (RuntimeError, ValueError)) and str(e) else tr('API에 연결하지 못했어요. 주소를 확인해 주세요')
            if link['key']:
                text = text.replace(link['key'], '●●●')
            return await self.tell_consoles(t='llm_failed', name=link['name'], text=hide(text)[:260])
        if self.mind.links.data['active'] and self.mind.links.get() != link:
            if not self.agents.on and self.talk and not self.talk.done():
                self.talk.cancel()
                await asyncio.gather(self.talk, return_exceptions=True)
            self.mind.history.clear()
        self.mind.links.save(link)
        self.settings.update(dict(model=model))
        self.store(self.settings)
        await self.tell_consoles(t='settings', settings=self.settings.dump())
        await self.tell_consoles(t='llm', **self.mind.links.public())
        await self.tell_consoles(t='llm_saved', model=model, took=took, tools=tools)
        for ws in list(self.consoles):
            self.spawn(self.send_models(ws))

    async def watch_quota(self):
        while True:
            await asyncio.sleep(300 if self.quota else 15)
            await self.look_quota()

    async def look_quota(self):
        """남은 사용량을 물어 콘솔에 알린다."""
        if self.asking.locked():
            return
        async with self.asking:
            items = []
            for ask in (self.quota_mind, self.quota_voice):
                try:
                    items.append(await ask())
                except (ClientError, OSError, asyncio.TimeoutError, KeyError, TypeError, ValueError, RuntimeError):
                    items.append(None)
            self.quota = [quota.least(q) for q in items if q]
            await self.tell_consoles(t='quota', items=self.quota)

    async def quota_mind(self):
        brain = self.settings.brain
        if brain == 'codex':
            return dict(id='llm', title='Codex', windows=quota.codex(await self.agents.limits()))
        if brain != 'builtin':
            return dict(id='llm', title=tr(TITLES[brain]), windows=getattr(self.agents.now, 'left', None) or [], note=tr('이 에이전트는 남은 양을 따로 알려주지 않아요'))
        link = self.mind.links.get()
        title = next(x['title'] for x in self.mind.links.public()['items'] if x['name'] == link['name'])
        key = private('cliproxy-management') if local_proxy(link) else ''
        if link['name'] == 'cliproxy' and key and self.locked == key:
            # 틀린 키로 거듭 물으면 CLIProxy가 이 Mac을 30분 동안 막는다.
            return dict(id='llm', title=title, need='management', note=tr('CLIProxy 관리 키가 맞지 않아요'))
        try:
            return dict(id='llm', title=title, model=self.settings.model) | await quota.llm(link, key, self.settings.model)
        except quota.Locked as e:
            self.locked = key
            return dict(id='llm', title=title, need='management', note=str(e))

    async def voice_spent(self, unit):
        """콘솔이 10초마다 묻지만 ElevenLabs에는 30초에 한 번만 묻는다."""
        key, (at, kept) = self.ears.eleven_key(), self.spent_kept.get(unit, (-1e9, ()))
        if not key or unit not in ('minute', 'hour', 'day'):
            return ()
        if time.monotonic()-at > 30:
            try:
                kept = await quota.spent(self.mouth.base, key, unit)
            except (ClientError, OSError, asyncio.TimeoutError, KeyError, TypeError, ValueError):
                pass
            self.spent_kept[unit] = time.monotonic(), kept
        return kept

    async def quota_voice(self):
        key = self.ears.eleven_key()
        if not key:
            return None
        try:
            return dict(id='voice', title='ElevenLabs') | await quota.elevenlabs(self.mouth.base, key)
        except quota.Locked as e:
            return dict(id='voice', title='ElevenLabs', note=str(e))

    def used_models(self):
        s = self.settings
        used = {'asr-1.7b'} if s.auto_listen or s.stt == 'local-1.7b' else set()
        used |= {'asr-0.6b'} if s.stt != 'local-1.7b' else set()
        return used | ({s.voice} & set(MODELS))

    def warm_ears(self):
        stt = self.settings.stt
        name = stt.replace('local', 'asr')
        self.ears.warm(stt if name in MODELS and ready(name) else '', wake=ready('asr-1.7b'))

    async def tell_models(self):
        await self.tell_consoles(t='shelf', items=await asyncio.to_thread(self.shelf.state, self.used_models()))

    async def keep_model(self, do, name):
        if name not in MODELS:
            raise ValueError(tr('모르는 모델이에요'))
        if do == 'get':
            self.spawn(self.fetch_model(name))
        elif do == 'halt':
            self.shelf.halt(name)
        elif do == 'drop':
            if name in self.used_models():
                raise ValueError(tr('지금 쓰는 모델이라 지울 수 없어요. 먼저 다른 것으로 바꿔 주세요'))
            gone = self.ears.forget(name.replace('asr', 'local')) if name.startswith('asr') else self.mouth.forget(name)
            await asyncio.wrap_future(gone)
            await asyncio.to_thread(self.shelf.drop, name)
            await self.tell_models()

    async def fetch_model(self, name):
        try:
            await self.shelf.get(name)
        except (ValueError, OSError) as e:
            await self.tell_consoles(t='error', text=str(e))
            return
        if ready(name):
            self.warm_ears() if name.startswith('asr') else self.mouth.warm()

    async def watch_models(self):
        while True:
            await asyncio.sleep(1)
            if self.shelf.jobs:
                await self.tell_models()

    # 권한

    async def rights(self, kind, name):
        serial = self.settings.phone_serial or self.linked
        if kind != 'rights':
            if not serial:
                raise ValueError(tr('폰을 먼저 연결해 주세요'))
            if self.body.state in MOVING:
                raise ValueError(tr('폰에서 설정을 열면 로봇이 앞을 못 봐요. 먼저 팔을 눕혀 주세요'))
            if kind == 'back_to_app':
                await launch(serial, self.token)
            else:
                await adb('-s', serial, 'shell', 'am', 'start', '-a', RIGHTS[name][2], *(('-d', f'package:{APP}') if RIGHTS[name][3] else ()))
        await self.tell_consoles(t='rights', phone=await phone_rights(serial) if serial else [], mac=[
            dict(name='adb', title='adb', hint=tr('폰을 연결하고 앱을 설치할 때 써요'), ok=bool(shutil.which('adb'))),
            dict(name='opencode', title='OpenCode', hint=tr('코드 작업을 맡길 때 써요'), ok=bool(shutil.which('opencode'))),
            dict(name='arm', title=tr('팔 USB'), hint=tr('모터에 명령을 보낼 때 써요'), ok=self.body.motors is not None)])

    # 첫 실행: 폰과 팔

    def setup(self):
        s = self.body.snapshot()
        return dict(wireless=self.wireless, onboarded=self.settings.onboarded, phone=bool(self.phone and not self.phone.closed), serial=self.settings.phone_serial,
                    linked=self.linked, phone_asleep=bool(self.sleeping_phone and self.sleeping_phone == self.settings.phone_serial),
                    pairing=self.pairing and dict(serial=self.pairing['serial'], code=self.pairing['code'], ready=bool(self.phone)),
                    arm=dict(state=s['state'], note=s['note'], differs=self.differs, boards=self.boards,
                             board=self.settings.arm_board, replies=self.motor_replies), cal=self.cal.state(), signs=self.settings.signs_checked)

    async def tell_setup(self):
        await self.tell_consoles(t='setup', **self.setup())

    async def show_code(self):
        await self.show(t='card', title=tr('페어링'), value=self.pairing['code'], lines=[tr('콘솔에 같은 숫자가 보이면 확인을 누르세요')], seconds=90)

    async def pair(self, kind, serial, ok):
        if kind == 'phones':
            return await self.tell_consoles(t='phones', items=await phones())
        if self.observer_serial and serial == self.observer_serial:
            raise ValueError(tr('먼저 공간과 안전에서 보조 폰 연결을 끊어 주세요.'))
        if kind == 'paired':
            asked, self.pairing = self.pairing, None
            if asked and self.body.space.enabled and asked['serial'] != self.settings.phone_serial:
                await self.space_control(dict(do='disable'))
            if ok and asked and self.phone:
                self.settings.phone_serial = asked['serial']
                self.store(self.settings)
                await self.show(t='card', title=tr('페어링'), value=tr('완료'), lines=[tr('이제 이 폰이 얼굴이에요')], seconds=4)
            return await self.tell_setup()
        found = {p['serial']: p for p in await phones()}
        if serial not in found or not found[serial]['ready']:
            raise ValueError(tr('폰이 보이지 않아요. USB와 폰의 디버깅 허용을 확인해 주세요'))
        if kind == 'install':
            return await self.tell_consoles(t='installed', text=await install(serial))
        if not found[serial]['app']:
            raise ValueError(tr('폰에 앱이 없어요. 먼저 앱을 설치해 주세요'))
        if self.body.space.enabled and serial != self.settings.phone_serial:
            if self.body.space.guard or self.body.state in MOVING:
                raise ValueError(tr('공간과 안전에서 감지 상태를 확인하세요.'))
            await self.space_control(dict(do='disable'))
        self.pairing = dict(serial=serial, code=f'{secrets.randbelow(9000)+1000}')
        if self.body.space.enabled:
            await self.send_space()
        if self.phone and serial == self.linked:
            await self.show_code()
        else:
            if self.phone:
                await self.phone.close()
            await launch(serial, self.token)
            self.linked = serial
        await self.tell_setup()

    async def fit(self, kind, do):
        """팔을 다시 연결하거나 캘리브레이션 단계를 하나 진행한다. 모터를 다루는 일은 한 번에 하나만 한다."""
        if self.busy.locked():
            raise ValueError(tr('앞의 일이 아직 끝나지 않았어요'))
        async with self.busy:
            if kind == 'cal' and do == 'begin':
                if self.cal.step in ('center', 'range'):
                    raise ValueError(tr('이미 하고 있어요'))
                await asyncio.to_thread(self.body.detach)
                try:
                    await asyncio.to_thread(self.cal.begin)
                except Exception:
                    await self.join()
                    raise
            elif kind == 'cal' and do in ('center', 'finish', 'cancel'):
                moved = await asyncio.to_thread(getattr(self.cal, do))
                if do == 'finish':
                    self.settings.signs_checked = self.checked = False
                    self.store(self.settings)
                    await self.tell_consoles(t='calibrated', moved=moved)
                if do != 'center':
                    await self.join()
            elif kind == 'arm' and do in ('connect', 'restore'):
                self.boards = await asyncio.to_thread(boards)
                if self.cal.step in ('center', 'range'):
                    raise ValueError(tr('캘리브레이션을 먼저 끝내 주세요'))
                await asyncio.to_thread(self.body.detach)
                try:
                    if do == 'restore':
                        await asyncio.to_thread(self.cal.restore)
                finally:
                    await self.join()
            else:
                raise ValueError(tr('모르는 일'))
        await self.tell_setup()

    async def join(self):
        try:
            self.differs, self.motor_replies = False, None
            made = await asyncio.to_thread(self.arm)
            try:
                if self.body.space.manual:
                    if not await asyncio.to_thread(made.relaxed):
                        raise ValueError(tr('팔을 눕히고 모터 6개의 힘이 모두 꺼졌는지 확인하세요.'))
                    held = None
                else:
                    held = await asyncio.to_thread(made.rescue)
            except BaseException:
                with suppress(ConnectionError, OSError, RuntimeError):
                    await asyncio.to_thread(made.close, False)
                raise
            self.body.attach(made, held)
        except (ConnectionError, OSError, RuntimeError, ValueError) as e:
            self.arm_error(e)

    def arm_error(self, error):
        self.body.note, self.differs = str(error), isinstance(error, NeedsCalibration)
        self.motor_replies = error.replies if isinstance(error, MotorCheckFailed) else None

    async def watch_arm(self):
        """선이 빠졌다가 돌아오면 다시 붙인다. 팔을 스스로 세우지는 않는다."""
        wait, seen = 2, None
        while True:
            await asyncio.sleep(wait)
            if self.body.motors and not self.body.lost or self.cal.step in ('center', 'range') or self.busy.locked():
                wait, seen = 2, None
                continue
            async with self.busy:
                found = await asyncio.to_thread(boards)
                now = sorted((b['key'], b['port']) for b in found)
                was = self.setup()['arm']
                self.boards = found
                if not found:
                    if self.motor_replies is not None or self.differs or was['boards']:
                        self.motor_replies, self.differs = None, False
                        if not self.body.lost:
                            self.body.note = tr('팔을 찾지 못했어요. USB와 12V를 확인하세요')
                elif not self.differs or now != seen:
                    await asyncio.to_thread(self.body.detach)
                    await self.join()
                seen = now
            if self.body.motors and not self.body.lost:
                await self.note('로봇', tr('모터가 다시 연결됐어요'))
            wait = 2 if not found or self.differs or self.body.motors else min(wait+2, 10)
            if self.setup()['arm'] != was:
                await self.tell_setup()

    async def watch_joints(self):
        """손으로 움직이는 동안 각도를 재서 콘솔에 보여준다."""
        tick = 0
        while True:
            await asyncio.sleep(.04)
            if self.cal.step != 'range' or self.busy.locked():
                continue
            async with self.busy:
                try:
                    await asyncio.to_thread(self.cal.look)
                except (ConnectionError, OSError) as e:
                    await self.note('오류', tr('모터를 읽지 못했어요: {0}', e)[:200])
                    await asyncio.sleep(1)
            tick += 1
            if tick % 4 == 0:
                await self.tell_setup()

    # 로그인

    def signed(self, request):
        return self.auth.valid(request.cookies.get(COOKIE))

    async def api(self, request):
        if request.method == 'GET':
            return web.json_response(self.auth.state(self.signed(request)) | dict(callback=f'http://127.0.0.1:{PORT}{CALLBACK}'))
        if request.headers.get('Origin') not in ORIGINS or request.content_type != 'application/json':
            raise web.HTTPForbidden()
        m, do, token = await request.json(), request.match_info['do'], None
        try:
            if do == 'create':
                token = await self.auth.create(m['user'], m['password'])
            elif do == 'login':
                token = await self.auth.login(m['user'], m['password'])
            elif not self.signed(request):
                raise web.HTTPUnauthorized()
            elif do == 'password':
                token = await self.auth.change(m['old'], m['password'])
            elif do == 'logout':
                self.auth.close(request.cookies.get(COOKIE))
            elif do == 'oidc':
                self.auth.configure(m['enabled'], m['issuer'], m['client_id'], m.get('secret'))
            elif do == 'unlink':
                self.auth.unlink()
            else:
                raise web.HTTPNotFound()
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            return web.json_response(dict(error=str(e) if isinstance(e, ValueError) else tr('빠진 값이 있어요')), status=400)
        answer = web.json_response(self.auth.state(do != 'logout'))
        if token:
            self.keep(answer, token)
        elif do == 'logout':
            answer.del_cookie(COOKIE)
        if do in ('create', 'password', 'logout'):
            for ws in list(self.consoles):
                self.spawn(ws.close())
        return answer

    def keep(self, answer, token):
        answer.set_cookie(COOKIE, token, max_age=30*86400, httponly=True, samesite='Lax')

    async def oidc_start(self, request):
        link = 'link' in request.query
        if link and not self.signed(request):
            raise web.HTTPFound('/')
        try:
            url, state = await self.auth.begin(f'http://127.0.0.1:{PORT}', link)
        except (ValueError, ClientError, asyncio.TimeoutError) as e:
            raise web.HTTPFound('/?error='+quote(str(e) or tr('OIDC 서버에 연결하지 못했어요'))) from None
        answer = web.HTTPFound(url)
        answer.set_cookie(ASKED, state, max_age=600, httponly=True, samesite='Lax', path=CALLBACK)
        raise answer

    async def oidc_back(self, request):
        q = request.query
        try:
            if 'error' in q:
                raise ValueError(tr('OIDC 로그인을 취소했거나 거절됐어요'))
            token = await self.auth.finish(q.get('code', ''), q.get('state', ''), request.cookies.get(ASKED), self.signed(request))
        except (ValueError, ClientError, asyncio.TimeoutError) as e:
            raise web.HTTPFound('/?error='+quote(str(e) or tr('OIDC 서버에 연결하지 못했어요'))) from None
        answer = web.HTTPFound('/')
        self.keep(answer, token)
        answer.del_cookie(ASKED, path=CALLBACK)
        raise answer

    async def review_map(self, key):
        routes = await asyncio.to_thread(self.body.reach, key)
        if key == self.body.survey() and not self.body.space.phase:
            self.review = dict(**scene(key[0], key[1]), routes=routes)
            self.review_key = key

    async def report(self):
        last, was_hot = None, False
        while True:
            state = self.body.snapshot()
            online = bool(self.phone and not self.phone.closed)
            with self.body.lock:
                if self.observer_ticket and time.monotonic() >= self.observer_deadline:
                    self.observer_ticket = None
                    self.body.space.set_observer('lost')
                now = self.body.clock()
                tracking = bool(self.body.space.enabled or self.body.space.phase or self.body.space.landmarks or self.body.space.boxes)
                space = self.body.space.public(now, self.body.actual if state['joints'] else {})
                space['resume'] = self.body.resume_state(now)
                if self.body.space.manual and state['state'] == 'resting':
                    state['state'] = 'manual'
            if self.space_command is not None:
                await self.send_space()
            if not tracking:
                self.review = self.review_key = None
            elif self.consoles and not space['phase']:
                key = self.body.survey()
                if key != self.review_key:
                    self.review = self.review_key = None
                    if not self.review_task or self.review_task.done():
                        self.review_task = self.spawn(self.review_map(key))
                space['review'] = self.review
            await self.tell_consoles(t='status', demo=self.demo, body=state, phone=online, senses=self.senses, space=space,
                                     direction_summary=self.body.direction_summary(), quiet=self.settings.is_quiet())
            await self.show_search()
            mini = (state['state'], state['note'], state['asleep'], state['hot'])
            if state['hot'] != was_hot:
                was_hot = state['hot']
                await self.note('로봇', tr('모터가 뜨거워요. 천천히 움직일게요') if was_hot else tr('다 식었어요. 이제 다시 설 수 있어요'))
            if mini != last or not online:
                await self.show(t='body', state=state['state'], note=state['note'], asleep=state['asleep'], hot=state['hot'])
                last = mini if online else None
            if self.settings.signs_checked and not self.checked:
                self.checked = True
                self.store(self.settings)
                await self.tell_setup()
            await asyncio.sleep(.2)

    async def sky(self):
        while True:
            try:
                if self.settings.city:
                    await weather(self.settings.city)
            except (ClientError, OSError, asyncio.TimeoutError, KeyError, TypeError, ValueError):
                pass
            await asyncio.sleep(620)

    async def company(self):
        """오래 못 본 사람이 나타나면 먼저 말을 건다."""
        save_at = 0
        while True:
            await asyncio.sleep(1)
            now, s = time.monotonic(), self.body.snapshot()
            profile = self.body.directions
            if profile.last and now-profile.last[0] > EXPIRE:
                self.body.forget_directions()
                self.body.directions.revision += 1
            if self.body.directions.dirty and (now >= save_at or s['state'] == 'resting'):
                await self.save_directions()
                save_at = now+15
            self.check_presence(now, s, quiet=self.settings.is_quiet())

    def check_presence(self, now, s, *, quiet):
        if not s['face']:
            self.away_since = self.away_since or now
            self.face_since = None
            self.returned = 0
            if self.present and now-self.away_since > 5:
                self.present = False
                self.plugins.tell('gone')
            return
        if not self.present:
            self.present = True
            self.plugins.tell('seen')
        if self.face_since is None:
            self.face_since = now
            self.returned = now-self.away_since if self.away_since is not None else 0
            self.away_since = None
        wait = self.settings.talk_minutes*60
        if (quiet or not wait or self.drowsy or s['state'] != 'standing' or s['asleep']
                or self.talk and not self.talk.done() or now-self.last_talk <= wait):
            self.returned = 0
        if now-self.face_since > 2 and self.returned > 60:
            minutes, self.returned = round(self.returned/60), 0
            self.start_talk(tr('[상황] {0}분 만에 사람이 다시 앞에 나타났다. 짧게 반겨라.', minutes), automatic=True)


def echoed(heard, voiced):
    """들은 글이 방금 한 말의 메아리인지. 받아쓰기가 조금 틀려도 알아본다."""
    a, b = (re.sub(r'\W', '', x).lower() for x in (heard, voiced[-600:]))
    if not a or not b:
        return False
    same = sum(m.size for m in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks() if m.size > (2 if len(a) > 5 else 1))
    return same/len(a) > .6


def newest_app():
    try:
        return json.loads((APK.parent/'output-metadata.json').read_text())['elements'][0]['versionCode']
    except (OSError, ValueError, KeyError, IndexError):
        return 0


def build_id():
    """콘솔 파일이 바뀌면 달라진다. 열어 둔 탭이 이것을 보고 새로고침한다."""
    return str(max(f.stat().st_mtime_ns for f in (HERE/'web').iterdir()))


async def words(request):
    """콘솔이 켜질 때 쓰는 번역. 로그인 화면도 번역해야 해서 누구나 읽는다."""
    return web.json_response(dict(lang=current(), names={k: v[0] for k, v in LANGUAGES.items()}, words=book(current())), headers={'Cache-Control': 'no-store'})


async def page(request):
    return web.FileResponse(HERE/'web/index.html', headers={
        'Cache-Control': 'no-store', 'X-Frame-Options': 'DENY', 'Referrer-Policy': 'no-referrer',
        'Content-Security-Policy': "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' ws:; media-src https://storage.googleapis.com https://*.elevenlabs.io; frame-ancestors 'none'; base-uri 'none'"})


@web.middleware
async def local_only(request, handler):
    """다른 이름으로 들어온 요청을 막는다. 웹사이트가 자기 주소를 127.0.0.1로 돌려 붙는 것을 막기 위해서다."""
    if (request.host or '').rsplit(':', 1)[0] not in ('127.0.0.1', 'localhost'):
        raise web.HTTPForbidden()
    back = await handler(request)
    if request.path.startswith(('/web/', '/plugin/')):
        # 바뀌었는지 늘 물어보게 한다. 안 그러면 브라우저가 옛 파일을 계속 쓴다.
        back.headers['Cache-Control'] = 'no-cache'
    return back


async def adb(*args, wait=10):
    process = await asyncio.create_subprocess_exec('adb', *args, stdout=asyncio.subprocess.PIPE,
                                                   stderr=asyncio.subprocess.DEVNULL)
    try:
        out, _ = await asyncio.wait_for(process.communicate(), wait)
        return out.decode()
    except asyncio.TimeoutError:
        return ''
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            await process.communicate()


async def phones():
    """USB로 보이는 폰. ready가 아니면 폰에서 디버깅을 허용하지 않은 것이다."""
    found = []
    for line in (await adb('devices', '-l')).splitlines()[1:]:
        part = line.split()
        if len(part) < 2 or part[0].startswith('emulator-'):
            continue
        model = next((x[6:].replace('_', ' ') for x in part if x.startswith('model:')), part[0])
        ready = part[1] == 'device'
        found.append(dict(serial=part[0], model=model, ready=ready,
                          app=ready and bool((await adb('-s', part[0], 'shell', 'pm', 'path', APP)).strip())))
    return found


# 폰 권한: (이름, 왜 쓰는지, 여는 설정 화면, 이 앱만 여는지)
DETAILS = 'android.settings.APPLICATION_DETAILS_SETTINGS'
RIGHTS = dict(
    camera=('카메라', '얼굴을 찾아 따라가요', DETAILS, True),
    mic=('마이크', '부르는 말과 대화를 들어요', DETAILS, True),
    install=('앱 업데이트 설치', '새 버전을 폰에서 바로 설치해요', 'android.settings.MANAGE_UNKNOWN_APP_SOURCES', True),
    battery=('배터리 최적화 제외', '오래 켜 둬도 앱이 꺼지지 않게 해요. 없어도 쓸 수 있어요', 'android.settings.IGNORE_BATTERY_OPTIMIZATION_SETTINGS', False))


async def phone_rights(serial):
    about, ops, idle = await asyncio.gather(
        adb('-s', serial, 'shell', 'dumpsys', 'package', APP), adb('-s', serial, 'shell', 'appops', 'get', APP, 'REQUEST_INSTALL_PACKAGES'),
        adb('-s', serial, 'shell', 'dumpsys', 'deviceidle', 'whitelist'))
    if 'versionName' not in about:
        return []
    ok = dict(camera='android.permission.CAMERA: granted=true' in about, mic='android.permission.RECORD_AUDIO: granted=true' in about,
              install='allow' in ops, battery=APP in idle)
    return [dict(name=k, title=tr(t), hint=tr(h), ok=ok[k], extra=k == 'battery') for k, (t, h, _, _) in RIGHTS.items()]


async def launch(serial, token):
    await adb('-s', serial, 'reverse', f'tcp:{PORT}', f'tcp:{PORT}')
    await adb('-s', serial, 'shell', 'am', 'start', '-n', f'{APP}/.MainActivity', '--es', 'token', token)


async def launch_observer(serial, ticket):
    await adb('-s', serial, 'reverse', f'tcp:{PORT}', f'tcp:{PORT}')
    result = await adb('-s', serial, 'shell', 'am', 'start', '-n', f'{APP}/dev.yslee.maju.ObserverActivity',
                       '--es', 'ticket', ticket, '--ei', 'port', str(PORT))
    if not result or 'Error' in result:
        raise RuntimeError('observer')


async def install(serial):
    """바로 설치하고, 샤오미처럼 막는 폰이면 파일을 보내 다운로드 폴더를 열어 준다."""
    if not APK.exists():
        raise ValueError(tr('앱 파일이 없어요. phone 폴더에서 먼저 빌드해 주세요'))
    if 'Success' in await adb('-s', serial, 'install', '-r', str(APK), wait=90):
        return tr('앱을 설치했어요')
    await adb('-s', serial, 'push', str(APK), '/sdcard/Download/Maju.apk', wait=60)
    await adb('-s', serial, 'shell', 'am', 'start', '-a', 'android.intent.action.VIEW_DOWNLOADS')
    return tr('폰에 다운로드 폴더를 열었어요. Maju.apk를 눌러 설치해 주세요')


async def keep_phone(brain):
    """USB가 다시 꽂히거나 앱이 꺼졌으면 통로를 열고 앱을 띄운다. 사람이 설정이나 설치 화면으로 나간 동안에는 덮지 않는다."""
    opened = None
    while True:
        try:
            found = [line.split('\t')[0] for line in (await adb('devices')).splitlines()
                     if line.endswith('\tdevice') and line.split('\t')[0] != brain.observer_serial]
            wanted = os.environ.get('MAJU_PHONE') or (brain.pairing or {}).get('serial') or brain.settings.phone_serial
            serial = (wanted if wanted in found else None) if wanted else next((s for s in found if not s.startswith('emulator-')), None)
            if not serial:
                opened = None
            elif brain.phone and brain.linked == serial:
                opened = serial
            sleeping = None
            awake = False
            if serial and not brain.phone:
                power = await adb('-s', serial, 'shell', 'dumpsys', 'power')
                if re.search(r'(?m)^\s*(?:mWakefulness=(?:Asleep|Dozing|Dreaming)|Display Power: state=OFF)\s*$', power):
                    sleeping = serial if not brain.phone else None
                else:
                    awake = bool(re.search(r'(?m)^\s*(?:mWakefulness=Awake|Display Power: state=ON)\s*$', power))
            if brain.sleeping_phone != sleeping:
                brain.sleeping_phone = sleeping
                await brain.tell_setup()
            if serial and not brain.phone and awake:
                if opened == serial and (await adb('-s', serial, 'shell', 'pidof', APP)).strip():
                    await adb('-s', serial, 'reverse', f'tcp:{PORT}', f'tcp:{PORT}')
                elif not brain.phone:
                    opened = brain.linked = serial
                    await launch(serial, brain.token)
                    await asyncio.sleep(6)
        except OSError:
            pass
        await asyncio.sleep(2)


class Demo(Brain):
    """실제 기기, 계정, 모델, 에이전트에 연결하지 않는 콘솔 체험."""
    demo = True

    def __init__(self, folder):
        super().__init__(FakeMotors(), Settings(signs_checked=True, onboarded=True, language=current()),
                         secrets.token_hex(16), lambda s: None, Auth(folder), links=Links(None))

    def eleven_key(self):
        return ''

    async def simulate_phone(self):
        while True:
            self.body.heartbeat()
            await asyncio.sleep(.2)

    async def tell_nearby(self):
        await self.tell_consoles(t='nearby', items=[])

    async def tell_agents(self):
        await self.tell_consoles(t='agents', hooks={}, clients=[], skills=[], kinds=deep(CLIENT_KINDS), here=dict.fromkeys(AGENTS, False))

    async def tell_models(self):
        await self.tell_consoles(t='shelf', items=[])

    async def from_console(self, m):
        kind = m['t']
        if kind in ('phones', 'quota', 'agent_models'):
            return dict(t=kind, items=[])
        if kind == 'rights':
            return dict(t='rights', phone=[], mac=[])
        restricted = {'brain', 'agent', 'agent_command', 'agent_folder', 'projects', 'board_opencode', 'stt', 'voice', 'model'}
        if kind == 'set' and isinstance(m['values'], dict) and restricted.isdisjoint(m['values']):
            return await super().from_console(m)
        if kind in ('stand', 'lie', 'look', 'react', 'page', 'beep', 'say', 'forget', 'screen_test', 'onboard',
                    'memory', 'memory_put', 'memory_drop', 'memory_clear', 'directions_clear', 'face_save', 'face_drop',
                    'face_read', 'nearby', 'agents', 'usage', 'plugins', 'board_clear'):
            return await super().from_console(m)
        raise ValueError(tr('체험 모드에서는 이 기능을 사용할 수 없어요.'))


def build(brain, phone=True):
    app = web.Application(middlewares=[local_only])
    app.add_routes([web.get('/', page), web.get('/console', brain.console_socket), web.get('/api/health', brain.health),
                    web.get('/api/words', words), web.get('/api/state', brain.api), web.static('/web', HERE/'web')])
    if not brain.demo:
        app.add_routes([web.get('/observer', brain.observer_socket), web.get('/phone', brain.phone_socket), web.get('/app.apk', brain.app_file),
                        web.get('/face/{id}', brain.face_file), web.post('/api/{do}', brain.api), web.get('/auth/oidc/start', brain.oidc_start),
                        web.get(CALLBACK, brain.oidc_back), web.post('/mcp', brain.gate.handle), web.post('/hook/{agent}', brain.hook),
                        web.get('/plugin/{id}/{file:.+}', brain.plugin_file)])
    background = []

    async def start(app):
        brain.thread = threading.Thread(target=brain.body.run, daemon=True)
        brain.thread.start()
        background.append(asyncio.create_task(brain.report()))
        if brain.demo:
            background.append(asyncio.create_task(brain.simulate_phone()))
            return
        jobs = [brain.watch_joints(), brain.watch_arm(), brain.watch_quota(), brain.watch_models(), brain.tasks.watch(), brain.company(), brain.watch_board(), brain.keep_agent(), follow_opencode(brain.board, opencode, lambda: brain.settings.board and brain.settings.board_opencode)] + ([keep_phone(brain), brain.sky()] if phone else [])
        background.extend(asyncio.create_task(j) for j in jobs)
        background.append(asyncio.create_task(brain.space_clocks()))
        brain.spawn(brain.plugins.begin())
        if brain.settings.air:
            try:
                await brain.air.set(True)
            except (OSError, ValueError) as e:
                await brain.note('오류', tr('무선 연결을 열지 못했어요: {0}', e)[:200])
        if phone:
            brain.warm_ears()
            brain.mouth.warm()
            if brain.agents.on:
                brain.spawn(brain.warm_agent())

    async def stop(app):
        await asyncio.to_thread(brain.body.shutdown)
        await brain.save_directions()
        for name in list(brain.shelf.jobs):
            brain.shelf.halt(name)
        await brain.agents.close()
        await brain.plugins.close()
        await brain.air.set(False)
        if brain.cal.step in ('center', 'range'):
            await asyncio.to_thread(brain.cal.cancel)
        for job in background:
            job.cancel()
        await asyncio.gather(*background, return_exceptions=True)
        for ws in [brain.phone, brain.observer, *brain.consoles]:
            if ws and not ws.closed:
                await ws.close()

    app.on_startup.append(start)
    app.on_shutdown.append(stop)
    return app


async def serve(brain, phone=True):
    """끄라는 신호가 여러 번 와도 팔을 다 눕힌 뒤에 끝낸다."""
    done, loop = asyncio.Event(), asyncio.get_running_loop()
    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        loop.add_signal_handler(s, done.set)
    runner = web.AppRunner(build(brain, phone))
    await runner.setup()
    try:
        await web.TCPSite(runner, '127.0.0.1', PORT).start()
        print(tr('콘솔: http://127.0.0.1:{0}  끄기: Ctrl+C', PORT), flush=True)
        await done.wait()
        print(tr('팔을 눕히고 끌게요'), flush=True)
    finally:
        await runner.cleanup()
    print(tr('껐어요'), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--fake', action='store_true', help=tr('팔 없이 가짜 모터로 띄운다'))
    parser.add_argument('--no-phone', action='store_true', help=tr('폰을 연결하지 않는다'))
    args = parser.parse_args()
    if args.fake and args.no_phone:
        use('en')
        with tempfile.TemporaryDirectory(prefix='maju-demo-') as folder:
            print(tr('가짜 모터'), flush=True)
            asyncio.run(serve(Demo(Path(folder)), False))
        return
    settings, auth, failure = load(), Auth(), None
    use(settings.language)
    try:
        motors = FakeMotors() if args.fake else Motors(board=settings.arm_board)
    except (ConnectionError, OSError, RuntimeError, ValueError) as e:
        motors, failure = None, e
    if args.fake:
        settings.signs_checked = True
    brain = Brain(motors, settings, private('token', lambda: secrets.token_hex(16)),
                  save if not args.fake or os.environ.get('MAJU_DATA') else lambda s: None, auth, FakeMotors if args.fake else lambda: Motors(board=settings.arm_board),
                  Calibrator(FakeRaw, DATA/'fake-calibration.json') if args.fake else Calibrator(lambda: Motors(False, settings.arm_board), CALIBRATION), Links())
    if failure:
        brain.arm_error(failure)
    print(tr('가짜 모터') if args.fake else tr('실제 팔') if motors else tr('팔 없음: {0}', brain.body.note), flush=True)
    asyncio.run(serve(brain, not args.no_phone))


if __name__ == '__main__':
    main()
