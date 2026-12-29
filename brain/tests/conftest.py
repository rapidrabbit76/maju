import tempfile

import pytest

from maju import i18n


def pytest_configure(config):
    home = tempfile.TemporaryDirectory(prefix='maju-tests-')
    config.add_cleanup(home.cleanup)
    patch = pytest.MonkeyPatch()
    config.add_cleanup(patch.undo)
    for name in ('MAJU_LANG', 'MAJU_PHONE', 'CODEX_HOME', 'ELEVENLABS_API_KEY', 'CLIPROXY_API_KEY', 'HF_HUB_CACHE', 'SUPERTONIC_CACHE_DIR'):
        patch.delenv(name, raising=False)
    patch.setenv('HOME', home.name)
    patch.setenv('MAJU_DATA', home.name+'/data')
    patch.setenv('MAJU_PORT', '8420')
    patch.setenv('HF_HOME', home.name+'/models')
    patch.setattr(i18n, 'system', lambda: 'ko')
    i18n.use('ko')


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    async def empty(*args):
        return []

    monkeypatch.setattr('maju.llm.proxy_key', lambda: '')
    monkeypatch.setattr('maju.server.nearby', empty)
    monkeypatch.setattr('maju.mind.models', empty)
    monkeypatch.setattr('serial.tools.list_ports.comports', lambda: [])
