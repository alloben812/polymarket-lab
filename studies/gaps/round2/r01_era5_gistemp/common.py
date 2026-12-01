"""Shared helpers for RND2-01 (see protocol.md, NOTES_IMPL.md). One request per 2 s per host, UA research-probe/1.0."""
import json, time, urllib.parse, urllib.request, urllib.error, os, gzip, hashlib
ROOT = "/home/user/polymarket-lab"
DATA = ROOT + "/data/r01_era5_gistemp"
OUT = ROOT + "/studies/gaps/round2/r01_era5_gistemp/out"
UA = "research-probe/1.0"
_last = {}
LOG = DATA + "/request_log.tsv"

def get(url, params=None, tries=4):
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params, doseq=True)
    host = urllib.parse.urlsplit(url).netloc
    for k in range(tries):
        w = _last.get(host, 0) + 2.0 - time.monotonic()
        if w > 0:
            time.sleep(w)
        _last[host] = time.monotonic()
        code = None
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                code = r.status
                body = r.read()
            with open(LOG, "a") as f:
                f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\t{host}\t{code}\n")
            return json.loads(body)
        except urllib.error.HTTPError as e:
            code = e.code
            with open(LOG, "a") as f:
                f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\t{host}\t{code}\n")
            if code == 429:
                time.sleep(90); continue
            if code == 403:
                raise
            if code >= 500:
                time.sleep(5); continue
            raise
        except Exception:
            with open(LOG, "a") as f:
                f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\t{host}\tERR\n")
            time.sleep(5)
    raise RuntimeError("failed " + url)
