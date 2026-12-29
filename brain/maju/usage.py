"""토큰 사용량. 1분에 모델마다 한 줄씩 적어 두고 분, 시간, 날로 모아 보여준다."""
from datetime import datetime, timedelta
import sqlite3
import time

from .i18n import tr
from .storage import prepare_database

PARTS = ('input', 'cached', 'written', 'output')
# 단위: (칸 수, 칸 하나를 앞으로 옮기는 폭)
UNITS = dict(minute=(60, timedelta(minutes=1)), hour=(24, timedelta(hours=1)), day=(30, timedelta(days=1)))


def anthropic(u):
    return dict(input=u.get('input_tokens') or 0, cached=u.get('cache_read_input_tokens') or 0,
                written=u.get('cache_creation_input_tokens') or 0, output=u.get('output_tokens') or 0)


def openai(u):
    """OpenAI 방식은 입력에 캐시에서 읽은 것까지 들어 있다."""
    cached = (u.get('prompt_tokens_details') or {}).get('cached_tokens') or 0
    return dict(input=max((u.get('prompt_tokens') or 0)-cached, 0), cached=cached, output=u.get('completion_tokens') or 0)


def floor(when, unit):
    when = when.replace(second=0, microsecond=0)
    return when if unit == 'minute' else when.replace(minute=0) if unit == 'hour' else when.replace(minute=0, hour=0)


class Usage:
    def __init__(self, path=None, clock=time.time):
        self.clock = clock
        if path:
            prepare_database(path)
        self.db = sqlite3.connect(path or ':memory:')
        self.db.execute('create table if not exists spent (minute integer, who text, model text, input integer, cached integer, '
                        'written integer, output integer, calls integer, primary key (minute, who, model))')

    def add(self, who, model, input=0, cached=0, written=0, output=0, calls=1):
        got = [max(int(n), 0) for n in (input, cached, written, output)]
        if not any(got):
            return
        with self.db:
            self.db.execute('insert into spent values (?,?,?,?,?,?,?,?) on conflict do update set input=input+excluded.input, cached=cached+excluded.cached, '
                            'written=written+excluded.written, output=output+excluded.output, calls=calls+excluded.calls',
                            (int(self.clock()//60), who, model or tr('모르는 모델'), *got, calls))

    def view(self, unit, voice=()):
        """칸마다 모델별 합계와, 그 기간 전체의 모델별 내역. voice는 (시각, 모델, 크레딧)으로, 토큰과 단위가 달라 따로 담는다."""
        if unit not in UNITS:
            raise ValueError(tr('minute, hour, day 가운데 하나를 골라 주세요'))
        count, step = UNITS[unit]
        last = floor(datetime.fromtimestamp(self.clock()), unit)
        slots = [last-step*i for i in reversed(range(count))]
        bars = {s: {} for s in slots}
        models = {}
        for minute, who, model, *n, calls in self.db.execute('select * from spent where minute >= ? order by minute', (int(slots[0].timestamp()//60),)):
            slot = floor(datetime.fromtimestamp(minute*60), unit)
            if slot in bars:
                bars[slot][model] = bars[slot].get(model, 0)+sum(n)
            row = models.setdefault((who, model), dict(who=who, model=model, calls=0, total=0, **dict.fromkeys(PARTS, 0)))
            for k, v in zip(PARTS, n):
                row[k] += v
            row['total'] += sum(n)
            row['calls'] += calls
        credits, heard = {}, {}
        for at, model, n in voice:
            slot = floor(datetime.fromtimestamp(at), unit)
            if slot in bars and n:
                spot = credits.setdefault(slot, {})
                spot[model] = spot.get(model, 0)+n
                heard[model] = heard.get(model, 0)+n
        label = dict(minute='%H:%M', hour=tr('%H시'), day='%m/%d')[unit]
        return dict(unit=unit, bars=[dict(at=s.strftime(label), models=m) | (dict(credits=credits[s]) if s in credits else {}) for s, m in bars.items()],
                    credits=dict(sorted(heard.items(), key=lambda x: -x[1])),
                    models=sorted(models.values(), key=lambda r: -r['total']))
