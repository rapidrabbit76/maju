"""받아쓴 글이 로봇을 부른 말인지 본다."""
import re
import unicodedata

CALL = r'(?:야|어이|아|어|오|음|[헤해하에]\W*이|케이|페이|hey|hi|ok(?:ay)?|k|ねえ|ねぇ|おい|嘿|喂|你好)\W*'
# 부사로 쓰인 '마주 보고', '마주 앉아' 등은 호출이 아니다.
ADVERB = r'(?!\s+(?:보[고며는자니지면]|봐|봤|앉|서[서있고면니자]|서\s|선\b|치[다고는면]|쳤|하[다고는면]))'
START = re.compile(rf'^\W*(?:{CALL})?(?:마\s?주|ma\s?ju)(?:\s?야|{ADVERB})(?!\w)\W*', re.I)
OURS = '마주', '마주야'
# 한국어로 받아써도 영어로 적힐 때가 있는 이름
SPELL = {'자비스': ('jarvis',), '프라이데이': ('friday',), '에디스': ('edith',), '알프레드': ('alfred',)}
# 띄어쓰기가 없는 글자
JOINED = re.compile('[ぁ-ゖァ-ヺー一-鿿]')


def _parts(text):
    return unicodedata.normalize('NFD', re.sub(r'[\W_]', '', text).lower())


def _apart(a, b):
    row = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j]+1, row[j-1]+1, last+(x != y))
    return row[-1]


def _other(text, name):
    """마주가 아닌 이름. 낱말 단위로 맨 앞만 보고, 소리 낱자 하나쯤 틀린 것은 받는다."""
    begin = re.match(rf'^\W*(?:{CALL})?', text, re.I).end()
    if JOINED.search(name):
        # 뒤에 '은, 는' 같은 조사가 붙으면 부른 말이 아니다.
        end = begin+len(name)
        return (0, end) if text[begin:end] == name and not re.match('[はがのをもに的是]', text[end:]) else None
    wanted = [_parts(n+tail) for n in (name, *SPELL.get(name, ())) for tail in ('', '아', '야')]
    room = 1 if len(_parts(name)) >= 6 else 0
    best = None
    # '자, 비스듬히'처럼 부르는 말로 잘못 떼었을 때를 위해 떼지 않은 글도 본다.
    for start in {begin, len(text)-len(text.lstrip(' \t\n.,!?~…"\''))}:
        for word in list(re.finditer(r'\w+', text[start:]))[:name.count(' ')+2]:
            end = start+word.end()
            heard = _parts(text[start:end])
            # '프라이데이가', '자비스는'처럼 조사가 붙으면 부른 말이 아니다.
            if any(heard.startswith(w) for w in wanted) and heard not in wanted:
                continue
            if re.match("['’]s\\b", text[end:]):
                continue
            off = min(_apart(heard, w) for w in wanted)
            if off <= room and (best is None or off < best[0]):
                best = off, end
    return best


def find(text, names):
    """(불린 이름, 부른 말이 끝나는 자리) 또는 None. 문장 맨 앞에서 부른 것만 친다."""
    best = None
    for name in names:
        if name in OURS:
            found = START.match(text)
            hit = (0, found.end()) if found else None
        else:
            hit = _other(text, name)
        if hit and (best is None or hit[0] < best[0]):
            best = hit[0], name, hit[1]
    return best and best[1:]


def called(text, names=('마주',)):
    """불렀으면 부른 말을 뺀 나머지, 아니면 None."""
    found = find(text, names)
    return text[found[1]:].strip(' \t\n.,!?~…"\'，、。！？') if found else None
