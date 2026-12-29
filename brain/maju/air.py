"""무선 연결. 폰이 같은 Wi-Fi에서 Mac으로 들어오는 문이다. 콘솔은 열지 않고, 폰은 USB로 받아 둔 인증서 지문이 맞을 때만 붙는다."""
import asyncio
import hashlib
from pathlib import Path
import re
import socket
import ssl
import subprocess

from aiohttp import web

SERVICE = '_maju._tcp'


def certificate(folder):
    """이 Mac만의 인증서를 한 번 만들어 둔다. (인증서, 열쇠, 지문)"""
    folder = Path(folder)
    cert, key = folder/'air.crt', folder/'air.key'
    if not cert.exists() or not key.exists():
        folder.mkdir(parents=True, exist_ok=True)
        key.touch(0o600)
        key.chmod(0o600)
        subprocess.run(['/usr/bin/openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '7300', '-subj', '/CN=Maju', '-keyout', str(key), '-out', str(cert)],
                       check=True, capture_output=True, timeout=30)
    return cert, key, hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()


def addresses():
    """이 Mac의 집 안 주소들."""
    out = subprocess.run(['/sbin/ifconfig'], capture_output=True, text=True, timeout=5).stdout
    found = []
    for block in re.split(r'\n(?=\w)', out):
        name = block.split(':', 1)[0]
        if name.startswith('en') and 'status: active' in block:
            found += re.findall(r'\n\tinet (\d+\.\d+\.\d+\.\d+)', block)
    return [a for a in found if not a.startswith('169.254.')]


class Air:
    def __init__(self, folder, port, phone, app_file, leave, face_file=None):
        """leave()는 무선으로 붙어 있는 폰을 놓아준다."""
        self.folder, self.port, self.phone, self.app_file, self.leave = folder, port, phone, app_file, leave
        self.face_file = face_file or app_file
        self.runner, self.sign, self.pin, self.lock = None, None, '', asyncio.Lock()

    @property
    def on(self):
        return self.runner is not None

    async def set(self, on):
        async with self.lock:
            if on == self.on:
                return
            await (self._open() if on else self._close())

    async def _open(self):
        cert, key, self.pin = await asyncio.to_thread(certificate, self.folder)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert, key)
        app = web.Application()
        app.add_routes([web.get('/phone', self.phone), web.get('/app.apk', self.app_file), web.get('/face/{id}', self.face_file)])
        runner = web.AppRunner(app, shutdown_timeout=2)
        await runner.setup()
        try:
            await web.TCPSite(runner, '0.0.0.0', self.port, ssl_context=context).start()
        except OSError:
            await runner.cleanup()
            raise
        self.runner = runner
        # 공유기가 주소를 바꿔도 폰이 이름으로 다시 찾는다.
        self.sign = await asyncio.create_subprocess_exec('/usr/bin/dns-sd', '-R', 'Maju '+socket.gethostname().split('.')[0][:40], SERVICE, 'local', str(self.port),
                                                         f'pin={self.pin[:16]}', stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)

    async def _close(self):
        runner, self.runner = self.runner, None
        if self.sign and self.sign.returncode is None:
            self.sign.terminate()
        await self.leave()
        await runner.cleanup()

    def card(self):
        """폰이 기억해 둘 것."""
        return dict(on=self.on, port=self.port, pin=self.pin, hosts=addresses() if self.on else [])
