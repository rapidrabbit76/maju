"""본인만 읽는 설정 파일과 데이터베이스."""
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def write_private(path, text):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = NamedTemporaryFile(dir=path.parent, mode='w', encoding='utf-8', delete=False)
    try:
        with temp:
            temp.write(text)
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def read_private(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), encoding='utf-8') as f:
        if os.fstat(f.fileno()).st_mode & 0o077:
            os.fchmod(f.fileno(), 0o600)
        return f.read()


def prepare_database(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        os.fchmod(fd, 0o600)
    finally:
        os.close(fd)
