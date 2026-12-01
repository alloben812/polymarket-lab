"""Polite HTTP for R3-03: User-Agent research-probe/1.0, one request per 2 s per host (thread-safe), 429 -> pause 90 s,
403 -> final for the host (raises HostBlocked on every later call). Logs every request to data/r03_modal_bucket/requests.log
(host, path-without-query, status, time) so that the hosts touched can be reported."""
import gzip, json, threading, time, urllib.request, urllib.error, urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DATA = ROOT / "data" / "r03_modal_bucket"
UA = "research-probe/1.0"
_lock = threading.Lock()
_hostlock = {}
_last = {}
_blocked = set()
LOG = DATA / "requests.log"


class HostBlocked(RuntimeError):
    pass


def _log(host, path, status):
    with _lock:
        with open(LOG, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\t{host}\t{path}\t{status}\n")


def request(url, data=None, timeout=60, tries=5):
    sp = urllib.parse.urlsplit(url)
    host = sp.netloc
    with _lock:
        hl = _hostlock.setdefault(host, threading.Lock())
    for attempt in range(tries):
        if host in _blocked:
            raise HostBlocked(host)
        with hl:
            wait = _last.get(host, 0.0) + 2.0 - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            _last[host] = time.monotonic()
            hdrs = {"User-Agent": UA, "Accept": "application/json", "Accept-Encoding": "gzip"}
            body = None
            if data is not None:
                body = json.dumps(data).encode()
                hdrs["Content-Type"] = "application/json"
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=hdrs), timeout=timeout) as r:
                    raw = r.read()
                    if r.headers.get("Content-Encoding") == "gzip":
                        raw = gzip.decompress(raw)
                    _log(host, sp.path, r.status)
                    return json.loads(raw)
            except urllib.error.HTTPError as e:
                _log(host, sp.path, e.code)
                if e.code == 403:
                    _blocked.add(host)
                    raise HostBlocked(host)
                if e.code == 429:
                    time.sleep(90)
                    continue
                if e.code in (500, 502, 503, 504):
                    time.sleep(5)
                    continue
                raise
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                _log(host, sp.path, "neterr")
                time.sleep(5)
                last = e
    raise RuntimeError("giving up " + url[:120])


def download(url, path, timeout=900, tries=3):
    """Binary download (archive files), same host throttle/429/403 rules; one download in flight (called serially). Returns bytes written or None."""
    sp = urllib.parse.urlsplit(url)
    host = sp.netloc
    with _lock:
        hl = _hostlock.setdefault(host, threading.Lock())
    for attempt in range(tries):
        if host in _blocked:
            raise HostBlocked(host)
        with hl:
            wait = _last.get(host, 0.0) + 2.0 - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            _last[host] = time.monotonic()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout) as r, open(str(path) + ".part", "wb") as f:
                n = 0
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b); n += len(b)
            Path(str(path) + ".part").replace(path)
            _log(host, sp.path, 200)
            return n
        except urllib.error.HTTPError as e:
            _log(host, sp.path, e.code)
            if e.code == 403:
                _blocked.add(host)
                raise HostBlocked(host)
            if e.code == 429:
                time.sleep(90)
            else:
                time.sleep(10)
        except Exception:
            _log(host, sp.path, "neterr")
            time.sleep(10)
    return None
