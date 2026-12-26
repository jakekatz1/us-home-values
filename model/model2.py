"""python3 model2.py METRO -> tab2/METRO.est.parquet + a line in tab2/scores.json
Stage 1: home facts and location -> sale price, on every arm's-length sale of the last 5 years.
Comps:   how far recent sales nearby came out above or below stage 1.
Stage 2: adds the county's own value and the home's earlier sale; learned and tested ONLY on sales made after the county's
         valuation date, so the test never rewards a county value that was copied from the sale itself.
All misses are for homes the model hadn't seen (5-fold), with prices brought to Nov 2026 by Zillow's ZIP index."""
import pandas as pd,numpy as np,lightgbm as lgb,json,sys,os,shapely,warnings,gc,time; warnings.filterwarnings("ignore")
from scipy.spatial import cKDTree
Z="zhvi/"
STRICT=bool(os.environ.get("STRICT"))
def rd(g,t):
    d=pd.read_csv(f"{Z}{g}_zhvi_{t}_sm_sa_month.csv"); mc=[c for c in d.columns if c[:2]=="20"]; x=d[mc].astype("float32"); return d,x,mc
dA,xA,MC=rd("Zip","uc_sfrcondo_tier_0.33_0.67"); ZI=dA.RegionName.astype(int).values; ZP={z:i for i,z in enumerate(ZI)}; NM=len(MC)
def al(t): d,x,_=rd("Zip",t); return x.set_axis(d.RegionName.astype(int)).reindex(ZI).reindex(columns=MC).values
A=xA.values; TT={"h":al("uc_sfr_tier_0.33_0.67"),"c":al("uc_condo_tier_0.33_0.67")}; LO=al("uc_sfrcondo_tier_0.0_0.33")[:,-1]; HI=al("uc_sfrcondo_tier_0.67_1.0")[:,-1]
def zcta(lon,lat):
    import shapefile
    if not os.path.exists("tab2/zcta.pkl"):
        r=shapefile.Reader("geo/cb_2020_us_zcta520_500k"); k=[];g=[]
        for s in r.iterShapeRecords(): k.append(int(s.record["ZCTA5CE20"])); g.append(shapely.to_wkb(shapely.geometry.shape(s.shape.__geo_interface__)))
        pd.to_pickle((k,g),"tab2/zcta.pkl")
    k,g=pd.read_pickle("tab2/zcta.pkl"); k=np.array(k); g=shapely.from_wkb(np.array(g,dtype=object)); b=shapely.box(lon.min()-.1,lat.min()-.1,lon.max()+.1,lat.max()+.1); m=shapely.intersects(g,b); k,g=k[m],g[m]; o=np.zeros(len(lon),int); t=shapely.STRtree(g)
    for a in range(0,len(lon),500000): q=t.query(shapely.points(lon[a:a+500000],lat[a:a+500000]),predicate="intersects"); o[a+q[0]]=k[q[1]]
    return o
def index(H):
    """monthly value index per (zip,type) row; gaps filled from the ZIP's all-homes series, then the metro's average shape"""
    key=H.zz.astype(int)*2+(H.typ=="c"); u,inv=np.unique(key.values,return_inverse=True); W=np.array([ZP.get(z,-1) for z in np.unique(H.zz)]); W=W[W>=0]; base=np.nanmean(A[W],0); base=pd.Series(base).ffill().bfill().values; out=np.zeros((len(u),NM),"float32")
    for j,k in enumerate(u):
        z=ZP.get(k//2,-1); s=None
        for M in((TT["c"] if k%2 else TT["h"]),A):
            if z>=0 and np.isfinite(M[z,-1]): s=M[z]; break
        if s is None: s=base
        r=np.nanmedian((s/base)[-24:]); 
        f=np.isfinite(s); s=np.where(f,s,base*(np.nanmean((s/base)[f][:12]) if f.any() else r)); out[j]=s
    return out,inv
def mon(d): return ((d.dt.year-2000)*12+d.dt.month-1).clip(0,NM-1).values
def miss(name,y,p,sc,m=None):
    m=np.ones(len(y),bool) if m is None else m; e=np.abs(np.exp(p-y)-1)[m]
    if m.sum()<60: return
    sc[name]=dict(n=int(m.sum()),miss=round(float(np.median(e))*100,1),w10=round(float((e<.1).mean())*100),w20=round(float((e<.2).mean())*100)); print(f"  {name:34s} n={m.sum():7d} typical miss {np.median(e)*100:5.1f}%  within 10% {(e<.1).mean()*100:3.0f}%  within 20% {(e<.2).mean()*100:3.0f}%",flush=True)
def cv(X,y,w,P,R,K,cat=(),seed=1):
    f=np.random.RandomState(seed).randint(0,K,len(y)); o=np.zeros(len(y)); ms=[]
    for k in range(K): t=f!=k; m=lgb.train(P,lgb.Dataset(X[t],y[t],weight=w[t],categorical_feature=list(cat)),R); o[f==k]=m.predict(X[f==k]); ms.append(m)
    return o,ms
def pred(ms,X):
    o=np.zeros(len(X)); 
    for a in range(0,len(X),300000):
        for m in ms: o[a:a+300000]+=m.predict(X[a:a+300000])/len(ms)
    return o
PM=dict(objective="huber",alpha=.35,learning_rate=.07,num_leaves=127,min_child_samples=40,feature_fraction=.6,bagging_fraction=.8,bagging_freq=1,lambda_l2=5,verbose=-1,num_threads=2,max_bin=127)
def comps(H,tr,res,age,qi,self_,k=16):
    """nearest recent sales of the same kind (house/condo): weighted average of their gap from stage 1"""
    kx=np.cos(np.radians(H.lat.median()))*111.3; xy=np.column_stack([H.lon.values*kx,H.lat.values*111.3]); c=(H.typ=="c").values; sq=np.log(H.sq.values.astype(float)); o=np.zeros(len(qi)); dd=np.zeros(len(qi))
    for g in(0,1):
        a=np.nonzero(c[tr]==g)[0]; b=np.nonzero(c[qi]==g)[0]
        if len(a)<100 or not len(b): continue
        t=cKDTree(xy[tr[a]]); 
        for s in range(0,len(b),200000):
            bb=b[s:s+200000]; d,i=t.query(xy[qi[bb]],k=k+1,workers=2); j=a[i]; w=np.exp(-age[j]/20)/(d+.06); ds=np.abs(sq[tr[j]]-sq[qi[bb]][:,None]); w*=np.exp(-np.nan_to_num(ds,nan=.3)*1.5)
            if self_: w[tr[j]==qi[bb][:,None]]=0
            r=np.clip(res[j],-.6,.6); o[bb]=(w*r).sum(1)/(w.sum(1)+.35*np.median(w.sum(1))); dd[bb]=d[:,min(5,k)]
    return o,dd
def tiers(v): q=np.quantile(v,[.05,.35,.65,.95]); return np.array([v[(v>=q[i])&(v<=q[i+1])].mean() for i in range(3)])
def mid(v): q=np.quantile(v,[.35,.65]); return v[(v>=q[0])&(v<=q[1])].mean()
def calib(H,e,it=2):
    e=e.copy(); typ=H.typ.values; o=np.argsort(H.zz.values,kind="stable"); zs,st=np.unique(H.zz.values[o],return_index=True); gaps=[]
    for z,s,t in zip(zs,st,[*st[1:],len(H)]):
        j=ZP.get(z,-1)
        if j<0: continue
        i=o[s:t]; h=i[typ[i]=="h"]; c=i[typ[i]=="c"]; m=i[typ[i]=="m"]; hc=i[typ[i]!="m"]
        if len(hc)<150: continue
        gaps.append(np.log(mid(e[hc])/A[j,-1])) if np.isfinite(A[j,-1]) else 0
        for _ in range(it):
            for g,T in((h,TT["h"]),(c,TT["c"])):
                if len(g)>=80 and np.isfinite(T[j,-1]):
                    a=np.clip(T[j,-1]/mid(e[g]),.75,1.33); e[g]*=a
                    if g is h: e[m]*=a
            t0=np.log(tiers(e[hc])); d=np.log(np.array([LO[j],A[j,-1],HI[j]]))-t0
            if np.isfinite(d[1]): d=np.clip(np.where(np.isfinite(d),d,d[1]),-.3,.3); e[i]*=np.exp(np.interp(np.log(e[i]),np.maximum.accumulate(t0+np.array([0,1e-3,2e-3])),d))
    return e,np.array(gaps)
def run(n):
    t0=time.time(); H=pd.read_parquet(f"tab2/{n}.parquet"); S=pd.read_parquet(f"tab2/{n}.s.parquet"); sc={}; print("==",n,len(H),len(S),flush=True)
    zc=zcta(H.lon.values,H.lat.values); zp=H["zip"].values; H["zz"]=np.where(np.isin(zp,ZI),zp,np.where(np.isin(zc,ZI),zc,np.where(zp>0,zp,zc)))
    I,inv=index(H); H["znow"]=I[inv,-1]; row=pd.Series(np.arange(len(H)),index=H.id.values); S["r"]=S.id.map(row).values; S["m"]=mon(S.date); S["pn"]=S.price.values*I[inv[S.r.values],-1]/I[inv[S.r.values],S.m.values]; S["y"]=np.log(S.pn/H.znow.values[S.r.values]); S["age"]=NM-1-S.m
    S=S[(S.y>-2.2)&(S.y<3.2)].sort_values(["r","date"]).reset_index(drop=True); S["clean"]=S.date.values>H.vd.values[S.r.values]+np.timedelta64(45,"D")
    # flips and re-recorded deeds: two sales within 6 months that differ a lot -> keep the later one
    nx=(S.r.shift(-1)==S.r); gap=(S.date.shift(-1)-S.date).dt.days; S=S[~(nx&(gap<200))].reset_index(drop=True)
    if STRICT:
        cd=S[S.clean].date; cut=cd.quantile(.75); hold=S[S.clean&(S.date>cut)].drop_duplicates("r",keep="last"); S=S[S.date<=cut].reset_index(drop=True)
    S["pr"]=S.groupby("r").y.shift(1); S["pa"]=S.m-S.groupby("r").m.shift(1)
    g=[H.zz.values,H.typ.values]; F=pd.DataFrame(index=H.index); F["t"]=H.typ.map({"h":0,"c":1,"m":2})
    for c in("yb","lot","sq","bd","ba","un","st","stack","lon","lat"): F[c]=H[c]
    for c in H.columns:
        if c[:2]=="x_": F[c]=H[c]
    F["lz"]=np.log(H.znow); med=lambda c:H.groupby(g)[c].transform("median"); F["rsq"]=np.log(H.sq/med("sq")); F["rlot"]=np.log(H.lot/med("lot")); F["ryb"]=H.yb-med("yb"); F["far"]=H.sq/H.lot; kx=.7; F["u1"]=H.lon*.8+H.lat; F["u2"]=H.lon*.8-H.lat
    F=F.dropna(axis=1,how="all"); FX=F.values.astype("float32"); names=list(F.columns); del F; gc.collect()
    T=S[S.age<=60].drop_duplicates("r",keep="last") if len(S)>400000 else S[S.age<=60]; T=T.reset_index(drop=True)
    if len(T)>330000: T=T.sample(330000,random_state=2,weights=np.exp(-T.age/30)).reset_index(drop=True)
    r=T.r.values; y=T.y.values; w=np.exp(-T.age.values/30.); o1,_=cv(FX[r],y,w,PM,120,3); ok=np.abs(o1-y)<.7; print("  dropped as not market sales",round(1-ok.mean(),3),flush=True); T=T[ok].reset_index(drop=True); r,y,w=T.r.values,T.y.values,w[ok]
    o1,ms=cv(FX[r],y,w,PM,420 if len(T)>40000 else 260,3); p1=pred(ms,FX); p1s=p1.copy(); ls=T.drop_duplicates("r",keep="last"); p1s[ls.r.values]=o1[ls.index.values]; del ms; gc.collect()
    res=y-o1; ca,da=comps(H,r,res,T.age.values,np.arange(len(H)),True); 
    av=H.av.values.astype(float); rav=np.log(av/H.znow.values); avl=np.log(H.avl.values/H.znow.values); shr=H.avl.values/av; psf=np.log(av/H.sq.values)
    # stage 2
    C=S[S.clean&(S.age<=60)]; C=C[np.abs(C.y-p1s[C.r.values])<.75].drop_duplicates("r",keep="last").reset_index(drop=True); hasav=np.isfinite(rav[C.r.values]).mean()>.5
    if n=="sd" or not hasav: C=T.copy(); C["clean"]=True; rav[:]=np.nan
    multi=C.pr.notna().mean()>.12; print("  clean sales",len(C),"county value",hasav,"earlier sales known",round(C.pr.notna().mean(),2),flush=True)
    lastS=S.drop_duplicates("r",keep="last").set_index("r"); pr=np.full(len(H),np.nan); pa=np.full(len(H),np.nan); pr[lastS.index.values]=lastS.y.values; pa[lastS.index.values]=lastS.age.values
    if "prior" in H and not STRICT: # San Diego: Prop 13 assessed value -> what the owner paid, for homes without a recovered round price
        k=np.nonzero(np.isnan(pr)&H.prior.notna().values)[0]; q=mon(H.priord.iloc[k]); pr[k]=np.log(H.prior.values[k]*I[inv[k],-1]/I[inv[k],q]/H.znow.values[k]); pa[k]=NM-1-q
    def X2(r,prv,pag):
        cp,dn=ca[r],da[r]; b=[p1s[r],cp,dn,p1s[r]+cp,rav[r],rav[r]-p1s[r],rav[r]-p1s[r]-cp,avl[r],shr[r],psf[r]]
        if multi: b+=[prv,pag,prv-p1s[r]-cp]
        return np.column_stack(b+[FX[r][:,[names.index(q) for q in("t","yb","sq","lot","lon","lat","lz","rsq") if q in names]]]).astype("float32")
    P2={**PM,"learning_rate":.05,"num_leaves":31,"min_child_samples":60,"feature_fraction":.7}; X=X2(C.r.values,C.pr.values,C.pa.values); y2=C.y.values; w2=np.exp(-C.age.values/40.); wt=np.array(["m" if t=="m" else t for t in H.typ.values[C.r.values]])
    o2,ms=cv(X,y2,w2,P2,320 if len(C)>15000 else 200,5)
    miss("county value alone",y2,np.nan_to_num(rav[C.r.values]+np.nanmedian(y2-rav[C.r.values]),nan=0),sc,np.isfinite(rav[C.r.values])); miss("stage 1",y2,p1s[C.r.values],sc); miss("final",y2,o2,sc); [miss("   final "+t,y2,o2,sc,H.typ.values[C.r.values]==t) for t in "hcm"]
    E=np.zeros(len(H)); 
    for a in range(0,len(H),300000): q=np.arange(a,min(a+300000,len(H))); E[q]=pred(ms,X2(q,pr[q],pa[q]))
    if not multi: # own earlier sale, weight fades with age (curve learned where homes have two or more sales)
        k=np.nonzero(np.isfinite(pr))[0]; dlt=pr[k]-E[k]; W=.55*np.exp(-pa[k]/45); W*=np.exp(-(np.abs(dlt)/.35)**2); E[k]+=W*dlt
    if STRICT:
        e=E[hold.r.values]; k=np.abs(hold.y.values-e)<.75; print("STRICT",n,"sales after",cut.date(),"left out share",round(1-k.mean(),3)); miss("strict: later sales, never used",hold.y.values[k],e[k],sc); [miss("   "+t,hold.y.values[k],e[k],sc,H.typ.values[hold.r.values[k]]==t) for t in "hcm"]; return
    raw=np.exp(E)*H.znow.values; cal,gaps=calib(H,raw); f=np.log(cal/raw); print("  model vs Zillow's typical home, by ZIP: median gap",f"{np.median(np.abs(gaps))*100:.1f}%","bias",f"{np.median(gaps)*100:+.1f}%")
    sc["zip_gap"]=round(float(np.median(np.abs(gaps)))*100,1); sc["zip_bias"]=round(float(np.median(gaps))*100,1)
    rr=C.r.values
    for s in(.5,1.): miss(f"after matching Zillow x{s}",y2,o2+s*f[rr],sc)
    new=C.age.values<=12; best=1. ; 
    for t,l in(("h","houses"),("c","condos"),("m","2-4 units")): miss("houses/condos/2-4: "+l,y2,o2+f[rr],sc,H.typ.values[rr]==t)
    H["est"]=cal; H["raw"]=raw; H[["id","typ","lon","lat","zz","sq","yb","bd","stack","znow","est","raw","av"]].to_parquet(f"tab2/{n}.est.parquet"); C.assign(o2=o2,f=f[rr],typ=H.typ.values[rr],zz=H.zz.values[rr])[["id","date","price","y","o2","f","typ","zz"]].to_parquet(f"tab2/{n}.oof.parquet")
    j=json.load(open("tab2/scores.json")) if os.path.exists("tab2/scores.json") else {}; j[n]=sc; json.dump(j,open("tab2/scores.json","w"),indent=1); print("  took",round(time.time()-t0),"s",flush=True)
if __name__=="__main__":
    for n in sys.argv[1:]:
        try: run(n)
        except Exception as e:
            import traceback; traceback.print_exc(); print(n,"FAILED",flush=True)
