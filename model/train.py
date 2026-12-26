import pandas as pd,numpy as np,lightgbm as lgb,json,sys
from scipy.spatial import cKDTree
from sales import recover
ZD="zhvi/"
def zt(g,t,key):
    d=pd.read_csv(f"{ZD}{g}_zhvi_{t}_sm_sa_month.csv"); d=d[d.State=="CA"] if g!="Metro" else d; mc=[c for c in d.columns if c[:2]=="20" and c>="2018-12"]; return d.set_index(key)[mc]
def zhvi(t): 
    z=zt("Zip",t,"RegionName"); z.index=z.index.astype(int); return z
ALL,SFR,CND=zhvi("uc_sfrcondo_tier_0.33_0.67"),zhvi("uc_sfr_tier_0.33_0.67"),zhvi("uc_condo_tier_0.33_0.67")
CO={"sf":"San Francisco","sm":"San Mateo","mar":"Marin","ala":"Alameda","scc":"Santa Clara","ccc":"Contra Costa","son":"Sonoma","sol":"Solano","nap":"Napa","la":"Los Angeles"}
CA,CS,CC=(zt("County",t,"RegionName") for t in("uc_sfrcondo_tier_0.33_0.67","uc_sfr_tier_0.33_0.67","uc_condo_tier_0.33_0.67"))
M=list(ALL.columns); MI={m[:7]:i for i,m in enumerate(M)}
def idx(c,zips,typ):
    """monthly index per home: ZIP series of its type (falls back to ZIP all homes, then the county)"""
    nm=CO[c]+" County"; u=np.unique(zips); out=np.zeros((len(zips),len(M)),np.float32)
    for z in u:
        m=zips==z
        for t in("h","c"):
            k=m&((typ=="c")==(t=="c"))
            if not k.any(): continue
            a=(CND if t=="c" else SFR); s=a.loc[z].values if z in a.index else ALL.loc[z].values if z in ALL.index else None
            cs=(CC if t=="c" else CS).loc[nm].values
            if s is None: s=cs
            s=pd.Series(s.astype(float)); s=s.fillna(pd.Series(cs*np.nanmedian(s/cs))); out[k]=s.values
    return out
def load(c):
    D=recover(c,pd.read_parquet(f"tab/{c}.3.parquet")); D["co"]=c
    if "how" in D and c!="ala": D.loc[D.how!=2,"price"]=0
    # condos share a lot: how many homes sit on this spot
    k=D.groupby([D.lon.round(6),D.lat.round(6)]).id.transform("size"); D["stack"]=k
    if c in("scc","sm","mar"):
        D["typ"]=np.where(k>1,"c",np.where(D.occ.isin([1,4,3]),np.where(D.parea<1700,"c","h"),np.where(D.occ==2,np.where(D.parea<4000,"c","m"),"x")))
        D=D[D.typ!="x"]
    D["yb"]=np.where((D.yb<1840)|(D.yb>2026),np.where(D.yfp>0,D.yfp,np.nan),D.yb)
    D["lot"]=np.where(D.lot>200,D.lot,D.parea); D.loc[(D.typ=="c"),"lot"]=np.nan
    s=D.sq.values.astype(float).copy(); s[(s<200)|(s>25000)]=np.nan; D["sq"]=s
    for q in("bd","ba"): D[q]=D[q].replace(0,np.nan)
    D["farea"]=np.where(D.typ=="c",D.farea/np.maximum(D["stack"],1),D.farea)*10.76; D.loc[D.farea<150,"farea"]=np.nan; D["fmax"]*=10.76
    D["hgt"]=D.hgt.replace(0,np.nan); D["zcta"]=D.zcta.astype(int); D["zz"]=np.where(D.zip>90000,D.zip,D.zcta)
    I=idx(c,D.zz.values,D.typ.values); D["znow"]=I[:,-1]
    ym=D.sd.dt.strftime("%Y-%m"); mi=ym.map(MI).fillna(-1).astype(int).values; ok=(mi>=0)&(D.price.values>0)
    pn=np.zeros(len(D)); r=np.arange(len(D)); pn[ok]=D.price.values[ok]*I[r[ok],-1]/I[r[ok],mi[ok]]; D["pnow"]=pn; D["age"]=np.where(ok,len(M)-1-mi,-1)
    for q in("lot","farea","sq"): D["r"+q]=np.log(D[q]/D.groupby(["zcta","typ"])[q].transform("median"))
    D["rbv"]=np.log(D.bv/D.znow); D["zbv"]=np.log(D.bv/D.groupby("zcta").bv.transform("median")); D["rbi"]=np.log(D.bi/D.groupby("zcta").bi.transform("median")); D["bi"]=np.log(D.bi); D["lz"]=np.log(D.znow)
    D["t"]=D.typ.map({"h":0,"c":1,"m":2}); D["far"]=D.sq/D.lot; D["cov"]=D.farea/D.lot
    D["br"]=D.br; D["un"]=D.un.clip(0,20)
    return D
BASE=["t","yb","lot","farea","fmax","nb","hgt","bv","bi","br","lz","rbv","zbv","rbi","rlot","rfarea","cov","stack"]
FULL=BASE+["sq","bd","ba","un","rsq","far","lon","lat"]
P=dict(objective="huber",alpha=.35,learning_rate=.06,num_leaves=160,min_child_samples=40,feature_fraction=.6,bagging_fraction=.8,bagging_freq=1,lambda_l2=5,verbose=-1,num_threads=2)
def clean(D,mx=72):
    T=D[(D.pnow>0)&(D.age<=mx)&(D.typ!="m")|((D.pnow>0)&(D.typ=="m")&(D.un<=4)&(D.age<=mx))]; r=np.log(T.pnow/T.znow)
    return T[(r>-1.9)&(r<2.8)]
def comps(lon,lat,T,res,k=15,own=None,t=None,tt=None):
    """distance-weighted average miss of the nearest recent sales of the same kind"""
    kx=np.cos(np.radians(np.median(lat)))*111.3; out=np.zeros(len(lon))
    for g in(0,1):
        a=(tt==1)==(g==1); b=(t==1)==(g==1)
        if a.sum()<50 or not b.any(): continue
        tr=cKDTree(np.column_stack([T.lon.values[a]*kx,T.lat.values[a]*111.3])); d,i=tr.query(np.column_stack([lon[b]*kx,lat[b]*111.3]),k=k+1)
        w=1/(d+.08); 
        if own is not None: w[i==np.searchsorted(np.where(a)[0],own[b])[:,None]]=0
        ag=T.age.values[a][i]; w*=np.exp(-ag/36); rr=np.clip(res[a][i],-.5,.5); out[b]=(w*rr).sum(1)/(w.sum(1)+.8*np.median(w))
    return out
def fit(T,F,rounds=900,folds=5,seed=1):
    y=np.log(T.pnow/T.znow).values; w=np.exp(-T.age.values/40); fo=np.random.RandomState(seed).randint(0,folds,len(T)); oof=np.zeros(len(T)); ms=[]
    for rep in range(2):      # second pass: drop records the first pass shows aren't market sales
        keep=np.ones(len(T),bool) if rep==0 else np.abs(y-oof)<.75
        if rep==0: R=max(200,rounds//3)
        else: R=rounds
        ms=[]
        for f in range(folds):
            tr=(fo!=f)&keep; m=lgb.train(P,lgb.Dataset(T[F].values[tr],y[tr],weight=w[tr],categorical_feature=[0]),R); oof[fo==f]=m.predict(T[F].values[fo==f]); ms.append(m)
    return ms,oof,y
def rep(name,y,p,T,m=None):
    m=np.ones(len(y),bool) if m is None else m; e=np.abs(np.exp(p-y)-1)[m]; print(f"{name:26s} n={m.sum():7d} median miss {np.median(e)*100:5.1f}%  within10% {np.mean(e<.1)*100:4.0f}%  within20% {np.mean(e<.2)*100:4.0f}%",flush=True)
