"""표준 입출력만 쓰는 에이전트와 마주를 잇는다. 파이썬만 있으면 돈다.

MAJU_TOKEN=... python3 bridge.py
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import sys
import threading
import urllib.error
import urllib.request

URL = os.environ.get('MAJU_URL', 'http://127.0.0.1:8420/mcp')
lock = threading.Lock()


def carry(line):
    try:
        key = json.loads(line).get('id')
    except (ValueError, AttributeError):
        return
    request = urllib.request.Request(URL, line.encode(), {
        'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
        'Authorization': 'Bearer '+os.environ.get('MAJU_TOKEN', '')})
    try:
        with urllib.request.urlopen(request, timeout=90) as r:
            back = r.read().decode()
    except urllib.error.HTTPError as e:
        back = failed(key, "Maju doesn't know this connection. Create a new one under Agents in the console" if e.code == 401 else f'Maju error {e.code}')
    except OSError:
        back = failed(key, 'Maju is off. Open the Maju app on the Mac')
    if key is not None and back:
        with lock:
            print(back, flush=True)


def failed(key, text):
    return json.dumps(dict(jsonrpc='2.0', id=key, error=dict(code=-32000, message=text)), ensure_ascii=False)


if __name__ == '__main__':
    with ThreadPoolExecutor(8) as pool:
        for one in sys.stdin:
            if one.strip():
                pool.submit(carry, one)
