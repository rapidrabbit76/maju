"""AI와 목소리가 얼마나 남았는지 물어본다. 묻는 것만으로는 사용량이 줄지 않는다."""
import re
import time
from urllib.parse import urlparse

import aiohttp

from .i18n import tr

HOURS = {300: '5시간', 10080: '일주일'}


class Locked(Exception):
    """관리 키가 없거나 맞지 않는다."""


def span(minutes):
    if minutes in HOURS:
        return tr(HOURS[minutes])
    return tr('{0}일', round(minutes/1440)) if minutes >= 1440 else tr('{0}시간', round(minutes/60))


def window(minutes, used, reset=None):
    """used는 쓴 비율(0~100). 되돌아올 시각이 지났으면 다시 찬 것이다."""
    reset = int(float(reset)) if reset else None
    left = 100 if reset and reset < time.time() else min(max(100-float(used), 0), 100)
    return dict(name=span(int(minutes)), left=round(left), reset=reset)


def hide(name):
    """메일 주소는 앞 두 글자와 도메인만 보인다."""
    return re.sub(r'([^@\s]{2})[^@\s]*(@\S+)', r'\1…\2', name)


def signals(provider, given):
    """CLIProxy가 마지막 대답에서 적어 둔 헤더를 창별로 읽는다."""
    s, out = {k.lower(): v for k, v in (given or {}).items()}, []
    try:
        if provider == 'claude':
            for key, minutes in (('5h', 300), ('7d', 10080)):
                used = s.get(f'anthropic-ratelimit-unified-{key}-utilization')
                if used is not None:
                    out.append(window(minutes, float(used)*100, s.get(f'anthropic-ratelimit-unified-{key}-reset')))
        elif provider == 'codex':
            for key in ('primary', 'secondary'):
                used, minutes = s.get(f'x-codex-{key}-used-percent'), s.get(f'x-codex-{key}-window-minutes')
                if used is not None and float(minutes or 0):
                    out.append(window(float(minutes), used, s.get(f'x-codex-{key}-reset-at')))
    except ValueError:
        return []
    return out


async def cliproxy(http, link, key):
    """이 Mac의 CLIProxy에 연결된 계정마다 하나씩."""
    if not key:
        raise Locked(tr('CLIProxy 관리 키를 넣으면 계정별로 남은 양을 볼 수 있어요'))
    u = urlparse(link['url'])
    for path in ('/v8/management/credentials', '/v0/management/auth-files'):
        async with http.get(f'{u.scheme}://{u.netloc}{path}', headers={'X-Management-Key': key}, allow_redirects=False) as r:
            if r.status in (401, 403):
                raise Locked(tr('CLIProxy 관리 키가 맞지 않아요'))
            if r.status == 200:
                files = (await r.json())['files']
                break
    else:
        raise Locked(tr('CLIProxy에 관리 기능이 꺼져 있어요'))
    out = []
    for f in files:
        kind = (f.get('provider') or '').lower()
        if f.get('disabled') or kind not in ('claude', 'codex'):
            continue
        q = f.get('quota') or {}
        out.append(dict(kind=kind, name=hide(str(f.get('email') or f.get('label') or f.get('name') or '')), windows=signals(kind, q.get('signals')), at=q.get('observed_at') or ''))
    return sorted(out, key=lambda x: x['at'], reverse=True)


async def openrouter(http, link):
    head = {'Authorization': f'Bearer {link["key"]}'}
    async with http.get(link['url']+'/credits', headers=head) as r:
        if r.status == 200:
            d = (await r.json())['data']
            return dict(money=round(d['total_credits']-d['total_usage'], 2))
    async with http.get(link['url']+'/key', headers=head) as r:
        r.raise_for_status()
        d = (await r.json())['data']
    if d.get('limit') and d.get('limit_remaining') is not None:
        return dict(money=round(d['limit_remaining'], 2), windows=[dict(name=tr('키 한도'), left=round(100*d['limit_remaining']/d['limit']), reset=None)])
    return dict(spent=round(d.get('usage_monthly') or 0, 2))


def codex(got):
    """codex app-server가 알려준 한도."""
    r = got.get('rateLimits') or {}
    return [window(w['windowDurationMins'], w['usedPercent'], w.get('resetsAt')) for w in (r.get('primary'), r.get('secondary')) if w and w.get('windowDurationMins')]


async def elevenlabs(base, key):
    """(남은 크레딧, 최근 30일 동안 모델마다 쓴 크레딧)."""
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10), headers={'xi-api-key': key}) as http:
        async with http.get(f'{base}/v1/user/subscription') as r:
            if r.status in (401, 403):
                raise Locked(tr('API 키에 사용량을 볼 권한이 없어요. ElevenLabs의 API 키 설정에서 User를 Read로 바꿔 주세요'))
            r.raise_for_status()
            d = await r.json()
        now, models = int(time.time()*1000), {}
        async with http.get(f'{base}/v1/usage/character-stats', params=dict(
                start_unix=now-30*86400000, end_unix=now, breakdown_type='model', metric='credits')) as r:
            if r.status == 200:
                models = {k: round(sum(v)) for k, v in (await r.json())['usage'].items() if sum(v)}
    used, limit = d['character_count'], d['character_limit']
    return dict(left=max(limit-used, 0), limit=limit, tier=d.get('tier') or '', models=dict(sorted(models.items(), key=lambda x: -x[1])),
                windows=[dict(name=tr('한 달'), left=round(100*max(limit-used, 0)/max(limit, 1)), reset=d.get('next_character_count_reset_unix'))])


def least(q):
    """한눈에 볼 숫자 하나. 계정이 여럿이면 가장 넉넉한 계정에서 먼저 바닥날 창을 고른다."""
    groups = [a['windows'] for a in q.get('accounts', [])] or [q.get('windows') or []]
    lows = [min(w['left'] for w in g) for g in groups if g]
    return q | dict(left_percent=max(lows) if lows else None)


async def spent(base, key, unit):
    """ElevenLabs에서 언제 어느 모델이 크레딧을 썼는지. (시각, 모델, 크레딧)의 목록."""
    back, step = dict(minute=(3600, 60), hour=(86400, 3600), day=(30*86400, 3600))[unit]
    now = int(time.time()*1000)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8), headers={'xi-api-key': key}) as http:
        async with http.get(f'{base}/v1/usage/character-stats', params=dict(
                start_unix=now-back*1000, end_unix=now, breakdown_type='model', metric='credits', aggregation_bucket_size=step)) as r:
            r.raise_for_status()
            d = await r.json()
    return [(t/1000, model, round(n)) for model, row in d['usage'].items() for t, n in zip(d['time'], row) if n]


async def llm(link, key='', model=''):
    """지금 연결된 AI. 알 수 없으면 까닭이나 볼 수 있는 곳을 알려준다."""
    pages = dict(anthropic='https://platform.claude.com/settings/billing', openai='https://platform.openai.com/settings/organization/billing/overview',
                 gemini='https://aistudio.google.com/usage')
    name = link['name']
    if name == 'local':
        return dict(note=tr('이 Mac에서 돌아서 줄어들지 않아요'))
    if name in pages:
        return dict(note=tr('이 서비스는 API 키로 남은 금액을 알려주지 않아요'), page=pages[name])
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as http:
        if name == 'cliproxy':
            kind = 'claude' if model.startswith('claude') else 'codex' if re.match(r'gpt|o\d|codex', model) else ''
            mine = [a for a in await cliproxy(http, link, key) if a['kind'] == kind]
            return dict(accounts=mine) if mine else dict(note=tr('이 모델이 쓰는 계정은 남은 양을 알려주지 않아요'))
        if name == 'openrouter' and link['key']:
            return await openrouter(http, link)
    return dict(note=tr('이 서비스에서는 남은 양을 알 수 없어요'))
