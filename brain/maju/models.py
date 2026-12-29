"""이 Mac에 내려받아 쓰는 모델. 상태를 보고, 받고, 지운다."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import sys

from .i18n import tr

ALL = {
    'asr-1.7b': dict(title='Qwen3 ASR 1.7B', job='이름 부르기와 정확한 음성인식', repo='Qwen/Qwen3-ASR-1.7B', size=4_700_000_000),
    'asr-0.6b': dict(title='Qwen3 ASR 0.6B', job='빠른 음성인식', repo='Qwen/Qwen3-ASR-0.6B', size=1_880_000_000),
    'supertonic': dict(title='Supertonic 3', job='가벼운 목소리', folder='supertonic3', size=400_000_000),
    'qwen': dict(title='Qwen3 TTS 0.6B', job='느긋한 목소리', repo='mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-8bit', size=1_970_000_000)}


def _place(name):
    m = ALL[name]
    if 'folder' in m:
        return Path(os.environ.get('SUPERTONIC_CACHE_DIR') or Path.home()/'.cache'/m['folder'])
    from huggingface_hub.constants import HF_HUB_CACHE
    return Path(HF_HUB_CACHE)/('models--'+m['repo'].replace('/', '--'))


def _weight(folder):
    """링크를 따라가 실제 파일을 한 번씩만 센다."""
    seen = {}
    for f in folder.rglob('*') if folder.exists() else ():
        try:
            if f.is_file():
                real = f.resolve()
                seen[real] = real.stat().st_size
        except OSError:
            pass
    return sum(seen.values())


def ready(name):
    here = _place(name)
    if 'folder' in ALL[name]:
        return len(list(here.glob('onnx/*.onnx'))) >= 4 and any(here.glob('voice_styles/*.json'))
    try:
        snap = here/'snapshots'/(here/'refs/main').read_text().strip()
        if not (snap/'config.json').exists():
            return False
        index = snap/'model.safetensors.index.json'
        parts = set(json.loads(index.read_text())['weight_map'].values()) if index.exists() else {f.name for f in snap.glob('*.safetensors')}
        return bool(parts) and all((snap/p).exists() for p in parts)
    except (OSError, ValueError, KeyError):
        return False


def fetch(name):
    if 'folder' in ALL[name]:
        from supertonic.loader import download_model
        download_model(_place(name), 'supertonic-3')
    else:
        from huggingface_hub import snapshot_download
        snapshot_download(ALL[name]['repo'])


class Shelf:
    def __init__(self, changed):
        self.changed, self.jobs, self.errors = changed, {}, {}

    def state(self, used):
        out = []
        for name, m in ALL.items():
            have, there = name not in self.jobs and ready(name), 0
            if name in self.jobs or have:
                there = _weight(_place(name))
                if name in self.jobs and 'folder' in m:
                    there += _weight(_place(name).parent/f'.{_place(name).name}.tmp')
            out.append(dict(name=name, title=m['title'], job=tr(m['job']), size=m['size'], have=have, used=name in used,
                            disk=there, busy=name in self.jobs, part=min(there/m['size'], .99) if name in self.jobs else None,
                            error=self.errors.get(name, '')))
        return out

    async def get(self, name):
        """따로 띄운 프로세스가 받는다. 멈추면 받던 데까지 남아서 이어 받을 수 있다."""
        if name not in ALL:
            raise ValueError(tr('모르는 모델이에요'))
        if name in self.jobs or await asyncio.to_thread(ready, name):
            return
        if shutil.disk_usage(Path.home()).free < ALL[name]['size']*1.3:
            raise ValueError(tr('디스크 공간이 모자라요'))
        self.errors.pop(name, None)
        self.jobs[name] = await asyncio.create_subprocess_exec(
            sys.executable, '-m', 'maju.models', name, cwd=Path(__file__).resolve().parent.parent,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        await self.changed()
        try:
            _, error = await self.jobs[name].communicate()
        except asyncio.CancelledError:
            self.jobs.pop(name).kill()
            raise
        code = self.jobs.pop(name).returncode
        if code and code > 0:
            last = (error.decode(errors='replace').strip().splitlines() or [tr('알 수 없는 오류')])[-1]
            self.errors[name] = tr('받지 못했어요: {0}', last)[:200]
        await self.changed()

    def halt(self, name):
        if name in self.jobs:
            self.jobs[name].terminate()

    def drop(self, name):
        if name not in ALL or name in self.jobs:
            raise ValueError(tr('지금은 지울 수 없어요'))
        here = _place(name)
        if 'folder' not in ALL[name]:
            # 다른 모델과 나눠 쓰는 파일이 있어서 폴더만 지우면 용량이 비지 않는다.
            from huggingface_hub import scan_cache_dir
            cache = scan_cache_dir(here.parent)
            for repo in cache.repos:
                if repo.repo_path == here:
                    cache.delete_revisions(*[r.commit_hash for r in repo.revisions]).execute()
        shutil.rmtree(here, ignore_errors=True)


if __name__ == '__main__':
    fetch(sys.argv[1])
