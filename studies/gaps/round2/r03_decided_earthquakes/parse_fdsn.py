"""Parse the FDSN QuakeML pull into data/r03_decided_earthquakes/events.csv (one row per event) and magnitudes.csv (all magnitudes)."""
import sys, csv
import xml.etree.ElementTree as ET
NS = {"b": "http://quakeml.org/xmlns/bed/1.2"}
SRC = "/home/user/polymarket-lab/data/r03_decided_earthquakes/fdsn_all_mags.xml"
OUT = "/home/user/polymarket-lab/data/r03_decided_earthquakes/"
root = ET.parse(SRC).getroot()
ev_rows, mag_rows = [], []
def tx(e, path):
    x = e.find(path, NS)
    return x.text if x is not None else ""
for ev in root.iter("{%s}event" % NS["b"]):
    eid = ev.get("{http://anss.org/xmlns/catalog/0.1}eventid")
    desc = ""
    for d in ev.findall("b:description", NS):
        if tx(d, "b:type") == "earthquake name":
            desc = tx(d, "b:text")
    pref_o = tx(ev, "b:preferredOriginID"); pref_m = tx(ev, "b:preferredMagnitudeID")
    orig = {o.get("publicID"): o for o in ev.findall("b:origin", NS)}
    o = orig.get(pref_o) or next(iter(orig.values()))
    t = tx(o, "b:time/b:value"); lon = tx(o, "b:longitude/b:value"); lat = tx(o, "b:latitude/b:value")
    mags = ev.findall("b:magnitude", NS)
    pm = None
    for m in mags:
        row = dict(eid=eid, mag=float(tx(m, "b:mag/b:value")), mtype=tx(m, "b:type"), agency=tx(m, "b:creationInfo/b:agencyID"),
                   created=tx(m, "b:creationInfo/b:creationTime"), is_pref=int(m.get("publicID") == pref_m))
        mag_rows.append(row)
        if row["is_pref"]:
            pm = row
    if pm is None:
        pm = mag_rows[-1]
    ev_rows.append(dict(eid=eid, origin=t, lat=lat, lon=lon, place=desc, pref_mag=pm["mag"], pref_type=pm["mtype"],
                        n_mags=len(mags), status=tx(ev, "b:creationInfo/b:version"), origin_created=tx(o, "b:creationInfo/b:creationTime")))
for name, rows in (("events.csv", ev_rows), ("magnitudes.csv", mag_rows)):
    with open(OUT + name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print(len(ev_rows), len(mag_rows))
