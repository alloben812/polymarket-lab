"""Rate-limited GET helper (round2/COMMON.md): UA research-probe/1.0, >= 2.05 s between requests per host, 429 -> pause 90 s, 403 -> final for the host (raises).
Every request is logged to data/r02_sports_postgame_bid/requests.log (time, host, path tail, status, bytes). Cross-process spacing per host via a lock file."""
import subprocess, time, os, urllib.parse, fcntl
UA = "research-probe/1.0"
D = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../data/r02_sports_postgame_bid/"))
LOG = D + "/requests.log"
_blocked = set()

class Forbidden(Exception):
    pass

def get(url, out=None, timeout=120, tries=3):
    host = urllib.parse.urlparse(url).netloc
    if host in _blocked:
        raise Forbidden(host)
    for a in range(tries):
        with open(f"{D}/.host_{host}.lock", "a+") as lk:   # spacing between requests of this host, also across my own processes
            fcntl.flock(lk, fcntl.LOCK_EX)
            lk.seek(0); s = lk.read().strip()
            last = float(s) if s else 0.0
            w = 2.05 - (time.time() - last)
            if w > 0:
                time.sleep(w)
            lk.seek(0); lk.truncate(); lk.write(str(time.time())); lk.flush()
            fcntl.flock(lk, fcntl.LOCK_UN)
        cmd = ["curl", "-s", "-L", "--compressed", "-A", UA, "--max-time", str(timeout), "-w", "\n%{http_code}"]
        if out:
            cmd = ["curl", "-s", "-L", "-A", UA, "--max-time", str(timeout), "-o", out, "-w", "%{http_code}"]
        r = subprocess.run(cmd + [url], capture_output=True, text=(out is None))
        if out:
            code = r.stdout.decode().strip(); body = None
        else:
            body, _, code = r.stdout.rpartition("\n")
        with open(LOG, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\t{host}\t{url.split('?')[0][-70:]}\t{code}\t{len(body) if body else (os.path.getsize(out) if out and os.path.exists(out) else 0)}\n")
        if code == "403":
            _blocked.add(host)
            raise Forbidden(host)
        if code == "429":
            time.sleep(90); continue
        if code == "200":
            return body if out is None else out
        if code in ("404", "400", "410"):
            return None
        time.sleep(3 + 5 * a)
    return None
