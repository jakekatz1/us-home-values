import gzip,json,glob,pandas as pd
def L(n):
    o=[];k=None
    for f in sorted(glob.glob(f"raw2/{n}/*.json.gz")):
        d=json.load(gzip.open(f))
        if isinstance(d,dict): k=d["k"] if len(d["k"])>2 else k; o+=d["r"]
        else: o+=d
    return pd.DataFrame(o,columns=k) if k else pd.DataFrame(o)
