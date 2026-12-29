from datetime import datetime
import json

import pytest

from maju.agents import Claude, Codex
from maju.llm import Links
from maju.mind import Mind
from maju.settings import Settings
from maju.tasks import spent_in
from maju.usage import Usage, anthropic, openai
from test_llm import api, chunk  # noqa: F401
from test_server import ORIGIN, read, robot  # noqa: F401


def clock(*at):
    now = [datetime(*at).timestamp()]
    return now, lambda: now[0]


def test_minutes_hours_and_days_add_up_by_model(tmp_path):
    now, tick = clock(2026, 12, 24, 13, 59, 50)
    u = Usage(tmp_path/'usage.db', tick)
    u.add('builtin', 'sonnet', input=100, output=10)
    u.add('builtin', 'sonnet', input=1, cached=5)
    now[0] += 20
    u.add('codex', 'gpt', input=7, output=3)
    u.add('codex', 'gpt')
    minute = u.view('minute')
    assert len(minute['bars']) == 60 and [b for b in minute['bars'] if b['models']] == [dict(at='13:59', models=dict(sonnet=116)), dict(at='14:00', models=dict(gpt=10))]
    assert minute['models'][0] == dict(who='builtin', model='sonnet', calls=2, total=116, input=101, cached=5, written=0, output=10)
    assert [b['models'] for b in u.view('hour')['bars'][-2:]] == [dict(sonnet=116), dict(gpt=10)]
    assert u.view('day')['bars'][-1] == dict(at='12/24', models=dict(sonnet=116, gpt=10))
    now[0] += 3600*2
    assert not u.view('minute')['models'] and Usage(tmp_path/'usage.db', tick).view('day')['models'][1]['total'] == 10
    with pytest.raises(ValueError):
        u.view('year')


def test_voice_credits_are_kept_apart_from_tokens(tmp_path):
    now, tick = clock(2026, 12, 24, 13, 59, 50)
    u = Usage(tmp_path/'usage.db', tick)
    u.add('builtin', 'sonnet', input=100)
    voice = [(now[0]-60, 'v4', 5), (now[0], 'v4', 2), (now[0], 'scribe', 9), (now[0]-86400*90, 'v4', 100)]
    got = u.view('minute', voice)
    assert got['bars'][-1] == dict(at='13:59', models=dict(sonnet=100), credits=dict(v4=2, scribe=9)) and got['bars'][-2]['credits'] == dict(v4=5)
    assert got['credits'] == dict(scribe=9, v4=7) and [r['model'] for r in got['models']] == ['sonnet']
    assert u.view('day', voice)['bars'][-1]['credits'] == dict(v4=7, scribe=9) and u.view('hour')['credits'] == {}


def test_cached_input_is_not_counted_twice():
    assert openai(dict(prompt_tokens=100, completion_tokens=4, prompt_tokens_details=dict(cached_tokens=80))) == dict(input=20, cached=80, output=4)
    assert openai(dict(prompt_tokens=3, prompt_tokens_details=None)) == dict(input=3, cached=0, output=0)
    assert sum(anthropic(dict(input_tokens=1, cache_read_input_tokens=2, cache_creation_input_tokens=3, output_tokens=4)).values()) == 10


async def test_builtin_brain_reports_the_last_usage_once(api):  # noqa: F811
    got = []
    links = Links(None)
    links.data['active'] = 'custom'
    links.data['links']['custom'] = dict(kind='openai', url=api['url'], key='k')
    mind = Mind(Settings(model='m'), None, links, lambda *a, **k: got.append((a, k)))
    use = lambda n: b'data: '+json.dumps(dict(choices=[], usage=dict(prompt_tokens=n, completion_tokens=2))).encode()+b'\n\n'

    async def say(piece):
        pass
    api['replies'] = [[chunk(content='안녕'), use(5), use(9)]]
    await mind.answer('안녕', '', say)
    assert got == [(('builtin', 'm'), dict(input=9, cached=0, output=2))] and api['asked'][0]['stream_options'] == dict(include_usage=True)


def make(kind):
    got = []
    a = kind('/tmp', '', False, '', {}, None, None)
    a.spent = lambda model, **k: got.append((model, k))
    return a, got


async def test_claude_counts_only_what_was_added():
    a, got = make(Claude)
    a.counted = {}
    say = lambda n, m='s': a._heard(dict(type='result', modelUsage={m: dict(inputTokens=n, outputTokens=n, cacheReadInputTokens=n*10, cacheCreationInputTokens=0)}))
    await say(1)
    await say(3)
    assert got == [('s', dict(input=1, cached=10, written=0, output=1)), ('s', dict(input=2, cached=20, written=0, output=2))]


async def test_codex_ignores_the_replay_after_resume():
    a, got = make(Codex)
    a.id, a.using = 't', 'gpt'
    say = lambda i, c, o: a._heard(dict(method='thread/tokenUsage/updated', params=dict(threadId='t', tokenUsage=dict(total=dict(inputTokens=i, cachedInputTokens=c, outputTokens=o)))))
    await say(100, 0, 5)
    await say(100, 0, 5)
    await say(250, 90, 9)
    assert got == [('gpt', dict(input=100, cached=0, written=0, output=5)), ('gpt', dict(input=60, cached=90, written=0, output=4))]


def test_opencode_messages_are_counted_once():
    seen = set()
    done = dict(id='1', type='assistant', model=dict(id='opus'), tokens=dict(input=2, output=3, reasoning=4, cache=dict(read=5, write=6)), time=dict(completed=9))
    items = [done, dict(done, id='2', time={}), dict(id='3', type='user')]
    assert list(spent_in(items, seen)) == [('opus', dict(input=2, cached=5, written=6, output=7))] and not list(spent_in(items, seen))


async def test_console_reads_usage(robot):  # noqa: F811
    brain, client = robot
    brain.usage.add('builtin', 'sonnet', input=5)
    console = await client.ws_connect('/console', headers=ORIGIN)
    await console.send_json(dict(t='usage', unit='hour'))
    m = await read(console, 'usage')
    assert m['models'][0]['model'] == 'sonnet' and m['bars'][-1]['models'] == dict(sonnet=5)
