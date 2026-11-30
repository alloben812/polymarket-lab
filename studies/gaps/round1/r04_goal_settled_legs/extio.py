"""Compact storage of an extract (RND1-04): integer prices (x 10000), float32 sizes, relative times, zip-compressed npz + a small pickle for the rest."""
import numpy as np, pickle, io, os


def save(path, d):
    h0 = d["h0"]
    pc, bba, sn, snl = d["pc"], d["bba"], d["sn"], d["snl"]
    arrs = {
        "pc_ts": (pc[0] - h0).astype(np.int32), "pc_lag": pc[1].astype(np.int32), "pc_a": pc[2].astype(np.int32),
        "pc_p": np.round(pc[3] * 10000).astype(np.uint16), "pc_z": pc[4].astype(np.float32), "pc_b": pc[5].astype(np.uint8), "pc_o": pc[6].astype(np.int64),
        "bba_ts": (bba[0] - h0).astype(np.int32), "bba_lag": bba[1].astype(np.int32), "bba_a": bba[2].astype(np.int32),
        "bba_b": np.round(bba[3] * 10000).astype(np.uint16), "bba_k": np.round(bba[4] * 10000).astype(np.uint16), "bba_o": bba[5].astype(np.int64),
        "sn_ts": (sn[0] - h0).astype(np.int32), "sn_lag": sn[1].astype(np.int32), "sn_a": sn[2].astype(np.int32), "sn_o": sn[3].astype(np.int64),
        "bp": np.round(snl["bp"] * 10000).astype(np.uint16), "bz": snl["bz"].astype(np.float32), "bl": snl["bl"].astype(np.int32),
        "ap": np.round(snl["ap"] * 10000).astype(np.uint16), "az": snl["az"].astype(np.float32), "al": snl["al"].astype(np.int32),
    }
    meta = pickle.dumps({"tag": d["tag"], "h0": h0, "open": d["open"], "res": d["res"], "n_markets": d["n_markets"], "files": d["files"]}, protocol=4)
    arrs["meta"] = np.frombuffer(meta, dtype=np.uint8)
    tmp = path + ".tmp.npz"
    np.savez_compressed(tmp, **arrs)
    os.replace(tmp, path)


def load(path):
    z = np.load(path)
    meta = pickle.loads(z["meta"].tobytes())
    h0 = meta["h0"]
    f = lambda a: a.astype(np.float64)
    pc = np.stack([f(z["pc_ts"]) + h0, f(z["pc_lag"]), f(z["pc_a"]), z["pc_p"] / 10000.0, f(z["pc_z"]), f(z["pc_b"]), f(z["pc_o"])]) if len(z["pc_ts"]) else np.zeros((7, 0))
    bba = np.stack([f(z["bba_ts"]) + h0, f(z["bba_lag"]), f(z["bba_a"]), z["bba_b"] / 10000.0, z["bba_k"] / 10000.0, f(z["bba_o"])]) if len(z["bba_ts"]) else np.zeros((6, 0))
    sn = np.stack([f(z["sn_ts"]) + h0, f(z["sn_lag"]), f(z["sn_a"]), f(z["sn_o"])]) if len(z["sn_ts"]) else np.zeros((4, 0))
    snl = {"bp": z["bp"] / 10000.0, "bz": f(z["bz"]), "bl": z["bl"].astype(np.int64), "ap": z["ap"] / 10000.0, "az": f(z["az"]), "al": z["al"].astype(np.int64)}
    meta.update({"pc": pc, "bba": bba, "sn": sn, "snl": snl})
    return meta
