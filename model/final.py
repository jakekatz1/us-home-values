"""Final value for every home -> one record per building for the map (web/*.bin) and dots."""
from tune import *
import os
P,K=cases(); K["typ"]=[P[c].typ.values[r] for c,r in zip(K.c,K.row)]; H=K[K.typ!="m"]
for D in P.values(): D["e2"]=cal2(D,(np.exp(D.pred)*D.znow).values,bd=False)
b=fitz(P,H[H.half==0],"e2")
stats={}; os.makedirs("web",exist_ok=True); RB=[];RO=[];dots=[]; tot=0
fb=open("web/rec.bin","wb")
for c,D in P.items():
    D["v"]=cal2(D,D.e2.values*np.exp(feats(D,D.e2.values)@b),bd=False); D["hv"]=D.v
    ok=np.isfinite(D.v.values)&(D.v.values>20000); big=(D.typ=="m")&((D.un>4)|((D.sq.isna()|(D.un<=1))&(D.farea>3600))|(D.farea>7000)); ok&=~big.values
    ok&=~((D.nb.values==0))
    v=np.clip(D.v.values,2e4,1.2e8); rough=np.isin(c,["scc","sm","mar"])|((c=="ala")|D.sq.isna().values)
    t=D.t.values.astype(int)
    o=pd.read_parquet(f"tab/{c}.3.parquet",columns=["id"]).id.values
    if len(o)!=len(D):  # rows were dropped for these counties: map old row -> new
        assert c in("scc","sm","mar"); mp=np.full(len(o),-1); mp[D.index.values]=np.arange(len(D))
    else: mp=np.arange(len(o))
    B=np.load(f"tab/{c}.bld.npz"); pi=mp[B["pi"]]; bi=B["bi"]; k=(pi>=0); pi,bi=pi[k],bi[k]; k=ok[pi]; pi,bi=pi[k],bi[k]
    nB=len(B["area"]); 
    # one record per building: median unit value, number of homes on it
    od=np.lexsort((v[pi],bi)); pi,bi=pi[od],bi[od]; u,s,n=np.unique(bi,return_index=True,return_counts=True); midr=pi[s+n//2]
    A=B["area"][u]; keep=A>28; u,midr,n=u[keep],midr[keep],n[keep]; A=A[keep]
    # main building of its lot gets the dot
    od=np.lexsort((-A,midr)); first=np.ones(len(od),bool); first[1:]=midr[od][1:]!=midr[od][:-1]; main=np.zeros(len(od),bool); main[od[first]]=True
    vk=np.maximum(1,np.round(v[midr]/1000)).astype(np.int64); vk=np.where(vk>=1000,np.round(vk/10)*10,vk).astype(np.int64)
    sq=np.nan_to_num(D.sq.values[midr]); bd=np.nan_to_num(D.bd.values[midr]) if "bd" in D else np.zeros(len(u))
    idv=(vk<<23)|(rough[midr].astype(np.int64)<<22)|(t[midr].astype(np.int64)<<20)|(np.minimum(n,127).astype(np.int64)<<13)|(np.clip(bd,0,7).astype(np.int64)<<10)|np.clip(np.round(sq/20),0,1023).astype(np.int64)
    off=B["off"]; XY=B["xy"]; ln=(off[u+1]-off[u]).astype(np.int32)
    idx=np.repeat(off[u],ln)+np.arange(ln.sum())-np.repeat(np.concatenate([[0],np.cumsum(ln)[:-1]]),ln)
    np.array([len(u)],"<i8").tofile(fb); idv.astype("<i8").tofile(fb); ln.tofile(fb); XY[idx].astype("<i4").tofile(fb)
    dots.append((B["cx"][u][main],B["cy"][u][main],v[midr][main],np.sqrt(A[main]/np.pi),rough[midr][main]))
    hc=(D.typ!="m").values&ok; stats[c]=dict(name=CO[c],homes=int(ok.sum()),buildings=len(u),median=float(np.median(v[hc]))); print(c,stats[c],flush=True)
    D[["id","typ","zz","v","lon","lat","sq","yb"]].to_parquet(f"web/{c}.final.parquet")
fb.close(); np.savez("web/dots.npz",*[np.concatenate(z) for z in zip(*dots)]); json.dump(stats,open("web/stats.json","w"))
print("coefs",b.tolist()); print("HIDDEN, all types excluded m"); show(P,H,"v",1); score_=[score(c,D.assign(est=D.v)) for c,D in P.items()]
