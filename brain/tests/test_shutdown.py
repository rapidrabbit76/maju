import os
import signal
import subprocess
import sys
import textwrap

CODE = '''
import asyncio, os, signal, threading, time
from maju.motors import FakeMotors
from maju.server import Brain, serve
import maju.server as s
from maju.settings import Settings
s.PORT = 18420
m = FakeMotors()
b = Brain(m, Settings(signs_checked=True), 'x', lambda s: None)
def act():
    time.sleep(1)
    b.body.heartbeat(); b.body.stand(); time.sleep(.6)
    assert m.on
    for _ in range(3):
        os.kill(os.getpid(), signal.SIGINT); time.sleep(.15)
threading.Thread(target=act, daemon=True).start()
asyncio.run(serve(b, phone=False))
print('END', m.on, b.body.state, round(m.pos['shoulder_lift']))
'''


def test_repeated_interrupts_still_lie_down():
    out = subprocess.run([sys.executable, '-c', textwrap.dedent(CODE)], capture_output=True, text=True, timeout=40,
                         env=os.environ | dict(PYTHONPATH='.'))
    assert 'END False resting -107' in out.stdout, out.stdout+out.stderr[-1500:]
