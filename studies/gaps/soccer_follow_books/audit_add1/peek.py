import sys, pickle, numpy as np
e = pickle.load(open(sys.argv[1], "rb"))
for k, v in e.items():
    if isinstance(v, np.ndarray): print(k, v.shape, v[:, :2].tolist() if v.ndim == 2 and v.shape[1] else v[:3])
    elif isinstance(v, list): print(k, "list", len(v), repr(v[0])[:300] if v else "")
    elif isinstance(v, dict): print(k, "dict", len(v), repr(list(v.items())[:1])[:300])
    else: print(k, repr(v)[:200])
