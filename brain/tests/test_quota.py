import asyncio
import time

from aiohttp import web
from aiohttp.test_utils import TestServer
import pytest

from maju import quota
from maju.body import RATE
from maju.motors import FakeMotors
from test_body import World
from test_server import robot, until  # noqa: F401

SOON = str(int(time.time())+3600)


def test_reads_what_the_proxy_remembers():
    claude = {'Anthropic-Ratelimit-Unified-5h-Utilization': '0.42', 'Anthropic-Ratelimit-Unified-5h-Reset': SOON, 'Anthropic-Ratelimit-Unified-7d-Utilization': '0.9'}
    assert [(w['name'], w['left']) for w in quota.signals('claude', claude)] == [('5시간', 58), ('일주일', 10)]
    codex = {'X-Codex-Primary-Used-Percent': '16', 'X-Codex-Primary-Window-Minutes': '10080', 'X-Codex-Primary-Reset-At': '1000'}
    assert [(w['name'], w['left']) for w in quota.signals('codex', codex)] == [('일주일', 100)]
    assert quota.signals('claude', {'Anthropic-Ratelimit-Unified-5h-Utilization': '?'}) == [] and quota.signals('gemini', claude) == []
    assert quota.hide('someone@example.com') == 'so…@example.com'
    both = dict(accounts=[dict(windows=[dict(left=5), dict(left=90)]), dict(windows=[dict(left=60), dict(left=40)]), dict(windows=[])])
    assert quota.least(both)['left_percent'] == 40 and quota.least(dict(note='x'))['left_percent'] is None


async def test_a_wrong_management_key_is_asked_only_once(robot, monkeypatch, tmp_path):  # noqa: F811
    brain, _ = robot
    asked, kept = [], ['wrong']

    async def files(request):
        asked.append(request.headers['X-Management-Key'])
        if asked[-1] != 'right':
            return web.json_response({}, status=401)
        return web.json_response(dict(files=[dict(provider='claude', email='someone@example.com', quota=dict(observed_at='2026', signals={'anthropic-ratelimit-unified-5h-utilization': '0.25'})),
                                             dict(provider='claude', email='off@example.com', disabled=True), dict(provider='codex', email='other@example.com')]))
    monkeypatch.setattr('maju.server.private', lambda name, make=None: kept[0])
    app = web.Application()
    app.add_routes([web.get('/v8/management/credentials', files)])
    async with TestServer(app) as server:
        brain.settings.model = 'claude-sonnet'
        brain.mind.links.data['links']['cliproxy'] = dict(kind='anthropic', url=str(server.make_url('')).rstrip('/'), key='x')
        assert (await brain.quota_mind())['need'] == 'management' and not asked
        monkeypatch.setattr('maju.server.local_proxy', lambda link: True)
        for _ in range(3):
            assert (await brain.quota_mind())['need'] == 'management'
        assert asked == ['wrong']
        kept[0] = 'right'
        got = await brain.quota_mind()
        assert [(a['name'], a['windows'][0]['left']) for a in got['accounts']] == [('so…@example.com', 75)]


async def test_proxy_management_key_is_not_sent_on_redirect():
    received = []

    async def redirect(request):
        raise web.HTTPFound('/other')

    async def other(request):
        received.append(request.headers.get('X-Management-Key'))
        return web.json_response(dict(files=[]))

    app = web.Application()
    app.add_routes([web.get('/v8/management/credentials', redirect), web.get('/other', other)])
    async with TestServer(app) as server:
        link = dict(name='cliproxy', url=str(server.make_url('/')))
        with pytest.raises(quota.Locked):
            await quota.llm(link, 'example')
    assert not received


async def test_shows_credits_left_and_who_used_them():
    async def plan(request):
        return web.json_response(dict(tier='starter', character_count=552, character_limit=37411, next_character_count_reset_unix=int(SOON)))

    async def stats(request):
        return web.json_response(dict(time=[1, 2], usage=dict(scribe_v2=[5, 20], eleven_v4_turbo=[400, 19], eleven_v3=[0, 0])))
    app = web.Application()
    app.add_routes([web.get('/v1/user/subscription', plan), web.get('/v1/usage/character-stats', stats)])
    async with TestServer(app) as server:
        got = await quota.elevenlabs(str(server.make_url('')).rstrip('/'), 'k')
    assert got['left'] == 36859 and got['windows'][0]['left'] == 99 and list(got['models'].items()) == [('eleven_v4_turbo', 419), ('scribe_v2', 25)]


@pytest.fixture
def plugged(monkeypatch):
    found = [dict(key='a', port='/dev/a')]
    monkeypatch.setattr('maju.server.boards', lambda: list(found))
    real = asyncio.sleep
    monkeypatch.setattr('maju.server.asyncio.sleep', lambda s: real(min(s, .02)))
    return found


async def test_motors_come_back_by_themselves(robot, plugged):  # noqa: F811
    brain, _ = robot
    first, port = brain.body.motors, plugged[:]
    plugged.clear()
    first.broken = True
    await until(lambda: brain.body.lost)
    assert brain.body.state == 'fault' and '다시 꽂으면' in brain.body.note
    brain.arm = lambda: FakeMotors()
    await asyncio.sleep(.2)
    assert brain.body.motors is first
    plugged += port
    await until(lambda: brain.body.motors is not first and brain.body.state == 'resting')
    assert not brain.body.lost and brain.body.note == ''


async def test_a_different_arm_is_left_for_a_person(robot, plugged):  # noqa: F811
    from maju.motors import NeedsCalibration
    brain, _ = robot
    tried = []

    def arm():
        tried.append(1)
        raise NeedsCalibration('값이 달라요')
    brain.arm = arm
    brain.body.motors.broken = True
    await until(lambda: brain.differs)
    await asyncio.sleep(.3)
    assert len(tried) == 1
    brain.body.motors = FakeMotors()


def test_an_arm_still_holding_itself_up_is_lowered_from_where_it_is():
    w = World().standing()
    w.person = 30
    w.run(4)
    w.motors.broken = True
    w.run(1)
    assert w.body.lost and w.motors.on
    w.body.detach()
    assert w.motors.on
    w.motors.broken = False
    begin = len(w.trace)
    before = dict(w.motors.pos)
    w.body.attach(w.motors, w.motors.rescue())
    assert w.body.state == 'lowering'
    w.run(.1)
    assert all(abs(w.motors.pos[n]-before[n]) < 3 for n in before)
    w.run(16)
    path = w.trace[begin:]
    assert w.body.state == 'resting' and not w.motors.on and max(abs(a-b) for a, b in zip(path, path[1:]))*RATE < 60
