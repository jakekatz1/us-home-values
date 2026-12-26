"""Recover sale prices from assessed values: assessed = price x yearly 2% cap increases, and prices are nearly always round."""
import pandas as pd,numpy as np
F={2021:1.01036,2022:1.02,2023:1.02,2024:1.02,2025:1.02,2026:1.02}
def fac(a,b): # increases applied for rolls a+1..b
    f=1.
    for y in range(a+1,b+1): f*=F.get(y,1.02)
    return f
def rnd(p,tol=2.6,u=500): return np.abs(p-np.round(p/u)*u)<tol
def recover(c,D):
    D["price"]=D["price"].astype(float); n=len(D); yr=D.sd.dt.year.fillna(0).astype(int).values; mo=D.sd.dt.month.fillna(0).astype(int).values
    if c=="son": D.loc[D.price<50000,"price"]=0; return D
    if c in("scc","sm","mar","sol"): return D
    by=yr+(mo>6); p=np.zeros(n); how=np.zeros(n,int); val=D.val.values
    roll=2025 if c=="sf" else 2026
    for shift in (0,1,-1):                       # number of increases since the sale
        f=np.array([fac(b-0,roll) for b in range(0,2032)]) if False else None
        ff=np.ones(n)
        for b in np.unique(by[by>=2019]): ff[by==b]=fac(min(b+shift,roll),roll) if b+shift<=roll else np.nan
        q=val/ff; ok=(p==0)&(yr>=2019)&(by<=roll+0)&rnd(q)&(q>60000)
        if c=="la": ok&=(D.base.values==by)
        p[ok]=np.round(q[ok]/500)*500; how[ok]=shift+2
    D["price"]=p; D["how"]=how; return D
if __name__=="__main__":
    for c in "sf ala ccc nap la son".split():
        D=recover(c,pd.read_parquet(f"tab/{c}.3.parquet")); m=(D.sd>="2019-07-01")
        print(c,"deeds",m.sum(),"priced",(D.price[m]>0).sum(), D[m&(D.price>0)].groupby(D.sd.dt.year).price.agg(["size","median"]).to_dict("index"), D.how.value_counts().to_dict() if "how" in D else "")
