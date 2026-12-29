import json

import pytest

from maju import i18n
from maju.i18n import HANGUL, LANGUAGES, NAMES, book, keys, source, tr
from maju.mcp import TOOLS
from maju.motors import boards, port_of
from maju import motors
from maju.settings import PERSONA, Settings, load
from maju.wake import called
from test_server import ORIGIN, read, robot  # noqa: F401
from tools.translate import wrong


@pytest.fixture
def speak():
    yield i18n.use
    i18n.use('ko')


@pytest.mark.parametrize('lang', [x for x in LANGUAGES if x != 'ko'])
def test_every_sentence_is_translated(lang):
    words = book(lang)
    assert set(words) == keys()
    assert not {k: why for k, v in words.items() if (why := wrong(k, v))}


@pytest.mark.parametrize('lang', ['en', 'ja', 'zh'])
def test_personality_choices_have_translated_labels(speak, lang):
    speak(lang)
    labels = [tr(k) for k in ('다정한 친구', '집사 자비스', '차분한 비서', '츤데레')]
    assert len(set(labels)) == 4 and not any(HANGUL.search(label) for label in labels)


def test_values_go_into_their_places(speak):
    speak('en')
    assert '3' in tr('{0}초 뒤에 다시 해 주세요', 3) and not HANGUL.search(tr('{0}초 뒤에 다시 해 주세요', 3))
    assert not HANGUL.search(json.dumps(i18n.deep(TOOLS), ensure_ascii=False))
    assert source(tr(PERSONA)) == PERSONA and tr('{없는 글}') == '{없는 글}'


@pytest.mark.parametrize('lang, name, yes, no', [
    ('en', 'Maju', ['Maju, stand up', 'Hey Ma Ju stand up', 'MAJU, stand up'], ["Maju's arm is up", 'I like Maju', 'stand up']),
    ('ja', 'マジュ', ['マジュ、起きて', 'ねえ、マジュ、起きて'], ['マジュは可愛い', '起きて']),
    ('zh', '玛珠', ['玛珠，起来', '嘿玛珠，起来'], ['玛珠的手臂', '起来'])])
def test_names_are_heard_in_each_language(speak, lang, name, yes, no):
    speak(lang)
    for text in yes:
        assert called(text, [name]), text
    for text in no:
        assert called(text, [name]) is None, text


def test_default_name_changes_but_personal_names_stay(speak, tmp_path):
    path = tmp_path/'s.json'
    for old, new in [('덤덤이', '마주'), ('DumDum', 'Maju'), ('ダムダム', 'マジュ'), ('嘟嘟', '玛珠'), ('구름이', '구름이')]:
        path.write_text(json.dumps(dict(names=[old])))
        assert load(path).names == [new]


def test_first_run_follows_the_mac_and_old_settings_still_load(speak, tmp_path, monkeypatch):
    monkeypatch.setattr(i18n, 'system', lambda: 'ja')
    s = load(tmp_path/'none.json')
    assert s.names == ['マジュ'] and s.language == 'auto'
    (tmp_path/'s.json').write_text(json.dumps(dict(face='gone', names=['구름이'], language='ko')))
    s = load(tmp_path/'s.json')
    assert s.face == 'round' and s.names == ['구름이'] and i18n.current() == 'ko'


async def test_switching_language_changes_the_default_name_only(robot, speak):  # noqa: F811
    brain, client = robot
    console = await client.ws_connect('/console', headers=ORIGIN)
    await console.send_json(dict(t='set', values=dict(language='en')))
    assert (await read(console, 'settings'))['settings']['names'] == [NAMES['en']]
    said = await (await client.get('/api/words')).json()
    assert said['lang'] == 'en' and said['words']['홈'] == 'Home'
    await console.send_json(dict(t='set', values=dict(names=['Jarvis'])))
    await read(console, 'settings')
    await console.send_json(dict(t='set', values=dict(language='ko', persona=tr(PERSONA))))
    s = (await read(console, 'settings'))['settings']
    assert s['names'] == ['Jarvis'] and s['persona'] == PERSONA


def test_only_servo_boards_are_considered(monkeypatch):
    from serial.tools import list_ports

    class Port:
        def __init__(self, vid, key):
            self.vid, self.serial_number, self.location, self.device = vid, key, None, '/dev/'+key
    found = [Port(0x303a, 'esp'), Port(motors.MAKER, 'arm'), Port(None, 'bt')]
    monkeypatch.setattr(list_ports, 'comports', lambda: found)
    assert port_of() == '/dev/arm' and len(boards()) == 1
    found.append(Port(motors.MAKER, 'two'))
    with pytest.raises(ConnectionError, match='여러 개'):
        port_of()
    assert port_of('two') == '/dev/two'
    with pytest.raises(ConnectionError):
        port_of('gone')


def test_defaults_do_not_name_anyone():
    assert Settings().projects == [] and Settings().phone_serial == ''


def test_console_files_import_only_what_exists():
    import re
    from pathlib import Path
    web = Path(__file__).parent.parent/'maju/web'
    for file in web.glob('*.js'):
        for names, source in re.findall(r"import \{([^}]+)\} from '/web/([\w.]+)'", file.read_text()):
            text = (web/source).read_text()
            given = set(re.findall(r'export (?:const|let|class|function|async function) (\w+)', text)) | {n.strip() for part in re.findall(r'export \{([^}]+)\}', text) for n in part.split(',')}
            assert {n.split(' as ')[0].strip() for n in names.split(',')} <= given, file.name
