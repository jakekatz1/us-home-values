"""Match each ZIP's spread of estimates to Zillow's published averages, then score against individual Zestimates."""
from train import *
import json,warnings; warnings.filterwarnings("ignore")
LO,HI=zhvi("uc_sfrcondo_tier_0.0_0.33"),zhvi("uc_sfrcondo_tier_0.67_1.0")
def tiers(v): 
    q=np.quantile(v,[.05,.35,.65,.95]); return [v[(v>=q[i])&(v<=q[i+1])].mean() for i in range(3)]
def score(c,D,show=True):
    """before: how far the model's own ZIP averages are from Zillow's"""
    r=[]
    for z,g in D[D.typ!="m"].groupby("zz"):
        if z not in ALL.index or z not in LO.index or z not in HI.index or len(g)<150: continue
        t=tiers(g.est.values); r.append((z,len(g),*[a/b.loc[z].iloc[-1]-1 for a,b in zip(t,(LO,ALL,HI))]))
    r=pd.DataFrame(r,columns=["z","n","lo","mid","hi"]).dropna()
    if show: print(f"{c}: {len(r)} ZIPs; average gap from Zillow's ZIP figure low/mid/high:",*(f"{r[k].abs().median()*100:.1f}%" for k in("lo","mid","hi")),"| bias",*(f"{r[k].median()*100:+.1f}%" for k in("lo","mid","hi")),flush=True)
    return r
def calibrate(D,shr=1.0):
    est=D.est.values.copy(); idx=np.arange(len(D))
    cty={}
    for z in np.unique(D.zz.values):
        m=(D.zz.values==z); h=m&(D.typ.values!="m")
        if h.sum()<150 or z not in ALL.index: continue
        t=np.log(tiers(est[h])); g=[np.log(b.loc[z].iloc[-1]) if z in b.index and b.loc[z].iloc[-1]>0 else np.nan for b in(LO,ALL,HI)]
        d=np.array(g)-t
        if np.isnan(d[1]): continue
        d=np.where(np.isnan(d),d[1],d)*shr; x=np.maximum.accumulate(t+np.array([0,1e-3,2e-3]))
        est[m]*=np.exp(np.interp(np.log(est[m]),x,d))
    return est
