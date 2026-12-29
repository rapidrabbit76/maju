import asyncio
import base64
import hashlib
import json
from urllib.parse import parse_qs, urlparse

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import pytest

from maju import server
from maju.auth import CALLBACK, Auth
from maju.calibrate import Calibrator
from maju.motors import NAMES, FakeMotors
from maju.server import Brain, build
from maju.settings import Settings

ORIGIN = {'Origin': 'http://127.0.0.1:8420'}
ME = dict(user='tester', password='correct horse')


class Now:
    def __init__(self):
        self.t = 1000.

    def __call__(self):
        return self.t


@pytest.fixture
async def home(tmp_path):
    brain = Brain(FakeMotors(), Settings(signs_checked=True), 'secret', lambda s: None, Auth(tmp_path))
    client = TestClient(TestServer(build(brain, phone=False)))
    await client.start_server()
    yield brain, client, tmp_path
    brain.body.state = 'resting'
    await client.close()


async def post(client, do, value=None, **headers):
    return await client.post(f'/api/{do}', json=value or {}, headers=ORIGIN | headers)


async def test_open_until_an_account_exists_then_login_is_needed(home):
    brain, client, folder = home
    ws = await client.ws_connect('/console', headers=ORIGIN)
    assert (await post(client, 'create', dict(user='a', password='short'))).status == 400
    assert (await post(client, 'create', ME)).status == 200
    assert (await asyncio.wait_for(anext(iter_closed(ws)), 3))
    await (await client.ws_connect('/console', headers=ORIGIN)).close()
    assert (await post(client, 'create', ME)).status == 400
    client.session.cookie_jar.clear()
    for path in ('/console',):
        with pytest.raises(Exception):
            await client.ws_connect(path, headers=ORIGIN)
    seen = await (await client.get('/api/state')).json()
    assert seen['account'] and not seen['signed'] and 'user' not in seen and 'issuer' not in seen['oidc']
    assert (await post(client, 'login', ME | dict(password='nope nope'))).status == 400
    assert (await post(client, 'login', ME)).status == 200
    assert (await (await client.get('/api/state')).json())['user'] == ME['user']
    text = (folder/'account.json').read_text()+(folder/'sessions.json').read_text()
    token = next(c.value for c in client.session.cookie_jar if c.key == 'maju_session')
    assert 'correct horse' not in text and token not in text and (folder/'account.json').stat().st_mode & 0o77 == 0


async def iter_closed(ws):
    while not ws.closed:
        await ws.receive()
    yield True


async def test_other_sites_cannot_reach_it(home):
    _, client, _ = home
    assert (await client.get('/', headers={'Host': 'evil.example:8420'})).status == 403
    assert (await client.post('/api/create', json=ME, headers={'Origin': 'https://evil.example'})).status == 403
    assert (await client.post('/api/create', data=json.dumps(ME), headers=ORIGIN | {'Content-Type': 'text/plain'})).status == 403
    assert (await post(client, 'oidc', dict(enabled=False, issuer='', client_id=''))).status == 401


async def test_guessing_gets_locked_and_password_change_signs_others_out():
    now = Now()
    auth = Auth(None, now)
    old = await auth.create(**ME)
    for _ in range(5):
        with pytest.raises(ValueError):
            await auth.login(ME['user'], 'wrong wrong')
    with pytest.raises(ValueError, match='뒤에'):
        await auth.login(**ME)
    now.t += 31
    new = await auth.change('correct horse', 'another pass')
    assert auth.valid(new) and not auth.valid(old)
    now.t += 31*86400
    assert not auth.valid(new)


@pytest.fixture
async def keycloak():
    state = dict(sub='u1', change={}, forms=[])

    async def about(request):
        base = state['base']
        return web.json_response(dict(issuer=base, authorization_endpoint=base+'/auth', token_endpoint=base+'/token'))

    async def token(request):
        form = await request.post()
        state['forms'].append(dict(form))
        claims = dict(iss=state['base'], aud='maju', sub=state['sub'], exp=9e9, nonce=state['nonce'], email='me@example.com') | state['change']
        body = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b'=').decode()
        return web.json_response(dict(id_token=f'x.{body}.y'))
    app = web.Application()
    app.add_routes([web.get('/.well-known/openid-configuration', about), web.post('/token', token)])
    async with TestServer(app) as s:
        state['base'] = str(s.make_url('')).rstrip('/')
        yield state


async def ask(client, idp, link=False):
    r = await client.get('/auth/oidc/start'+('?link=1' if link else ''), allow_redirects=False)
    q = {k: v[0] for k, v in parse_qs(urlparse(r.headers['Location']).query).items()}
    idp['nonce'] = q.get('nonce', '')
    return q


async def back(client, q, **change):
    r = await client.get(CALLBACK, params=dict(code='c', state=q['state']) | change, allow_redirects=False)
    return r.headers['Location']


async def test_only_the_linked_person_gets_in_by_oidc(home, keycloak):
    brain, client, _ = home
    await post(client, 'create', ME)
    assert (await post(client, 'oidc', dict(enabled=True, issuer='http://evil.example', client_id='maju'))).status == 400
    assert (await post(client, 'oidc', dict(enabled=True, issuer=keycloak['base'], client_id='maju', secret='s3'))).status == 200
    q = await ask(client, keycloak, link=True)
    assert q['code_challenge_method'] == 'S256' and q['redirect_uri'].endswith(CALLBACK)
    assert await back(client, q) == '/'
    sent = keycloak['forms'][0]
    proof = base64.urlsafe_b64encode(hashlib.sha256(sent['code_verifier'].encode()).digest()).rstrip(b'=').decode()
    assert proof == q['code_challenge'] and sent['client_secret'] == 's3'
    seen = await (await client.get('/api/state')).json()
    assert seen['oidc']['people'] == ['me@example.com'] and seen['oidc']['secret'] is True and 's3' not in json.dumps(seen)
    await post(client, 'logout')
    assert not (await (await client.get('/api/state')).json())['signed']
    assert await back(client, await ask(client, keycloak)) == '/'
    assert (await (await client.get('/api/state')).json())['signed']
    client.session.cookie_jar.clear()
    keycloak['sub'] = 'stranger'
    assert 'error' in await back(client, await ask(client, keycloak))
    keycloak['sub'] = 'u1'
    for change in (dict(nonce='x'), dict(aud='other'), dict(iss='https://else'), dict(exp=5)):
        keycloak['change'] = change
        assert 'error' in await back(client, await ask(client, keycloak)), change
    keycloak['change'] = {}
    q = await ask(client, keycloak)
    assert 'error' in await back(client, q, state='forged')
    client.session.cookie_jar.clear()
    assert 'error' in await back(client, q)
    assert not (await (await client.get('/api/state')).json())['signed']


async def test_switching_issuer_invalidates_pending_link(home, keycloak):
    _, client, _ = home
    await post(client, 'create', ME)
    await post(client, 'oidc', dict(enabled=True, issuer=keycloak['base'], client_id='one'))
    q = await ask(client, keycloak, link=True)
    await post(client, 'oidc', dict(enabled=True, issuer='https://new.example', client_id='two', secret='new'))
    assert 'error' in await back(client, q)
    assert keycloak['forms'] == []


class Hand:
    """손으로 움직이는 모터. 가운데를 정하기 전에는 예전 값이 들어 있다."""

    def __init__(self, box):
        self.box, self.pos = box, dict.fromkeys(NAMES, 1500)
        box['open'] = self

    def disable(self):
        self.box['on'] = False

    def raw(self):
        return dict(self.pos)

    def set_center(self):
        self.pos = dict.fromkeys(NAMES, 2047)
        for c in self.box['cal'].values():
            c.update(homing_offset=-547, range_min=0, range_max=4095)
        return dict.fromkeys(NAMES, -547)

    def read_calibration(self):
        return {n: dict(c) for n, c in self.box['cal'].items()}

    def write_calibration(self, values):
        self.box['cal'] = {n: dict(c) for n, c in values.items()}

    def close(self):
        self.box['closed'] = True


def kit(tmp_path):
    old = {n: dict(id=i, drive_mode=0, homing_offset=10, range_min=800, range_max=3300) for i, n in enumerate(NAMES, 1)}
    box = dict(cal={n: dict(c) for n, c in old.items()})
    path = tmp_path/'arm.json'
    path.write_text(json.dumps(old))
    return Calibrator(lambda: Hand(box), path), box, old, path


def move(cal, box, name, low, high):
    for v in (low, high, 2047):
        box['open'].pos[name] = v
        cal.look()


def test_calibration_measures_ranges_and_keeps_a_backup(tmp_path):
    cal, box, old, path = kit(tmp_path)
    cal.begin()
    cal.center()
    move(cal, box, 'shoulder_pan', 700, 1900)
    with pytest.raises(ValueError, match='1번'):
        cal.finish()
    assert json.loads(path.read_text()) == old
    for n in ('shoulder_pan', 'shoulder_lift', 'elbow_flex', 'wrist_flex'):
        move(cal, box, n, 750, 3250)
    cal.finish()
    new = json.loads(path.read_text())
    assert new == box['cal'] and (new['elbow_flex']['range_min'], new['elbow_flex']['range_max']) == (750, 3250)
    assert (new['wrist_roll']['range_min']+new['wrist_roll']['range_max'])/2 == 2047 and new['gripper']['range_min'] == 2047
    assert json.loads(next(tmp_path.glob('arm.*.bak')).read_text()) == old and box['closed'] and cal.step == 'done'


def test_cancel_puts_the_old_values_back(tmp_path):
    cal, box, old, path = kit(tmp_path)
    cal.begin()
    cal.center()
    assert box['cal'] != old
    cal.cancel()
    assert box['cal'] == old and json.loads(path.read_text()) == old and cal.step == 'idle'
    box['cal']['gripper']['range_min'] = 1
    cal.restore()
    assert box['cal'] == old


async def test_arm_is_let_go_while_calibrating_and_comes_back(home, tmp_path):
    brain, client, _ = home
    brain.cal, box, old, _ = kit(tmp_path)
    ws = await client.ws_connect('/console', headers=ORIGIN)
    brain.body.state = 'standing'
    with pytest.raises(ValueError, match='눕혀'):
        await brain.fit('cal', 'begin')
    brain.body.state = 'resting'
    await ws.send_json(dict(t='cal', do='begin'))
    for _ in range(100):
        await asyncio.sleep(.02)
        if brain.cal.step == 'center':
            break
    assert brain.body.motors is None and brain.body.snapshot()['state'] == 'absent'
    with pytest.raises(ValueError):
        brain.body.stand()
    await brain.fit('cal', 'cancel')
    assert brain.body.motors is not None and brain.body.state == 'resting' and box['cal'] == old


async def test_server_lives_without_an_arm():
    def none():
        raise ConnectionError('팔을 찾지 못했어요')
    brain = Brain(None, Settings(), 'secret', lambda s: None, arm=none)
    async with TestClient(TestServer(build(brain, phone=False))) as client:
        assert (await client.get('/')).status == 200
        await brain.fit('arm', 'connect')
        arm = brain.setup()['arm']
        assert (arm['state'], arm['note'], arm['differs']) == ('absent', '팔을 찾지 못했어요', False)


async def test_pairing_needs_the_person_to_confirm(home, monkeypatch):
    brain, client, _ = home

    async def phones():
        return [dict(serial='b1', model='Redmi', ready=True, app=True), dict(serial='b2', model='X', ready=False, app=False)]

    async def launch(serial, token):
        pass
    monkeypatch.setattr(server, 'phones', phones)
    monkeypatch.setattr(server, 'launch', launch)
    with pytest.raises(ValueError):
        await brain.pair('pair', 'b2', False)
    await brain.pair('pair', 'b1', False)
    phone = await client.ws_connect('/phone', headers={'X-Maju': 'secret'})
    while (m := json.loads((await asyncio.wait_for(phone.receive(), 3)).data))['t'] != 'card':
        pass
    assert m['value'] == brain.pairing['code'] and brain.settings.phone_serial == ''
    await brain.pair('paired', '', True)
    assert brain.settings.phone_serial == 'b1' and brain.pairing is None
