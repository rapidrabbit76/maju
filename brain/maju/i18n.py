"""여러 언어. 한국어 문장이 열쇠이고 locales/*.json이 번역이다. 번역이 없으면 한국어가 그대로 나온다.

uv run python -m maju.i18n    빠지거나 남는 번역을 찾는다
"""
import ast
import json
import locale
import os
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
# 언어: (스스로 부르는 이름, LLM에 알려줄 이름, 음성 모델이 쓰는 이름, Mac 목소리)
LANGUAGES = dict(ko=('한국어', '한국어', 'Korean', 'Yuna'), en=('English', 'English', 'English', 'Samantha'),
                 ja=('日本語', '日本語', 'Japanese', 'Kyoko'), zh=('简体中文', '简体中文', 'Chinese', 'Tingting'))
NAMES = dict(ko='마주', en='Maju', ja='マジュ', zh='玛珠')
OLD_NAMES = {'덤덤이': 'ko', 'DumDum': 'en', 'ダムダム': 'ja', '嘟嘟': 'zh'}
HANGUL = re.compile('[가-힣]')
_now, _books = 'ko', {}


def system():
    """macOS에서 맨 앞에 둔 언어. 지원하지 않으면 영어."""
    try:
        out = subprocess.run(['defaults', 'read', '-g', 'AppleLanguages'], capture_output=True, text=True, timeout=5).stdout
        first = re.search(r'[A-Za-z]{2,3}(?:-[A-Za-z]+)*', out)
    except (OSError, subprocess.TimeoutExpired):
        first = None
    tag = first[0] if first else (locale.getlocale()[0] or 'en')
    return tag[:2] if tag[:2] in LANGUAGES else 'en'


def use(choice='auto'):
    global _now
    choice = os.environ.get('MAJU_LANG') or choice
    _now = choice if choice in LANGUAGES else system()


def current():
    return _now


def about(i):
    return LANGUAGES[_now][i]


def book(lang):
    if lang not in _books:
        path = HERE/f'locales/{lang}.json'
        _books[lang] = json.loads(path.read_text()) if path.exists() else {}
    return _books[lang]


def tr(text, *args):
    if _now != 'ko':
        text = book(_now).get(text, text)
    return text.format(*args) if args else text


def deep(value):
    """도구 설명처럼 겹겹이 든 글을 한꺼번에 바꾼다."""
    if isinstance(value, dict):
        return {k: deep(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(map(deep, value))
    return tr(value) if isinstance(value, str) else value


def source(text):
    """우리가 번역해 준 글이면 한국어 원문으로 되돌린다. 언어를 바꿔도 함께 바뀌게 한다."""
    for lang in LANGUAGES:
        for k, v in book(lang).items() if lang != 'ko' else ():
            if v == text:
                return k
    return text


def _python(path):
    tree = ast.parse(path.read_text())
    skip = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr):
            skip.add(id(n.body[0].value))
        if isinstance(n, ast.JoinedStr):
            skip |= {id(c) for c in n.values}
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and HANGUL.search(n.value) and id(n) not in skip}


def _script(path):
    """tr('글')과 tr`글 ${값}`. 값 자리는 {0}, {1}로 센다."""
    text, found = path.read_text(), set()
    for m in re.finditer(r"\btr\('((?:[^'\\]|\\.)*)'\)", text):
        found.add(re.sub(r'\\(.)', lambda x: '\n' if x[1] == 'n' else x[1], m[1]))
    for m in re.finditer(r'\btr`', text):
        i, key, count = m.end(), '', 0
        while text[i] != '`':
            if text.startswith('${', i):
                depth, i = 1, i+2
                while depth:
                    if text[i] == '`':
                        i = text.index('`', i+1)
                    depth += (text[i] == '{')-(text[i] == '}')
                    i += 1
                key += '{%d}' % count
                count += 1
            else:
                key += '\n' if text.startswith('\\n', i) else text[i]
                i += 2 if text[i] == '\\' else 1
        found.add(key)
    return {k for k in found if HANGUL.search(k)}


# 화면에 그대로 나가지 않는 글: 말 알아듣기, 기록에 적는 이름표
INNER = {'나', '로봇', '오류', '마주', '마주야'}


def keys():
    found = set()
    for path in HERE.glob('*.py'):
        if path.name not in ('wake.py', 'i18n.py', 'ears.py', 'bridge.py'):
            found |= _python(path)
    found |= _script(HERE/'web/app.js')
    found |= _script(HERE/'web/space.js')
    return {k for k in found-INNER if '가-힣' not in k and '(?:' not in k}


if __name__ == '__main__':
    now = keys()
    for lang in LANGUAGES:
        if lang != 'ko':
            print(lang, '빠짐', len(now-set(book(lang))), '남음', len(set(book(lang))-now))
