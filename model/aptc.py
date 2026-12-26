"""Rental apartments, valued on the same footing as the homes around them: what a typical apartment in the building would sell
for as a condo. Learned from real condo sales; tested on whole buildings (and whole areas) kept out of the training.
python3 aptc.py sf la sd nyc ma -> tab2/aptc_X.parquet (needs apt.py's output first)"""
import sys,numpy as np,pandas as pd,lightgbm as lgb,warnings; warnings.filterwarnings("ignore")
from scipy.spatial import cKDTree
P=dict(objective="huber",alpha=.3,learning_rate=.05,num_leaves=31,min_child_samples=30,feature_fraction=.7,bagging_fraction=.8,bagging_freq=1,lambda_l2=5,verbose=-1,num_threads=2)
def km(lon,lat,la0): return np.column_stack([lon*np.cos(np.radians(la0))*111.3,lat*111.3])
def sales(c):
    """condo sales at today's prices, and every home with an estimate"""
    if c in("sf","la"):
        T=pd.read_parquet(f"tab/{c}.4.parquet",columns=["id","typ","lon","lat","sq","yb","bd","stack","pnow","age","znow"]); s=T[(T.typ=="c")&(T.pnow>0)&(T.age<72)].copy(); e=pd.read_parquet(f"web/{c}.final.parquet").rename(columns={"v":"w"})
    else:
        T=pd.read_parquet(f"tab2/{c}.parquet",columns=["id","typ","lon","lat","sq","yb","bd","stack"]); o=pd.read_parquet(f"tab2/{c}.oof.parquet"); e=pd.read_parquet(f"tab2/{c}.est.parquet"); T["znow"]=T.id.map(e.set_index("id").znow); s=T.merge(o[o.typ=="c"][["id","date","y"]],on="id"); s["pnow"]=np.exp(s.y)*s.znow; s["age"]=(pd.Timestamp("2026-11-15")-s.date).dt.days/30.4; e=e.rename(columns={"raw":"w"}); s=s[s.age<72]
    s=s[(s.sq>250)&(s.sq<5000)&s.lon.notna()]; p=np.log(s.pnow/s.sq); s["p"]=p; m=p.median(); s=s[(p-m).abs()<1.6]; e=e[np.isfinite(e.w)&(e.sq>300)&(e.sq<6000)&e.lon.notna()]; return s.reset_index(drop=True),e
def feats(D,xy,s,sx,h,hx,znow,own=None,skip=None):
    """D: lsq yb bd lun. Condo sales nearby, leaving out the same building (own) or everything within `skip` km"""
    k=60 if skip is None else 400; d,i=cKDTree(sx).query(xy,k=min(k,len(sx))); w=np.exp(-s.age.values[i]/36)/(d+.08)
    w[d<(.03 if skip is None else skip)]=0 if own is not None or skip is not None else w[d<.03]
    w*=np.exp(-np.abs(s.lsq.values[i]-D.lsq.values[:,None])); near=np.where(w>0,d,np.inf); o=pd.DataFrame(dict(lsq=D.lsq.values,yb=D.yb.values,bd=D.bd.values,lun=D.lun.values))
    W=w.sum(1); o["cp"]=np.where(W>0,(w*s.p.values[i]).sum(1)/np.where(W>0,W,1),np.nan); yb=np.where(np.isfinite(D.yb.values),D.yb.values,1960)[:,None]; w2=w*np.exp(-np.abs(np.nan_to_num(s.yb.values[i],nan=1960)-yb)/20); W2=w2.sum(1); o["cpy"]=np.where(W2>0,(w2*s.p.values[i]).sum(1)/np.where(W2>0,W2,1),np.nan); o["cd"]=np.sort(near,1)[:,4]; o.loc[~np.isfinite(o.cd),"cd"]=9
    d,i=cKDTree(hx).query(xy,k=25); o["hp"]=np.median(h.lp.values[i],1); o["hv"]=np.median(h.lw.values[i],1); o["hd"]=d[:,5]; o["lz"]=np.log(znow); o["u1"]=xy[:,0]*.8+xy[:,1]; o["u2"]=xy[:,0]*.8-xy[:,1]; return o.astype("float32")
def rep(n,y,p): e=np.abs(np.exp(p-y)-1); print(f"  {n:46s} n={len(y):6d} typical miss {np.median(e)*100:5.1f}%  bias {np.median(np.exp(p-y)-1)*100:+5.1f}%  within 20% {(e<.2).mean()*100:3.0f}%",flush=True); return round(float(np.median(e))*100,1)
def run(c):
    s,e=sales(c); la0=s.lat.median(); s["lsq"]=np.log(s.sq); s["lun"]=np.log(s["stack"].clip(1,400)); h=e[e.typ=="h"]; h=h.assign(lp=np.log(h.w/h.sq),lw=np.log(h.w)); sx=km(s.lon,s.lat,la0); hx=km(h.lon,h.lat,la0); print("==",c,"condo sales",len(s))
    H=pd.read_parquet(f"tab2/apt_{c}.parquet"); un=H.un.values; net=np.select([un>=20,un>=10],[.85,.9],.95) # halls and stairs aren't part of an apartment
    g=(H.sq/un*net).where(lambda q:(q>120)&(q<4000)); z=pd.cut(H.yb,[0,1920,1945,1965,1985,2005,2030],labels=False); fill=g.groupby([z]).transform("median").fillna(g.median()); print("  size unknown, typical one used",round(g.isna().mean(),3)); g=g.fillna(fill)
    D=pd.DataFrame(dict(lsq=np.log(g.clip(250,2500)),yb=H.yb.where(H.yb>1800),bd=(H.bd/un).where(lambda b:(b>0)&(b<6)) if "bd" in H else np.nan,lun=np.log(np.minimum(un,400))),index=H.index); q=km(H.lon,H.lat,la0)
    b=pd.factorize(pd.Series(np.round(sx[:,0]/.03).astype(int)*100000+np.round(sx[:,1]/.03).astype(int)))[0]; ar=pd.factorize(pd.Series(np.floor(sx[:,0]/1.).astype(int)*100000+np.floor(sx[:,1]/1.).astype(int)))[0]; y=s.p.values; w=np.exp(-s.age.values/36); res={}
    for nm,gr,skip in(("buildings it never saw",b,None),("no condo sale within 400 m",ar,.4)):
        X=feats(s,sx,s,sx,h,hx,s.znow.values,own=1,skip=skip); fo=np.random.RandomState(1).randint(0,5,gr.max()+1)[gr]; o=np.zeros(len(s))
        for k in range(5): o[fo==k]=lgb.train(P,lgb.Dataset(X[fo!=k],y[fo!=k],weight=w[fo!=k]),350).predict(X[fo==k])
        t=s.age.values<max(18,s.age.min()+15); res[nm]=rep(nm,y[t],o[t]); res[nm+"o"]=o
        if skip is None:
            for n,m in(("  small apartments, under 800 sq ft",s.sq<800),("  built before 1960",s.yb<1960),("  20 or more homes",s["stack"]>=20)):
                if (t&m).sum()>50: rep(n,y[t&m],o[t&m])
    X=feats(s,sx,s,sx,h,hx,s.znow.values,own=1); ms=[lgb.train({**P,"seed":k},lgb.Dataset(X,y,weight=w),350) for k in range(3)]
    ze=e[e.lon.notna()&(e.znow>0)] if "znow" in e else pd.read_parquet(f"tab/{c}.4.parquet",columns=["lon","lat","znow"]).dropna(); zn=ze.znow.values[cKDTree(km(ze.lon.values,ze.lat.values,la0)).query(q)[1]]
    XH=feats(D,q,s,sx,h,hx,zn); p=np.mean([m.predict(XH) for m in ms],0); H["sz"]=g; H["vc"]=np.exp(p)*g; H["missc"]=res["buildings it never saw"]; H.to_parquet(f"tab2/aptc_{c}.parquet")
    cn=e[e.typ=="c"]; i=cKDTree(km(cn.lon,cn.lat,la0)).query(q,k=15)[1]; m=np.median(cn.w.values[i],1); print("  as a condo",H.vc.quantile([.1,.5,.9]).round(-3).tolist(),"landlord price",H.v.quantile([.1,.5,.9]).round(-3).tolist(),"| share of nearby condos' price: now",round(np.median(H.vc/m),2),"was",round(np.median(H.v/m),2),"size",round(g.median()))
    if c=="sf":
        for n,k in dict(tenderloin=(-122.4195,-122.409,37.780,37.7875),missionbay=(-122.397,-122.386,37.765,37.778)).items(): z=H[H.lon.between(k[0],k[1])&H.lat.between(k[2],k[3])]; print("  ",n,len(z),"as condo",z.vc.median().round(-3),"landlord",z.v.median().round(-3),"size",round(z.sz.median()))
if __name__=="__main__":
    for c in sys.argv[1:]: run(c)
