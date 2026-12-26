from calib import *
import re,sys
SH=json.load(open("shots.json")); WB=json.load(open("web.json"))
def norm(a): return re.sub(r"[^0-9A-Z]","",str(a).upper())
def cases():
    """every individual Zestimate we have, on its home: [set, county, row, value, half]"""
    P={}; out=[]
    for c in CO:
        try: D=pd.read_parquet(f"tab/{c}.4.parquet")
        except FileNotFoundError: continue
        P[c]=D
    base={}
    for c in {s[1] for s in SH}:
        if c not in P: continue
        o=pd.read_parquet(f"tab/{c}.3.parquet",columns=["id"]).id.values; pos={i:k for k,i in enumerate(P[c].id.values)}; pos2={}
        for nm,cc,x,y,v,ids in SH:
            if cc!=c: continue
            rows=[pos[o[i]] for i in ids if o[i] in pos]
            if len(rows)==1: out.append((nm,c,rows[0],v))
    for c,z,a,v,ids in WB:
        if c not in P or len(ids)!=1: continue
        pos={norm(i):k for k,i in enumerate(P[c].id.values)}; r=pos.get(norm(ids[0]))
        if r is None: continue
        s=SFR if z in SFR.index else ALL; v2=v*s.loc[z].iloc[-1]/s.loc[z].iloc[M.index("2022-01-31")]
        out.append(("web",c,r,v2))
    K=pd.DataFrame(out,columns=["set","c","row","zest"]); K["half"]=np.random.RandomState(7).randint(0,2,len(K)); return P,K
def own(D,w0,tau):
    """homes that sold recently lean on their own sale price, carried to today"""
    w=np.where(D.age>=0,w0*np.exp(-np.maximum(D.age,0)/tau),0); r=np.log(np.where(D.pnow>0,D.pnow,1)/D.est); w=np.where(np.abs(r)<.6,w,0); return D.est*np.exp(w*r)
def show(P,K,col,half=None):
    for s,g in K.groupby(np.where(K.set=="web","web "+K.c,K.set)):
        if half is not None: g=g[g.half==half]
        e=np.array([P[c][col].values[r] for c,r in zip(g.c,g.row)])/g.zest.values-1; t=np.array([P[c].typ.values[r] for c,r in zip(g.c,g.row)])
        print(f"  {s:12s} n={len(g):3d} median miss {np.median(np.abs(e))*100:5.1f}%  bias {np.median(e)*100:+5.1f}%  within20% {np.mean(np.abs(e)<.2)*100:3.0f}%  types {dict(zip(*np.unique(t,return_counts=True)))}")
    e=np.array([P[c][col].values[r] for c,r in zip(K.c,K.row)])/K.zest-1; k=np.ones(len(K),bool) if half is None else K.half==half; print(f"  ALL {k.sum()} median miss {np.median(np.abs(e[k]))*100:.1f}% within10% {np.mean(np.abs(e[k])<.1)*100:.0f}% within20% {np.mean(np.abs(e[k])<.2)*100:.0f}% bias {np.median(e[k])*100:+.1f}%")
if __name__=="__main__":
    P,K=cases()
    for c,D in P.items(): D["est"]=np.exp(D.pred)*D.znow; D["e0"]=D.est; score(c,D)
    print("raw"); show(P,K,"e0")
    for c,D in P.items(): D["est"]=calibrate(D); D["e1"]=D.est; score(c,D)
    print("after ZIP calibration"); show(P,K,"e1")
    for w in(.4,.6,.8):
        for tau in(24,60):
            for D in P.values(): D["e2"]=own(D,w,tau)
            K1=K[K.half==0]; e=np.array([P[c].e2.values[r] for c,r in zip(K1.c,K1.row)])/K1.zest-1; print("own-sale weight",w,tau,"tuning half miss",round(np.median(np.abs(e))*100,2))
