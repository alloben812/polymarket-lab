"""Compare audit market list with the author's for the pulled windows. usage: cmp_markets.py <author markets.parquet> <audit markets.parquet>"""
import sys, pyarrow.parquet as pq, pandas as pd, collections
A = pq.read_table(sys.argv[1]).to_pandas(); B = pq.read_table(sys.argv[2]).to_pandas()
days = sorted(set(pd.to_datetime(B.end_ms, unit="ms").dt.strftime("%Y-%m-%d")))
def inwin(df, typecol, hitset):
    d = pd.to_datetime(df.end_ms, unit="ms"); day = d.dt.strftime("%Y-%m-%d"); h = d.dt.hour
    ishit = df[typecol].isin(hitset)
    return day.isin(days) & ((~ishit & (h >= 14) & (h < 18)) | ishit)
A2 = A[inwin(A, "type", {"dip", "reach"})]; B2 = B[inwin(B, "cls", {"dip", "reach"})]
sa, sb = set(A2.cid), set(B2.cid)
print("author", len(sa), "audit", len(sb), "common", len(sa & sb))
print("only author:", collections.Counter(A2[A2.cid.isin(sa - sb)].type), A2[A2.cid.isin(sa - sb)].slug.head(10).tolist())
ob = B2[B2.cid.isin(sb - sa)]
print("only audit:", collections.Counter(zip(ob.cls, ob.asset)), ob.slug.head(12).tolist())
m = A2.merge(B2, on="cid")
print("outcome agree", ((m.result0 == m.won_yes) | (m.result0.isna() & m.won_yes.isna())).sum(), "of", len(m))
print("close agree", (m.close_ms_x == m.close_ms_y).sum(), "end agree", (m.end_ms_x == m.end_ms_y).sum())
print("author in_archive col for only-audit:", A[A.cid.isin(sb - sa)].shape)
