import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sys, pickle, os, glob
import extio
D = sys.argv[1]
for p in sorted(glob.glob(f"{D}/ext/*.pkl")):
    d = pickle.load(open(p, "rb"))
    q = p[:-4] + ".npz"
    extio.save(q, d)
    e = extio.load(q)
    assert e["pc"].shape == d["pc"].shape and e["sn"].shape == d["sn"].shape and e["bba"].shape == d["bba"].shape
    assert abs(e["pc"][3] - d["pc"][3]).max() < 1e-9 if d["pc"].shape[1] else True
    os.remove(p)
    print(os.path.basename(p), os.path.getsize(q), flush=True)
