"""LLM 연결. 어디에 어떤 방식으로 물어볼지와 API 키를 맡는다."""
import shutil
import asyncio
import ipaddress
import json
import os
from pathlib import Path
import re
from urllib.parse import urlparse

import aiohttp

from .i18n import tr
from .settings import DATA
from .storage import read_private, write_private

# (이름, 말하는 방식, 주소)
PRESETS = dict(
    cliproxy=('CLIProxy (이 Mac)', 'anthropic', 'http://127.0.0.1:8317'),
    anthropic=('Anthropic', 'anthropic', 'https://api.anthropic.com'),
    openai=('OpenAI', 'openai', 'https://api.openai.com/v1'),
    gemini=('Google Gemini', 'openai', 'https://generativelanguage.googleapis.com/v1beta/openai'),
    openrouter=('OpenRouter', 'openai', 'https://openrouter.ai/api/v1'),
    local=('Ollama', 'openai', 'http://127.0.0.1:11434/v1'),
    custom=('직접 입력', 'openai', ''))
KINDS = 'anthropic', 'openai'
OTHER = re.compile(r'image|embed|tts|whisper|audio|moderation|dall-e|realtime|transcri|rerank|imagen|veo|sora|-dd-|computer-use|banana', re.I)


def proxy_key():
    if os.environ.get('CLIPROXY_API_KEY'):
        return os.environ['CLIPROXY_API_KEY']
    conf = Path('/opt/homebrew/etc/cliproxyapi.conf')
    found = re.search(r'^api-keys:\s*\n\s*-\s*["\']?([^"\'\s#]+)', conf.read_text(), re.M) if conf.exists() else None
    return found[1] if found else ''


def _home(host):
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_loopback or ip.is_private or ip in ipaddress.ip_network('100.64.0.0/10')
    except ValueError:
        return host == 'localhost' or host.endswith(('.local', '.home', '.internal'))


def clean_url(url):
    url = url.strip().rstrip('/')
    u = urlparse(url)
    if u.scheme not in ('http', 'https') or not u.hostname or u.username is not None or u.query or u.fragment:
        raise ValueError(tr('API 주소는 https://로 시작해야 해요'))
    if u.scheme == 'http' and not _home(u.hostname):
        raise ValueError(tr('밖에 있는 API는 https 주소만 쓸 수 있어요. 키가 그대로 새어 나갈 수 있어요'))
    return url


def _origin(url):
    u = urlparse(url)
    return u.scheme, u.hostname, u.port


def local_proxy(link):
    return link['name'] == 'cliproxy' and _origin(link['url']) == _origin(PRESETS['cliproxy'][2])


class Links:
    def __init__(self, folder=DATA):
        self.path = folder and Path(folder)/'llm.json'
        try:
            self.data = json.loads(read_private(self.path)) if self.path else {}
        except (OSError, ValueError):
            self.data = {}
        self.data = dict(active='cliproxy' if self.path and proxy_key() else '', links={}) | self.data

    def get(self, name=None):
        name = name or self.data['active']
        if not name:
            raise RuntimeError(tr('아직 AI를 고르지 않았어요. 콘솔의 AI 연결에서 골라 주세요'))
        _, kind, url = PRESETS[name]
        link = dict(name=name, kind=kind, url=url, key='') | self.data['links'].get(name, {})
        if self.path and not link['key'] and local_proxy(link):
            link['key'] = proxy_key()
        return link

    def draft(self, name, url='', kind='', key=''):
        """아직 저장하지 않은 연결. 키를 비우면 저장된 키를 쓰되, 다른 서버로는 보내지 않는다."""
        if name not in PRESETS:
            raise ValueError(tr('모르는 서비스예요'))
        old = self.get(name)
        url, kind = clean_url(url or old['url']), kind or old['kind']
        if kind not in KINDS:
            raise ValueError(tr('모르는 API 방식이에요'))
        same = old['url'] and _origin(old['url']) == _origin(url)
        return dict(name=name, kind=kind, url=url, key=key.strip() or (old['key'] if same else ''))

    def save(self, link):
        kept = {k: link[k] for k in ('kind', 'url', 'key')}
        if self.path and local_proxy(link) and kept['key'] == proxy_key():
            kept['key'] = ''
        self.data['links'][link['name']] = kept
        self.data['active'] = link['name']
        if self.path:
            write_private(self.path, json.dumps(self.data))

    def public(self):
        """키는 있는지만 알린다."""
        links = {n: self.get(n) for n in PRESETS}
        return dict(active=self.data['active'], items=[dict(
            name=n, title=tr(PRESETS[n][0]), kind=k['kind'], url=k['url'], key=bool(k['key'])) for n, k in links.items()])


async def nearby():
    """이 Mac에서 바로 쓸 수 있는 AI. 처음 설정할 때 추천한다."""
    async def open_(port):
        try:
            _, w = await asyncio.wait_for(asyncio.open_connection('127.0.0.1', port), 1)
            w.close()
            return True
        except (OSError, asyncio.TimeoutError):
            return False
    proxy, ollama = await asyncio.gather(open_(8317), open_(11434))
    return ([dict(kind='llm', name='cliproxy')] if proxy and proxy_key() else [])+([dict(kind='llm', name='local')] if ollama else [])+[
        dict(kind='agent', name=n) for n in ('claude', 'codex', 'opencode') if shutil.which(n)]


def headers(link):
    if link['kind'] == 'anthropic':
        return {'x-api-key': link['key'], 'anthropic-version': '2023-06-01'}
    return {'authorization': f'Bearer {link["key"]}'} if link['key'] else {}


def address(link, what):
    return link['url']+('/v1' if link['kind'] == 'anthropic' and not link['url'].endswith('/v1') else '')+what


async def refuse(r):
    """실패한 응답을 사람이 읽을 말로 바꾼다."""
    text = (await r.text())[:2000]
    try:
        found = json.loads(text)
        found = found[0] if isinstance(found, list) else found
        text = found['error']['message'] if isinstance(found.get('error'), dict) else found.get('error') or found.get('message') or text
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        pass
    why = {401: tr('API 키가 맞지 않아요'), 403: tr('이 키로는 쓸 수 없어요'), 404: tr('주소나 모델을 찾지 못했어요'), 429: tr('사용 한도에 걸렸어요')}
    raise RuntimeError(f'{why.get(r.status, tr("API 오류"))} ({r.status}): {str(text)[:180]}')


async def models(link):
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as http:
        # CLIProxy는 이 헤더가 있으면 Claude 모델만 알려준다.
        sent = {k: v for k, v in headers(link).items() if link['name'] != 'cliproxy' or k != 'anthropic-version'}
        async with http.get(address(link, '/models'), headers=sent, params=dict(limit=1000) if link['kind'] == 'anthropic' else None,
                            allow_redirects=False) as r:
            if r.status != 200:
                await refuse(r)
            found = await r.json(content_type=None)
    items = found.get('data', []) if isinstance(found, dict) else []
    return sorted({m['id'] for m in items if isinstance(m, dict) and m.get('id') and not OTHER.search(m['id'])})


# OpenAI 방식. 대화는 Anthropic 모양으로 기억하고 보낼 때만 바꾼다.

def to_openai(system, history):
    out = [dict(role='system', content=system)]
    for m in history:
        if isinstance(m['content'], str):
            out.append(dict(role=m['role'], content=m['content']))
        elif m['role'] == 'assistant':
            text = ''.join(b['text'] for b in m['content'] if b['type'] == 'text')
            calls = [dict(id=b['id'], type='function', function=dict(name=b['name'], arguments=json.dumps(b['input'], ensure_ascii=False)),
                          **b.get('extra', {})) for b in m['content'] if b['type'] == 'tool_use']
            out.append(dict(role='assistant', content=text or None) | (dict(tool_calls=calls) if calls else {}))
        else:
            seen = []
            for b in m['content']:
                parts = b['content'] if isinstance(b['content'], list) else [dict(type='text', text=b['content'])]
                out.append(dict(role='tool', tool_call_id=b['tool_use_id'], content=' '.join(p['text'] for p in parts if p['type'] == 'text')))
                seen += [dict(type='image_url', image_url=dict(url=f'data:{p["source"]["media_type"]};base64,{p["source"]["data"]}')) for p in parts if p['type'] == 'image']
            if seen:
                # 도구 결과에는 그림을 넣을 수 없어 바로 뒤에 붙인다.
                out.append(dict(role='user', content=seen))
    return out


async def openai_turn(http, link, model, system, history, tools, say, spent=lambda u: None):
    body = dict(model=model, stream=True, stream_options=dict(include_usage=True), messages=to_openai(system, history))
    if tools:
        body['tools'] = [dict(type='function', function=dict(name=t['name'], description=t['description'], parameters=t['input_schema'])) for t in tools]
    # 생각하는 모델은 보이지 않는 글에도 이 한도를 쓴다.
    body['max_completion_tokens' if link['name'] == 'openai' else 'max_tokens'] = 4000
    text, calls, order, used = '', {}, [], None
    ask = lambda: http.post(address(link, '/chat/completions'), json=body, headers=headers(link), allow_redirects=False)
    r = await ask()
    if r.status in (400, 422) and 'stream_options' in await r.text():
        # 사용량을 알려 달라는 말을 모르는 서버도 있다.
        del body['stream_options']
        r = await ask()
    async with r:
        if r.status != 200:
            await refuse(r)
        async for line in r.content:
            if not line.startswith(b'data:') or line[5:].strip() in (b'', b'[DONE]'):
                continue
            e = json.loads(line[5:])
            if e.get('error'):
                raise RuntimeError(str(e['error'].get('message', e['error']) if isinstance(e['error'], dict) else e['error'])[:200])
            used = e.get('usage') or used
            for choice in e.get('choices') or []:
                d = choice.get('delta') or {}
                if d.get('content'):
                    text += d['content']
                    await say(d['content'])
                for c in d.get('tool_calls') or []:
                    # 번호를 빼먹거나 모두 0으로 보내는 서버가 있어 id도 본다.
                    key = c.get('index', 0)
                    now = next((k for k in reversed(order) if k[0] == key), None)
                    if now is None or c.get('id') and calls[now]['id'] and c['id'] != calls[now]['id']:
                        now = key, len(order)
                        order.append(now)
                        calls[now] = dict(id='', name='', raw='', extra={})
                    call, f = calls[now], c.get('function') or {}
                    call['id'] = call['id'] or c.get('id') or ''
                    call['name'] = call['name'] or f.get('name') or ''
                    call['raw'] += f.get('arguments') or ''
                    if c.get('extra_content'):
                        call['extra'] = dict(extra_content=c['extra_content'])
    if used:
        spent(used)
    content = [dict(type='text', text=text)] if text.strip() else []
    for i, k in enumerate(order):
        c = calls[k]
        try:
            given = json.loads(c['raw'] or '{}')
        except ValueError:
            given = {}
        content.append(dict(type='tool_use', id=c['id'] or f'call_{i}', name=c['name'], input=given if isinstance(given, dict) else {})
                       | (dict(extra=c['extra']) if c['extra'] else {}))
    return content
