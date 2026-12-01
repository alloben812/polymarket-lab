"""Rate-limited GET helper (round2/COMMON.md): UA research-probe/1.0, >= 2 s between requests per host, 429 -> pause 90 s,
403 -> final for the host (raises). Every request is logged to data/r04_monthly_precipitation/requests.log (host, status, bytes)."""
import subprocess, time, json, sys, os, urllib.parse
UA = "research-probe/1.0"
LOG = "/home/user/polymarket-lab/data/r04_monthly_precipitation/requests.log"
_last = {}
_blocked = set()

class Forbidden(Exception):
    pass

def get(url, out=None, timeout=120, tries=3):
    host = urllib.parse.urlparse(url).netloc
    if host in _blocked:
        raise Forbidden(host)
    for a in range(tries):
        w = 2.05 - (time.time() - _last.get(host, 0))
        if w > 0:
            time.sleep(w)
        _last[host] = time.time()
        cmd = ["curl", "-s", "-L", "--compressed", "-A", UA, "--max-time", str(timeout), "-w", "\n%{http_code}"]
        if out:
            cmd = ["curl", "-s", "-L", "-A", UA, "--max-time", str(timeout), "-o", out, "-w", "%{http_code}"]
        r = subprocess.run(cmd + [url], capture_output=True, text=(out is None))
        if out:
            code = r.stdout.decode().strip(); body = None
        else:
            body, _, code = r.stdout.rpartition("\n")
        with open(LOG, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\t{host}\t{url.split('?')[0][-60:]}\t{code}\t{len(body) if body else (os.path.getsize(out) if out and os.path.exists(out) else 0)}\n")
        if code == "403":
            _blocked.add(host)
            raise Forbidden(host)
        if code == "429":
            time.sleep(90); continue
        if code == "200":
            return body if out is None else out
        if code in ("404","400","410"):
            return None
        time.sleep(3 + 5 * a)
    return None
