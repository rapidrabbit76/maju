"""서버 안에서 도는 플러그인. 로봇의 모든 것을 만질 수 있고, 뺄 때 바꾼 것을 모두 되돌린다."""
import asyncio
from collections import deque
from functools import partial
import importlib.util
import inspect
import json
import sys
import time
import traceback

from .i18n import tr


async def settle(value):
    return await value if inspect.isawaitable(value) else value


class Patches:
    """함수를 겹겹이 감싼다. 어느 것을 먼저 빼도 나머지는 그대로다."""

    def __init__(self):
        self.kept = {}

    def add(self, target, name, wrap):
        spot = id(target), name
        if spot not in self.kept:
            self.kept[spot] = dict(target=target, own=name in vars(target), first=vars(target).get(name) if name in vars(target) else None, plain=getattr(target, name), layers=[])
        layer = [wrap]
        self.kept[spot]['layers'].append(layer)
        self._lay(spot, name)
        return partial(self._drop, spot, name, layer)

    def _lay(self, spot, name):
        k = self.kept[spot]
        run = k['plain']
        for (wrap,) in k['layers']:
            run = partial(wrap, run)
        if inspect.isclass(k['target']):
            # 클래스에 넣은 함수에도 self가 첫 값으로 들어와야 한다.
            inner = run
            run = lambda *a, **b: inner(*a, **b)
        setattr(k['target'], name, run)

    def _drop(self, spot, name, layer):
        k = self.kept.get(spot)
        if not k or layer not in k['layers']:
            return
        k['layers'] = [x for x in k['layers'] if x is not layer]
        if k['layers']:
            return self._lay(spot, name)
        del self.kept[spot]
        if k['own']:
            setattr(k['target'], name, k['first'])
        else:
            delattr(k['target'], name)


class Robot:
    """플러그인의 setup(robot)이 받는 것."""

    def __init__(self, runner):
        self._r = runner
        self.brain, self.data = runner.brain, runner.data

    @property
    def settings(self):
        return self._r.settings

    def log(self, *values):
        self._r.say(' '.join(map(str, values)))

    def undo(self, work):
        """뺄 때 부를 함수."""
        self._r.undo.append(work)
        return work

    def patch(self, target, name):
        """target.name을 감싼다. 함수의 첫 값으로 원래 함수가 들어온다."""
        def keep(work):
            self._r.undo.append(self._r.patches.add(target, name, work))
            return work
        return keep

    def tool(self, name, description, input=None, required=()):
        """AI가 쓰는 도구를 더한다. 원래 있던 이름을 쓰면 그것을 대신한다."""
        def keep(work):
            self._r.tools = [t for t in self._r.tools if t['name'] != name]+[dict(name=name, description=description, input=input or {}, required=list(required))]
            self._r.works[name] = work
            return work
        return keep

    def change(self, name):
        def keep(work):
            self._r.changes[name] = work
            return work
        return keep

    def on(self, name):
        def keep(work):
            self._r.events.setdefault(name, []).append(work)
            return work
        return keep

    def background(self, work):
        """켜져 있는 동안 도는 async 함수."""
        self._r.task(work)
        return work

    def page(self, title, file):
        """콘솔 메뉴에 화면을 더한다. file은 web 폴더의 JavaScript다."""
        self._r.pages.append((title, file))

    def message(self, name):
        """콘솔 화면이 보낸 말에 답한다."""
        def keep(work):
            self._r.messages[name] = work
            return work
        return keep


class InsideRunner:
    count = 0

    def __init__(self, face, code, data, settings, brain, patches):
        self.face, self.code, self.data, self.settings, self.brain, self.patches = face, code, data, settings, brain, patches
        self.lines, self.state, self.undo, self.jobs, self.main = deque(maxlen=80), 'starting', [], set(), None
        self.tools, self.works, self.events, self.changes, self.pages, self.messages = [], {}, {}, {}, [], {}
        self.changed = lambda: None
        InsideRunner.count += 1
        self.began, self.name = InsideRunner.count, f'maju_inside_{face["id"].replace("-", "_")}_{InsideRunner.count}'

    def say(self, text):
        self.lines.append(f'{time.strftime("%H:%M:%S")} {str(text)[:600]}')

    def trouble(self):
        self.say(traceback.format_exc(limit=-4).strip())

    def task(self, work, *given):
        async def run():
            try:
                await settle(work(*given))
            except Exception:
                self.trouble()
        t = asyncio.create_task(run())
        self.jobs.add(t)
        t.add_done_callback(self.jobs.discard)

    def start(self):
        self.main = asyncio.create_task(self._start())

    async def _start(self):
        try:
            self.data.mkdir(parents=True, exist_ok=True)
            path = self.code.resolve()/self.face['main']
            # 폴더를 꾸러미로 삼아 from . import 다른파일 로 나눠 쓸 수 있다.
            spec = importlib.util.spec_from_file_location(self.name, path, submodule_search_locations=[str(path.parent)])
            module = importlib.util.module_from_spec(spec)
            sys.modules[self.name] = module
            spec.loader.exec_module(module)
            await settle(module.setup(Robot(self)))
            self.state = 'on'
        except Exception:
            self.trouble()
            self._undo()
            self.state = 'failed'
        self.changed()

    def _undo(self):
        for t in list(self.jobs):
            t.cancel()
        for work in reversed(self.undo):
            try:
                work()
            except Exception:
                self.trouble()
        self.undo, self.tools, self.works, self.events, self.changes, self.pages, self.messages = [], [], {}, {}, {}, [], {}
        for name in [n for n in sys.modules if n == self.name or n.startswith(self.name+'.')]:
            del sys.modules[name]

    async def close(self):
        if self.main and not self.main.done():
            self.main.cancel()
            await asyncio.wait({self.main}, timeout=2)
        self.state = 'off'
        self._undo()

    async def send(self, t, **m):
        """소식과 바뀐 설정."""
        for work in self.events.get('settings' if t == 'settings' else m.get('name'), []):
            self.task(work, m)
        return True

    async def call(self, name, given, wait=30):
        try:
            out = await asyncio.wait_for(settle(self.works[name](**given)), wait)
        except asyncio.TimeoutError:
            raise ValueError(tr('{0} 플러그인이 {1}초 안에 답하지 않았다', self.face['name'], wait)) from None
        except Exception as e:
            self.trouble()
            raise ValueError(f'{type(e).__name__}: {e}') from e
        return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)

    async def change(self, name, value, wait, **more):
        return await settle(self.changes[name](value, **more))

    async def answer(self, name, data):
        if name not in self.messages:
            raise ValueError(tr('플러그인에 {0}을 받는 곳이 없어요', name))
        return await settle(self.messages[name](data))
