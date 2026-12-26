"""Apartment buildings (5+ rentals): value per apartment = what the building would sell for / its apartments.
python3 apt.py sf la nyc ma -> tab2/apt_X.parquet. Tested on the most recent quarter of sales, hidden completely."""
import sys,gzip,json,glob,numpy as np,pandas as pd,lightgbm as lgb,shapely,warnings; warnings.filterwarnings("ignore")
from scipy.spatial import cKDTree
from sales import rnd,F
from lk import L
N=lambda s:pd.to_numeric(s,errors="coerce"); NOW=pd.Timestamp("2026-11-15")
CCPI={2010:.99763,2011:1.00753,2014:1.00454,2015:1.01998,2016:1.01525,2021:1.01036}
def fac(a,b): return np.prod([CCPI.get(y,1.02) for y in range(a+1,b+1)]) if b>a else 1.
def recover(val,by,roll,ok):
    p=np.zeros(len(val))
    for sh in(0,1,-1):
        ff=np.array([fac(b+sh,roll) if 2010<=b+sh<=roll else np.nan for b in range(2000,2030)]); q=val/ff[np.clip(by-2000,0,29)]
        m=ok&(p==0)&rnd(q)&(q>400000); m&=(np.round(q/5000)*5000-q).__abs__()<6 if sh else True; p[m]=np.round(q[m]/500)*500
    return p
def sf():
    R=[json.loads(l) for l in gzip.open("raw/sf_roll25.gz","rt")]; d=pd.DataFrame([r for r in R if r.get("use_code")=="MRES" and (r.get("property_class_code") or "")[:1] in "AFD" and r.get("property_class_code") not in("F","F2")]); 
    P={}
    for l in gzip.open("raw/sf_par.gz","rt"):
        r=json.loads(l)
        if r.get("shape"): c=shapely.centroid(shapely.geometry.shape(r["shape"])); P[r["blklot"]]=(c.x,c.y)
    xy=[P.get(k) or tuple(g["coordinates"]) if isinstance(g,dict) or k in P else (np.nan,np.nan) for k,g in zip(d.parcel_number,d.the_geom)]; val=(N(d.assessed_land_value).fillna(0)+N(d.assessed_improvement_value).fillna(0)).values; sd=pd.to_datetime(d.current_sales_date,errors="coerce"); by=(sd.dt.year.fillna(0)+(sd.dt.month>6)).astype(int).values
    own=N(d.percent_of_ownership).fillna(1).values
    ok=(by>=2012)&((own>=.99)|(own==0)); pr=recover(val,by,2025,ok); land=N(d.assessed_land_value).fillna(0).values
    for sh in(1,0,2): # looser: yearly rounding adds up over time, and sometimes only the land's share of the price is round
        ff=np.array([fac(b+sh,2025) if b+sh<=2025 else np.nan for b in range(2000,2030)])[np.clip(sd.dt.year.fillna(2000).astype(int).values-2000,0,29)]; q=val/ff; l=land/ff; m=ok&(pr==0)&(q>400000)&(rnd(q,12,5000)|rnd(l,8,1000)); pr[m]=q[m]
    return pd.DataFrame(dict(id=d.parcel_number,lon=[a[0] for a in xy],lat=[a[1] for a in xy],un=N(d.number_of_units),sq=N(d.property_area),lot=N(d.lot_area),yb=N(d.year_property_built),bd=N(d.number_of_bedrooms),st=N(d.number_of_stories),cls=d.property_class_code.astype("category").cat.codes,date=sd,price=pr))
def la():
    r=[]
    for f in sorted(glob.glob("raw/la_roll/0*.gz")): r+=[a[0] for a in json.load(gzip.open(f,"rt")) if a[0]["UseType"]=="R-I"]
    d=pd.DataFrame(r).drop_duplicates("AIN"); d=d[N(d.Units)>=5]; val=(N(d.Roll_LandValue)+N(d.Roll_ImpValue)).values; lb,ib=N(d.Roll_LandBaseYear).fillna(0).astype(int).values,N(d.Roll_ImpBaseYear).fillna(0).astype(int).values; sd=pd.to_datetime(d.RecordingDate,unit="ms",errors="coerce")
    by=(sd.dt.year.fillna(0)+(sd.dt.month>6)).astype(int).values; pr=recover(val,by,2026,(lb==ib)&(np.abs(by-lb)<=1)&(by>=2012))
    return pd.DataFrame(dict(id=d.AIN,lon=N(d.CENTER_LON),lat=N(d.CENTER_LAT),un=N(d.Units),sq=N(d.SQFTmain),yb=N(d.YearBuilt),bd=N(d.Bedrooms),cls=d.UseCode.astype("category").cat.codes,date=sd,price=pr))
def sd():
    from pyproj import Transformer
    d=L("sd").drop_duplicates("apn"); d=d[(N(d.unitqty)>=5)&d.asr_landuse.isin([14,15,16,17,18,19,12,13])&(d.asr_impr>50000)]; d=d[d.asr_landuse!=17]; x,y=Transformer.from_crs(2230,4326,always_xy=True).transform(d.x_coord.values,d.y_coord.values)
    t=d.docdate.astype(str).str.strip().str.zfill(6); yy=N(t.str[4:]); dt=pd.to_datetime(pd.Series(np.where(yy<=26,"20","19"),index=t.index)+t.str[4:]+t.str[:4],format="%Y%m%d",errors="coerce"); by=dt.dt.year.fillna(0).astype(int).values; val=N(d.asr_total).values; ok=(by>=2012)&(d.doctype.values=="1"); pr=recover(val,by,2025,ok)
    ye=N(d.year_effective); return pd.DataFrame(dict(id=d.apn,lon=x,lat=y,un=N(d.unitqty),sq=N(d.total_lvg_area),lot=N(d.acreage)*43560,yb=np.where(ye>26,1900+ye,2000+ye),bd=N(d.bedrooms),cls=d.asr_landuse,date=dt,price=pr))
def nyc():
    p=L("nyc_pl"); p["b"]=p.bbl.str[:10]; p=p.drop_duplicates("b"); c=p.bldgclass.fillna(""); p=p[(c.str[0].isin(["C","D"]))&~c.isin(["D4","C6","D0","C8","DC","CC"])&(N(p.unitsres)>=5)]
    f=lambda b,k,l:b.astype(float).astype(int).astype(str)+k.astype(float).astype(int).astype(str).str.zfill(5)+l.astype(float).astype(int).astype(str).str.zfill(4)
    v=L("nyc_v"); v["b"]=f(v.boro,v.block,v.lot); v=v.drop_duplicates("b").set_index("b"); s=pd.concat([L("nyc_s1"),L("nyc_s2")]); s["b"]=f(s.borough,s.block,s.lot); s["price"]=N(s.sale_price); s["date"]=pd.to_datetime(s.sale_date.str[:10]); g=s.groupby(["price","date"]).b.transform("nunique"); s=s[(g==1)&(s.price>300000)].sort_values("date")
    H=pd.DataFrame(dict(id=p.b,lon=N(p.longitude),lat=N(p.latitude),un=N(p.unitsres),sq=N(p.resarea).where(lambda q:q>0,N(p.bldgarea)),lot=N(p.lotarea),yb=N(p.yearbuilt),st=N(p.numfloors),cls=p.bldgclass.astype("category").cat.codes,com=N(p.comarea)/N(p.bldgarea),alt=np.maximum(N(p.yearalter1),N(p.yearalter2)),av=N(p.b.map(v.curmkttot)))); H.attrs["S"]=None
    return H,s[s.b.isin(H.id)][["b","date","price"]].rename(columns={"b":"id"})
def ma():
    d=L("ma"); u=d.USE_CODE.astype(str).str[:3]; d=d[(d.X>-71.62)&(d.X<-70.60)&(d.Y>41.93)&u.isin(["111","112"])]; un=N(d.UNITS); d=d[(un>=4)&(un<1500)]
    return pd.DataFrame(dict(id=np.arange(len(d)),lon=d.X,lat=d.Y,un=N(d.UNITS),sq=N(d.RES_AREA).where(lambda q:q>500,N(d.BLD_AREA)),lot=N(d.LOT_SIZE)*43560,yb=N(d.YEAR_BUILT),st=N(d.STORIES),cls=d.USE_CODE.astype("category").cat.codes,date=pd.to_datetime(d.LS_DATE,format="%Y%m%d",errors="coerce"),price=N(d.LS_PRICE)))
def around(c,H):
    """what condos (else homes) nearby are worth, from the map's own estimates: value and value per square foot"""
    if c in("sf","la"): e=pd.read_parquet(f"web/{c}.final.parquet").rename(columns={"v":"raw"})
    else: e=pd.read_parquet(f"tab2/{c}.est.parquet")
    e=e[np.isfinite(e.raw)&(e.sq>300)&(e.typ!="m")]; k=np.cos(np.radians(H.lat.median()))*111.3; q=np.column_stack([H.lon*k,H.lat*111.3]); o={}
    for t in("c","h"):
        z=e[e.typ==t]; d,i=cKDTree(np.column_stack([z.lon*k,z.lat*111.3])).query(q,k=25); o["v"+t]=np.log(np.median(z.raw.values[i],1)); o["p"+t]=np.log(np.median(z.raw.values[i]/z.sq.values[i],1)); o["d"+t]=d[:,5]
    return pd.DataFrame(o,index=H.index)
P=dict(objective="huber",alpha=.4,learning_rate=.04,num_leaves=24,min_child_samples=25,feature_fraction=.6,bagging_fraction=.8,bagging_freq=1,lambda_l2=8,verbose=-1,num_threads=2)
def rep(n,y,p):
    e=np.abs(np.exp(p-y)-1); print(f"  {n:38s} n={len(y):6d} typical miss {np.median(e)*100:5.1f}%  within 20% {(e<.2).mean()*100:3.0f}%  within 35% {(e<.35).mean()*100:3.0f}%",flush=True); return round(float(np.median(e))*100,1)
def run(c):
    joint=c=="sf"
    if joint: H=sf(); H["ca"]=1; Z=la(); Z["ca"]=0; print("SF sales",(H.price>0).sum(),H.date[H.price>0].dt.year.value_counts().sort_index().to_dict()); H["cls"]=-1; Z["cls"]=-1; H=pd.concat([H,Z],ignore_index=True)
    else: H=globals()[c]()
    if isinstance(H,tuple): H,S=H
    else: S=H[["id","date","price"]][H.price>0]; H=H.drop(columns=["date","price"])
    H=H[H.lon.notna()&H.lat.notna()&(H.un>=5)].drop_duplicates("id").reset_index(drop=True); H["psu"]=np.log(H.sq/H.un).where(lambda x:np.isfinite(x)&(x>4.6)&(x<8.2)); H["bdu"]=H.bd/H.un if "bd" in H else np.nan; H["lotu"]=np.log(H.lot/H.un).where(lambda x:np.isfinite(x)) if "lot" in H else np.nan; H["lun"]=np.log(H.un)
    if "av" in H: H["avu"]=np.log(H.av/H.un).where(lambda x:np.isfinite(x)); H=H.drop(columns="av")
    A=around(c,H) if not joint else pd.concat([around('sf',H[H.ca==1]),around('la',H[H.ca==0])]).loc[H.index]; X=pd.concat([H.drop(columns=["id","sq","lot"],errors="ignore"),A],axis=1).astype("float32").dropna(axis=1,how="all")
    S=S[S.id.isin(H.id)&(S.date>="2012-01-01")&(S.date<=NOW)].copy(); S["i"]=S.id.map(pd.Series(H.index,index=H.id)); S["y"]=np.log(S.price/H.un.values[S.i]); lo,hi=np.log(30000),np.log(3e6); m=S.y.between(lo,hi); print("==",c,"buildings",len(H),"apartments",int(H.un.sum()),"sales",len(S),"implausible dropped",round(1-m.mean(),3)); S=S[m].sort_values("date").reset_index(drop=True); S["t"]=(S.date-NOW).dt.days/365.25
    SFm=(H.ca.values==1) if joint else np.ones(len(H),bool)
    xy=np.column_stack([H.lon*np.cos(np.radians(H.lat.median()))*111.3,H.lat*111.3])
    def fit(tr,q,tq):
        f=lambda i,t:np.column_stack([X.values[i],t]); w=np.exp(S.t.values[tr]/4)*np.where(SFm[S.i.values[tr]],4 if joint else 1,1); o=np.zeros(len(tr)); fo=np.random.RandomState(3).randint(0,4,len(tr)); xi=f(S.i.values[tr],S.t.values[tr]); y=S.y.values[tr]; R=350 if len(tr)>3000 else 220; ms=[]
        for k in range(4): m=lgb.train(P,lgb.Dataset(xi[fo!=k],y[fo!=k],weight=w[fo!=k]),R); o[fo==k]=m.predict(xi[fo==k]); ms.append(m)
        keep=np.abs(y-o)<.9; ms=[lgb.train({**P,"seed":s},lgb.Dataset(xi[keep],y[keep],weight=w[keep]),R) for s in range(3)]; base=np.mean([m.predict(f(q,tq)) for m in ms],0)
        r=np.clip(y-o,-.6,.6)[keep]; j=S.i.values[tr][keep]; tt=S.t.values[tr][keep]; d,i=cKDTree(xy[j]).query(xy[q],k=min(13,len(j))); W=np.exp(tt[i]/2)/(d+.15); W[j[i]==q[:,None]]=0; return base+.7*(W*r[i]).sum(1)/(W.sum(1)+.5*np.median(W.sum(1)))
    rec=np.nonzero((S.t.values>-(5 if joint else 4))&SFm[S.i.values])[0]; cut=rec[int(len(rec)*(.6 if joint else .75))]; tr=np.arange(cut); te=np.arange(cut,len(S)); te=te[SFm[S.i.values[te]]]; p=fit(tr,S.i.values[te],S.t.values[te]); g=np.abs(p-S.y.values[te])<.9; print("  hidden sales after",S.date[cut].date(),"far-off transfers left out",round(1-g.mean(),3)); r=rep("all",S.y.values[te][g],p[g]); u=H.un.values[S.i.values[te]]
    for a,b in((5,9),(10,19),(20,49),(50,9999)):
        k=g&(u>=a)&(u<=b)
        if k.sum()>25: rep(f"{a}-{b} apartments",S.y.values[te][k],p[k])
    H,Hall=H[SFm].copy(),H; q=np.nonzero(SFm)[0]; e=np.concatenate([fit(np.arange(len(S)),q[a:a+40000],np.zeros(len(q[a:a+40000]))) for a in range(0,len(q),40000)]); H["v"]=np.exp(e); H["miss"]=r; H=H.copy(); print("  value per apartment now",H.v.describe(percentiles=[.1,.5,.9]).round(-3).to_dict()); H.to_parquet(f"tab2/apt_{c}.parquet")
    if c=="sf":
        for n,b in dict(tenderloin=(-122.4195,-122.409,37.780,37.7875),missionbay=(-122.397,-122.386,37.765,37.778)).items(): z=H[H.lon.between(b[0],b[1])&H.lat.between(b[2],b[3])]; print("  ",n,"buildings",len(z),"apartments",int(z.un.sum()),"median value per apartment",z.v.median().round(-3))
if __name__=="__main__":
    for c in sys.argv[1:]: run(c)
