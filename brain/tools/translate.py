"""빠진 번역을 LLM으로 채운다. 이미 있는 번역은 그대로 두고, 없어진 문장은 지운다.

uv run python tools/translate.py [--model claude-opus-5-6] [en ja zh]
"""
import argparse
import asyncio
import json
from pathlib import Path
import re
import sys

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from maju.i18n import HANGUL, HERE, LANGUAGES, keys  # noqa: E402
from maju.llm import Links, address, headers  # noqa: E402

GUIDE = '''You translate a desk robot's software from Korean to {0}.
The robot is an old Android phone (its face and screen) on a small robot arm. A Mac runs the server. People use a web console on the Mac.
Rules:
- Write what a native product writer would write, short and plain. Never translate word by word.
- UI text: friendly and direct. English uses sentence case. Japanese uses です・ます. Chinese uses 简体中文 with 你.
- Text that instructs an AI model (long rules, tool descriptions, tool results) keeps every rule and every tool, parameter and value name. Replace Korean example phrases with phrases a {0} speaker would really say. Where it says to speak Korean, say to speak {0}.
- Particles in parentheses such as "은(는)" and "(으)로" are Korean grammar. Drop them.
- Keep {{0}}, {{1}} and their format specs exactly, but reorder them freely. Keep line breaks, markdown marks, file paths, commands and code unchanged. A leading or trailing space or punctuation belongs to a longer sentence, so keep it.
- Keep it no longer than it needs to be. Buttons stay one to three words.
Names: 마주 = {1}. 콘솔 = console. 세우기/눕히기 = stand up / lie down. 팔 = arm. 캘리브레이션 = calibration. 삐쀼 = the robot's beep-boop sounds. 자막 = subtitles. 목소리 = voice. 에이전트 = agent. 기본 대화 = built-in chat.
Input is a JSON object of id to Korean. Return only a JSON object of the same ids to {0}.'''
ROBOT = dict(en='Maju', ja='マジュ', zh='玛珠')
SPOT = re.compile(r'\{\d[^}]*\}')


def wrong(source, made):
    if not isinstance(made, str) or not made.strip():
        return 'empty'
    if sorted(SPOT.findall(source)) != sorted(SPOT.findall(made)):
        return 'placeholders differ'
    if HANGUL.search(made):
        return 'Korean left'
    if source[:1].isspace() != made[:1].isspace() or source[-1:].isspace() != made[-1:].isspace():
        return 'spaces at the ends differ'
    return ''


async def ask(http, link, model, lang, part, notes):
    items = {str(i): k for i, k in enumerate(part)}
    text = json.dumps(items, ensure_ascii=False)+(f'\nFix these problems from the last try: {json.dumps(notes, ensure_ascii=False)}' if notes else '')
    body = dict(model=model, max_tokens=16000, system=GUIDE.format(LANGUAGES[lang][2], ROBOT[lang]), messages=[dict(role='user', content=text)])
    async with http.post(address(link, '/messages'), json=body, headers=headers(link)) as r:
        r.raise_for_status()
        said = ''.join(b.get('text', '') for b in (await r.json())['content'])
    made = json.loads(said[said.index('{'):said.rindex('}')+1])
    return {k: made.get(i) for i, k in items.items()}


async def fill(http, link, model, lang, wanted, path):
    have = {k: v for k, v in (json.loads(path.read_text()) if path.exists() else {}).items() if k in wanted}
    gate = asyncio.Semaphore(6)

    async def work(part):
        notes = {}
        for _ in range(4):
            async with gate:
                try:
                    made = await ask(http, link, model, lang, part, notes)
                except (aiohttp.ClientError, ValueError, KeyError, asyncio.TimeoutError) as e:
                    print(lang, type(e).__name__, str(e)[:100])
                    continue
            bad = {k: why for k, v in made.items() if (why := wrong(k, v))}
            have.update({k: v for k, v in made.items() if k not in bad})
            part, notes = list(bad), bad
            if not part:
                return
        print(lang, '못 옮김', part)
    todo = [k for k in wanted if k not in have]
    size = 40
    await asyncio.gather(*[work(todo[i:i+size]) for i in range(0, len(todo), size)])
    path.write_text(json.dumps(dict(sorted(have.items())), ensure_ascii=False, indent=1)+'\n')
    print(lang, f'{len(have)}/{len(wanted)}')


async def main():
    p = argparse.ArgumentParser()
    p.add_argument('langs', nargs='*', default=[x for x in LANGUAGES if x != 'ko'])
    p.add_argument('--model', default='claude-opus-5-6')
    a = p.parse_args()
    link = Links().get()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=300)) as http:
        await asyncio.gather(*[fill(http, link, a.model, x, sorted(keys()), HERE/f'locales/{x}.json') for x in a.langs])


if __name__ == '__main__':
    asyncio.run(main())
