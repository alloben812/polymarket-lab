"""Archive hour tags 2026-08-18T00..2026-11-30T23 ordered by sha1(tag) (protocol: Samples, lead 1)."""
import datetime as dt, hashlib

def all_tags():
    d0 = dt.datetime(2026, 8, 18, tzinfo=dt.timezone.utc)
    return [(d0 + dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H") for i in range(105 * 24)]

def ordered_tags():
    return sorted(all_tags(), key=lambda t: hashlib.sha1(t.encode()).hexdigest())

def tag_ts(tag):
    return int(dt.datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp())

if __name__ == "__main__":
    o = ordered_tags()
    print(len(o), o[:10])
