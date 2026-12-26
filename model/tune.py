from cmp import *
BD=[zhvi(f"bdrmcnt_{i}_uc_sfrcondo_tier_0.33_0.67") for i in(1,2,3,4,5)]
def mid(v): q=np.quantile(v,[.35,.65]); return v[(v>=q[0])&(v<=q[1])].mean()
def cal2(D,est,it=3,bd=True):
    """ZIP by ZIP: match Zillow's typical house and typical condo, typical home by bedrooms (part way), then low/middle/high thirds"""
    est=est.copy(); typ=D.typ.values; b=D.bd.values if "bd" in D else np.full(len(D),np.nan); order=np.argsort(D.zz.values,kind="stable"); zs,st=np.unique(D.zz.values[order],return_index=True); en=list(st[1:])+[len(D)]
    for z,s,e in zip(zs,st,en):
        if z not in ALL.index: continue
        i=order[s:e]; h=i[typ[i]=="h"]; c=i[typ[i]=="c"]; mm=i[typ[i]=="m"]; hc=i[typ[i]!="m"]
        if len(hc)<150: continue
        for k in range(it):
            f={}
            for g,T in((h,SFR),(c,CND)):
                if len(g)>=80 and z in T.index and T.loc[z].iloc[-1]>0:
                    a=T.loc[z].iloc[-1]/mid(est[g]); est[g]*=a
                    if g is h: est[mm]*=a
            if bd:
                for n,T in enumerate(BD,1):
                    g=hc[(b[hc]==n) if n<5 else (b[hc]>=5)]
                    if len(g)>=60 and z in T.index and T.loc[z].iloc[-1]>0: est[g]*=np.clip(T.loc[z].iloc[-1]/mid(est[g]),.7,1.4)**.5
            t=np.log(tiers(est[hc])); g=np.array([np.log(B.loc[z].iloc[-1]) if z in B.index and B.loc[z].iloc[-1]>0 else np.nan for B in(LO,ALL,HI)]); d=g-t
            if np.isnan(d[1]): continue
            d=np.where(np.isnan(d),d[1],d); est[i]*=np.exp(np.interp(np.log(est[i]),np.maximum.accumulate(t+np.array([0,1e-3,2e-3])),d))
    return est
def feats(D,e):
    v=D.val.values; r=np.where(v>20000,np.log(np.maximum(v,1)/e),np.nan); has=~np.isnan(r); r=np.nan_to_num(r)
    zr=np.log(e/D.znow.values)
    return np.column_stack([has*np.clip(r,-.9,.35),has*np.clip(r+.9,-2,0),has*1.,np.clip(zr,-1,1)*(~has)])
def fitz(P,K,col,lam=3.):
    X=[];y=[]
    for c,g in K.groupby("c"):
        D=P[c].iloc[g.row.values]; X.append(feats(D,D[col].values)); y.append(np.log(g.zest.values/D[col].values))
    X=np.concatenate(X);y=np.concatenate(y); w=np.ones(len(y)); b=np.zeros(X.shape[1])
    for _ in range(30): # robust ridge
        A=X.T@(X*w[:,None])+lam*np.eye(X.shape[1]); b=np.linalg.solve(A,X.T@(w*y)); r=np.abs(y-X@b); w=1/np.maximum(r,.08); w/=w.mean()
    return b
if __name__=="__main__":
    P,K=cases()
    K["typ"]=[P[c].typ.values[r] for c,r in zip(K.c,K.row)]; H=K[K.typ!="m"]; print("tags on houses/condos",len(H))
    for c,D in P.items(): D["e0"]=np.exp(D.pred)*D.znow; D["est"]=calibrate(D.assign(est=D.e0)); D["e1"]=D.est; D["e2"]=cal2(D,D.e0.values,bd=False); D["e3"]=cal2(D,D.e0.values,bd=True)
    for col in("e0","e1","e2","e3"): print(col); show(P,H,col,0)
    for col in("e2","e3"):
        b=fitz(P,H[H.half==0],col); print("coefs",col,b.round(3))
        for c,D in P.items(): D["x"]=D[col]*np.exp(feats(D,D[col].values)@b); D[col+"z"]=cal2(D,D.x.values,bd=col=="e3")
        for q in("x",col+"z"): print("tuning half",q); show(P,H,q,0)
        print("HIDDEN half",col,"->",col+"z"); show(P,H,col,1); show(P,H,col+"z",1)
