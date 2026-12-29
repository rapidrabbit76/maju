"""Maju plugin helper for Python. Copy this file into your plugin folder. No other package is needed.

    from maju_plugin import Plugin

    robot = Plugin()

    @robot.tool
    def hello(name):
        robot.act("happy", "nod")
        return f"Greet {name} warmly"

    robot.run()
"""
import json
import queue
import sys
import threading
import traceback

_out = sys.stdout
_lock = threading.Lock()


class RobotError(Exception):
    """The robot refused or could not do what you asked."""


class Plugin:
    def __init__(self):
        self.settings, self.language, self.data = {}, "en", "."
        self._tools, self._changes, self._events, self._start, self._waiting, self._ids = {}, {}, {}, [], {}, 0

    # Decorators

    def tool(self, work):
        """The function answers the tool with the same name in plugin.json. Return text or anything JSON can hold."""
        self._tools[work.__name__] = work
        return work

    def change(self, name):
        """Replace part of the robot. Return the new value, or None to leave it as it is."""
        def keep(work):
            self._changes[name] = work
            return work
        return keep

    def on(self, name):
        """Runs when the robot reports this event. "settings" runs when the person changes your settings."""
        def keep(work):
            self._events.setdefault(name, []).append(work)
            return work
        return keep

    def background(self, work):
        """Runs once in its own thread after the start. Loop here for clocks and polling."""
        self._start.append(work)
        return work

    # What the robot can do. Each needs its permission.

    def do(self, what, **given):
        with _lock:
            self._ids += 1
            key = self._ids
            self._waiting[key] = queue.Queue(1)
        self._send(t="do", id=key, what=what, input={k: v for k, v in given.items() if v is not None})
        m = self._waiting[key].get()
        if m.get("error"):
            raise RobotError(m["error"])
        return m.get("image") or m.get("text", "")

    def say(self, text):
        return self.do("say", text=text)

    def act(self, mood="neutral", move="none", eyes=None):
        return self.do("act", mood=mood, move=move, eyes=eyes)

    def turn(self, way, degrees=30):
        return self.do("move_head", moves=[dict(way=way, degrees=degrees)])

    def show(self, id, title, blocks, seconds=None, layout=None):
        return self.do("show_screen", id=id, title=title, blocks=blocks, seconds=seconds, layout=layout)

    def close(self, id=None):
        return self.do("close_screen", id=id)

    def ask(self, question, options, detail=None):
        return self.do("ask_person", question=question, options=options, detail=detail)

    def look(self):
        """One photo as base64 JPEG. The person taps to allow it every time."""
        return self.do("look")

    def log(self, *values):
        self._send(t="log", text=" ".join(map(str, values)))

    # Plumbing

    def _send(self, **m):
        with _lock:
            _out.write(json.dumps(m, ensure_ascii=False) + "\n")
            _out.flush()

    def _run(self, work, *given, **named):
        try:
            return work(*given, **named)
        except Exception:
            traceback.print_exc()

    def _call(self, m):
        try:
            work = self._tools[m["tool"]]
            self._send(t="result", id=m["id"], text=work(**(m.get("input") or {})) or "")
        except Exception as e:
            traceback.print_exc()
            self._send(t="result", id=m["id"], error=f"{type(e).__name__}: {e}")

    def _change(self, m):
        try:
            more = {k: v for k, v in m.items() if k not in ("t", "id", "name", "value")}
            self._send(t="result", id=m["id"], text=self._changes[m["name"]](m["value"], **more))
        except Exception as e:
            traceback.print_exc()
            self._send(t="result", id=m["id"], error=f"{type(e).__name__}: {e}")

    def _go(self, *work):
        threading.Thread(target=self._run, args=work, daemon=True).start()

    def run(self):
        # print() goes to the log, never into the protocol.
        sys.stdout = sys.stderr
        for line in sys.stdin:
            m = json.loads(line)
            kind = m.get("t")
            if kind == "start":
                self.settings, self.language, self.data = m["settings"], m["language"], m["data"]
                self._send(t="ready")
                for work in self._start:
                    self._go(work)
            elif kind == "settings":
                self.settings = m["settings"]
                for work in self._events.get("settings", []):
                    self._go(work)
            elif kind == "call":
                self._go(self._call, m)
            elif kind == "change":
                self._go(self._change, m)
            elif kind == "event":
                for work in self._events.get(m["name"], []):
                    self._go(work, m)
            elif kind == "reply":
                waiting = self._waiting.pop(m["id"], None)
                if waiting:
                    waiting.put(m)
            elif kind == "stop":
                return
