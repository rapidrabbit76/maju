"""콘솔 로그인. 비밀번호 계정 하나와, 그 계정에 연결해 둔 OIDC 사용자만 받는다."""
import asyncio
import base64
import hashlib
import hmac
import json
import secrets
import time
from urllib.parse import urlencode, urlparse

import aiohttp

from .i18n import tr
from .settings import DATA
from .storage import read_private, write_private

KEEP = 30*86400
CALLBACK = '/auth/oidc/callback'


def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=2**26).hex()


def _mark(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _safe(url):
    u = urlparse(url)
    return u.scheme == 'https' and bool(u.hostname) or u.scheme == 'http' and u.hostname in ('127.0.0.1', 'localhost')


class Auth:
    def __init__(self, folder=DATA, clock=time.time):
        self.folder, self.clock = folder, clock
        self.data = self._load('account.json')
        self.sessions = self._load('sessions.json') if self.exists else {}
        self.creating = asyncio.Lock()
        self.waiting, self.misses, self.locked = {}, 0, 0

    def _load(self, name):
        """folder가 None이면 파일을 쓰지 않는다."""
        if self.folder is None:
            return {}
        try:
            data = json.loads(read_private(self.folder/name))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            if name == 'account.json':
                raise
            return {}
        if name == 'account.json' and (not isinstance(data, dict) or not data.get('hash')):
            raise ValueError(name)
        return data if isinstance(data, dict) else {}

    def _save(self, name, value):
        if self.folder is None:
            return
        write_private(self.folder/name, json.dumps(value, ensure_ascii=False))

    @property
    def exists(self):
        return bool(self.data.get('hash'))

    @property
    def oidc(self):
        return dict(enabled=False, issuer='', client_id='', secret='', people=[]) | self.data.get('oidc', {})

    def state(self, signed):
        o = self.oidc
        seen = dict(account=self.exists, signed=signed, oidc=dict(enabled=o['enabled'] and bool(o['people'])))
        if signed or not self.exists:
            seen |= dict(user=self.data.get('user', ''), oidc=dict(
                enabled=o['enabled'], issuer=o['issuer'], client_id=o['client_id'], secret=bool(o['secret']),
                people=[p['name'] for p in o['people']]))
        return seen

    # 비밀번호

    async def _set(self, user, password):
        if not 1 <= len(user.strip()) <= 40:
            raise ValueError(tr('아이디를 적어 주세요'))
        if len(password) < 8:
            raise ValueError(tr('비밀번호는 8자 이상이어야 해요'))
        salt = secrets.token_hex(16)
        found = await asyncio.to_thread(_hash, password, salt)
        self.data |= dict(user=user.strip(), salt=salt, hash=found)
        self._save('account.json', self.data)

    async def create(self, user, password):
        async with self.creating:
            if self.exists:
                raise ValueError(tr('이미 계정이 있어요'))
            await self._set(user, password)
            return self.open()

    async def check(self, user, password):
        if self.clock() < self.locked:
            raise ValueError(tr('{0}초 뒤에 다시 해 주세요', round(self.locked-self.clock())+1))
        good = self.exists and hmac.compare_digest(
            await asyncio.to_thread(_hash, password, self.data['salt']), self.data['hash']) and hmac.compare_digest(
            user.strip().encode(), self.data['user'].encode())
        if not good:
            self.misses += 1
            if self.misses >= 5:
                self.locked = self.clock()+min(30*2**(self.misses-5), 900)
            raise ValueError(tr('아이디나 비밀번호가 달라요'))
        self.misses = 0

    async def login(self, user, password):
        await self.check(user, password)
        return self.open()

    async def change(self, old, new):
        await self.check(self.data.get('user', ''), old)
        await self._set(self.data['user'], new)
        self.sessions = {}
        return self.open()

    # 로그인 유지. 파일에는 토큰 대신 해시만 남긴다.

    def open(self):
        token = secrets.token_urlsafe(32)
        now = self.clock()
        self.sessions = {k: v for k, v in self.sessions.items() if v > now} | {_mark(token): now+KEEP}
        self._save('sessions.json', self.sessions)
        return token

    def valid(self, token):
        return bool(token) and self.sessions.get(_mark(token), 0) > self.clock()

    def close(self, token):
        if token and self.sessions.pop(_mark(token), None):
            self._save('sessions.json', self.sessions)

    # OIDC

    def configure(self, enabled, issuer, client_id, secret=None):
        if not self.exists:
            raise ValueError(tr('계정을 먼저 만들어 주세요'))
        issuer, client_id, o = issuer.strip().rstrip('/'), client_id.strip(), self.oidc
        if enabled and not (_safe(issuer) and client_id):
            raise ValueError(tr('https로 시작하는 발급자 주소와 클라이언트 ID가 필요해요'))
        if issuer != o['issuer']:
            o['people'] = []
            o['secret'] = ''
        self.data['oidc'] = o | dict(enabled=bool(enabled), issuer=issuer, client_id=client_id) | (
            dict(secret=secret) if secret else {})
        self.waiting.clear()
        self._save('account.json', self.data)

    def unlink(self):
        self.data['oidc'] = self.oidc | dict(people=[])
        self.waiting.clear()
        self._save('account.json', self.data)

    async def _find(self, http):
        async with http.get(self.oidc['issuer']+'/.well-known/openid-configuration') as r:
            if r.status != 200:
                raise ValueError(tr('OIDC 서버가 {0}로 답했어요', r.status))
            found = await r.json()
        if found.get('issuer', '').rstrip('/') != self.oidc['issuer']:
            raise ValueError(tr('OIDC 서버의 발급자 주소가 설정과 달라요'))
        if not all(_safe(found.get(k, '')) for k in ('authorization_endpoint', 'token_endpoint')):
            raise ValueError(tr('OIDC 서버 주소가 안전하지 않아요'))
        return found

    async def begin(self, base, link):
        """(보낼 주소, 이 브라우저에 남길 값)"""
        o = self.oidc
        if not o['enabled'] or not link and not o['people']:
            raise ValueError(tr('OIDC 로그인이 준비되지 않았어요'))
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as http:
            found = await self._find(http)
        if o != self.oidc:
            raise ValueError(tr('시간이 지났어요. 다시 해 주세요'))
        state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
        now = self.clock()
        self.waiting = {k: v for k, v in self.waiting.items() if v['until'] > now}
        self.waiting[state] = dict(nonce=nonce, verifier=verifier, link=link, until=now+600, base=base, token=found['token_endpoint'])
        proof = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        return found['authorization_endpoint']+'?'+urlencode(dict(
            response_type='code', client_id=self.oidc['client_id'], redirect_uri=base+CALLBACK, scope='openid profile email',
            state=state, nonce=nonce, code_challenge=proof, code_challenge_method='S256')), state

    async def finish(self, code, state, kept, signed):
        """돌아온 사람이 맞으면 새 로그인 토큰. 연결 중이면 그 사람을 허용 목록에 넣는다."""
        if not state or not kept or not hmac.compare_digest(state, kept):
            raise ValueError(tr('로그인을 시작한 브라우저가 아니에요. 다시 해 주세요'))
        asked = self.waiting.pop(state, None)
        if not asked or asked['until'] < self.clock():
            raise ValueError(tr('시간이 지났어요. 다시 해 주세요'))
        if asked['link'] and not signed:
            raise ValueError(tr('연결하려면 먼저 비밀번호로 로그인해 주세요'))
        o = self.oidc
        form = dict(grant_type='authorization_code', code=code, redirect_uri=asked['base']+CALLBACK, client_id=o['client_id'],
                    code_verifier=asked['verifier'])
        if o['secret']:
            form['client_secret'] = o['secret']
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as http:
            async with http.post(asked['token'], data=form, allow_redirects=False) as r:
                if r.status != 200:
                    raise ValueError(tr('OIDC 서버가 로그인을 받아주지 않았어요({0})', r.status))
                claims = self._read((await r.json()).get('id_token', ''))
        # 토큰을 TLS로 발급자에게서 바로 받았으므로 서명 대신 그 연결을 믿는다(OIDC Core 3.1.3.7의 6번).
        seen = claims.get('aud')
        seen = seen if isinstance(seen, list) else [seen]
        if (o != self.oidc or claims.get('iss', '').rstrip('/') != o['issuer'] or o['client_id'] not in seen or claims.get('exp', 0) < self.clock()-30
                or len(seen) > 1 and claims.get('azp') != o['client_id']
                or not hmac.compare_digest(str(claims.get('nonce', '')), asked['nonce']) or not claims.get('sub')):
            raise ValueError(tr('OIDC 로그인 정보가 맞지 않아요'))
        if asked['link']:
            name = str(claims.get('email') or claims.get('preferred_username') or claims.get('name') or tr('연결된 사용자'))[:80]
            self.data['oidc'] = o | dict(people=[p for p in o['people'] if p['sub'] != claims['sub']]+[dict(sub=claims['sub'], name=name)])
            self._save('account.json', self.data)
        elif claims['sub'] not in [p['sub'] for p in o['people']]:
            raise ValueError(tr('이 콘솔에 연결되지 않은 사용자예요'))
        return self.open()

    def _read(self, token):
        try:
            body = token.split('.')[1]
            return json.loads(base64.urlsafe_b64decode(body+'='*(-len(body) % 4)))
        except (IndexError, ValueError):
            raise ValueError(tr('OIDC 로그인 정보를 읽지 못했어요')) from None
