import runpy
import sys
from pathlib import Path

import pytest

from maju.sdk import maju_plugin


@pytest.mark.parametrize('stop', [True, False])
def test_only_finished_timers_move_and_speak(monkeypatch, stop):
    monkeypatch.setitem(sys.modules, 'maju_plugin', maju_plugin)
    monkeypatch.setattr(maju_plugin.Plugin, 'run', lambda self: None)
    timer = runpy.run_path(str(Path(__file__).parents[2] / 'plugins/focus/main.py'))
    robot = timer['robot']
    robot.settings['message'] = 'Break'
    actions = []
    robot.do = lambda what, **kw: actions.append(what)
    wake = timer['wake']

    class Idle(Exception):
        pass

    def wait(timeout=None):
        if timeout is None:
            if not wake.is_set():
                raise Idle
        elif stop:
            timer['stop']()
        else:
            timer['session']['end'] = 1
        return wake.is_set()

    monkeypatch.setattr(wake, 'wait', wait)
    timer['start'](1)
    with pytest.raises(Idle):
        timer['clock']()
    assert actions == ['show_screen', 'close_screen'] + ([] if stop else ['act', 'say'])
