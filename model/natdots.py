"""Sample dots of home values for the zoomed-out map -> us-home-values/hb/s0.wasm, hb/s1/x_y.wasm (z4), hb/s2/x_y.wasm (z7)
Bay Area + LA County: a 1-in-10 sample of this map's own estimates. Elsewhere: one dot per 10 homes, spread over the block
group's 2020 Census blocks by population; its value is drawn from the block group's own spread of home values (ACS B25075),
then each ZIP's low/middle/high thirds are moved to Zillow's figures for today. s1 and s0 are 1-in-5 and 1-in-25 subsets."""
import numpy as np,pandas as pd,shapely,shapefile,gzip,glob,struct,json,os,math,shutil
R=os.environ.get("MAP_DIR",".."); rng=np.random.default_rng(11); COV={"06001","06013","06041","06055","06075","06081","06085","06095","06097","06037"}
def table(t,cols):
    d=pd.read_csv(f"geo/{t}.dat",sep="|",usecols=["GEO_ID"]+[f"{t.upper()}_E{c:03d}" for c in cols],dtype={"GEO_ID":str}); s=d.GEO_ID
    out={}
    for lv,p in((12,"1500000US"),(11,"1400000US"),(5,"0500000US")):
        q=d[s.str.startswith(p)]; out[lv]=pd.DataFrame(np.nan_to_num(q.iloc[:,1:].apply(pd.to_numeric,errors="coerce").values).clip(0),index=q.GEO_ID.str[9:])
    return out
V=table("b25075",range(1,28)); U=table("b25032",[2,14,15])
EDGE=np.array([5e3,1e4,1.5e4,2e4,2.5e4,3e4,3.5e4,4e4,5e4,6e4,7e4,8e4,9e4,1e5,1.25e5,1.5e5,1.75e5,2e5,2.5e5,3e5,4e5,5e5,7.5e5,1e6,1.5e6,2e6,2e6]); assert V[12].shape[1]==27
def shapes(f,key):
    r=shapefile.Reader(f); k=[];g=[]
    for s in r.iterShapeRecords(): k.append(s.record[key]); g.append(shapely.geometry.shape(s.shape.__geo_interface__))
    return np.array(k),np.array(g,dtype=object)
bk,bg=shapes("geo/cb_2024_us_bg_500k","GEOID"); print("block groups",len(bk),flush=True)
# census blocks (the race view's tiles)
X=[];Y=[];HA=[];HB=[];AN=[];PO=[]
for f in glob.glob(R+"/d/b/*.wasm"):
    b=gzip.open(f).read(); w,s,e,n,m=struct.unpack_from("<4dI",b); o=36; q=np.frombuffer(b,"<u2",2*m,o); X.append(w+q[:m]*((e-w)/65535)); Y.append(s+q[m:]*((n-s)/65535)); h=np.frombuffer(b,"<u2",2*m,o+4*m); HA.append(h[:m]); HB.append(h[m:]); AN.append(np.frombuffer(b,"u1",m,o+8*m)); PO.append(np.frombuffer(b,"<u2",8*m,o+9*m).reshape(8,m).sum(0))
X,Y,HA,HB,AN,PO=map(np.concatenate,(X,Y,HA,HB,AN,PO)); print("blocks",len(X),"people",PO.sum(),flush=True)
t=shapely.STRtree(bg); own=np.full(len(X),-1)
for a in range(0,len(X),1000000):
    q=t.query(shapely.points(X[a:a+1000000],Y[a:a+1000000]),predicate="intersects"); own[a+q[0]]=q[1]
k=own>=0; print("placed",k.mean(),flush=True); X,Y,HA,HB,AN,PO,own=(z[k] for z in(X,Y,HA,HB,AN,PO,own))
o=np.argsort(own,kind="stable"); X,Y,HA,HB,AN,PO,own=(z[o] for z in(X,Y,HA,HB,AN,PO,own)); st=np.searchsorted(own,np.arange(len(bk)+1))
homes=U[12].sum(axis=1).reindex(bk).fillna(0).values.copy(); cov=np.array([b[:5] in COV for b in bk]); homes[cov]=0
cnt=np.floor(homes/10+rng.random(len(bk))).astype(int); cnt[np.diff(st)==0]=0; N=cnt.sum(); print("homes",homes.sum(),"dots",N,flush=True)
v=np.empty(N); lon=np.empty(N); lat=np.empty(N); bi=np.repeat(np.arange(len(bk)),cnt); p=0
D={lv:(V[lv].index.values,V[lv].values) for lv in V}; ix={lv:{k:i for i,k in enumerate(D[lv][0])} for lv in D}
for i in np.nonzero(cnt)[0]:
    c=cnt[i]; h=None
    for lv in(12,11,5):
        j=ix[lv].get(bk[i][:lv])
        if j is not None and D[lv][1][j,1:].sum()>=(5 if lv==12 else 1): h=D[lv][1][j,1:]; break
    if h is None: h=np.zeros(26); h[18]=1
    # stratified draw, so small samples still follow the spread
    u=(rng.permutation(c)+rng.random(c))/c; cs=np.cumsum(h)/h.sum(); b=np.minimum(np.searchsorted(cs,u,side="right"),25); r=rng.random(c)
    lo=np.where(b==0,5e3,EDGE[np.maximum(b-1,0)]); hi=EDGE[b]; x=lo*(np.maximum(hi,lo*1.0001)/lo)**r; x=np.where(b==25,np.minimum(2e6*(1-r)**(-1/1.8),2e7),x); v[p:p+c]=x
    a,e=st[i],st[i+1]; w=PO[a:e].astype(float); w=w if w.sum() else np.ones(e-a); s=a+np.minimum(np.searchsorted(np.cumsum(w)/w.sum(),rng.random(c),side="right"),e-a-1)
    ang=AN[s]*np.pi/256; q1=(rng.random(c)*2-1)*HA[s]; q2=(rng.random(c)*2-1)*HB[s]; my=1/111320; mx=my/np.cos(np.radians(Y[s])); lon[p:p+c]=X[s]+(q1*np.cos(ang)-q2*np.sin(ang))*mx; lat[p:p+c]=Y[s]+(q1*np.sin(ang)+q2*np.cos(ang))*my; p+=c
print("drawn",flush=True)
# Zillow by ZIP: three tiers; else the county's middle tier
zk,zg=shapes("geo/cb_2020_us_zcta520_500k","ZCTA5CE20"); rp=shapely.point_on_surface(bg); zt=shapely.STRtree(zg); q=zt.query(rp,predicate="intersects"); bz=np.zeros(len(bk),int); bz[q[0]]=zk[q[1]].astype(int)
def z(g,t,cols):
    d=pd.read_csv(f"zhvi/{g}_zhvi_uc_sfrcondo_tier_{t}_sm_sa_month.csv"); last=d.columns[-1]; return d,last
T=[]
for tt in("0.0_0.33","0.33_0.67","0.67_1.0"): d,last=z("Zip",tt,0); T.append(dict(zip(d.RegionName.astype(int),d[last])))
d,last=z("County","0.33_0.67",0); C=dict(zip(d.StateCodeFIPS.map("{:02d}".format)+d.MunicipalCodeFIPS.map("{:03d}".format),d[last])); print("zillow month",last)
def tiers(x): q=np.quantile(x,[.05,.35,.65,.95]); return np.array([x[(x>=q[i])&(x<=q[i+1])].mean() for i in range(3)])
raw=v.copy(); dz=bz[bi]; o=np.argsort(dz,kind="stable"); u,s=np.unique(dz[o],return_index=True); done=np.zeros(N,bool)
for Z,a,b in zip(u,s,[*s[1:],N]):
    g=[t.get(Z,np.nan) for t in T]; i=o[a:b]
    if Z==0 or len(i)<25 or not g[1]>0: continue
    x=np.log(np.maximum.accumulate(tiers(v[i])*np.array([1,1.001,1.002]))); d=np.log(np.array(g,float))-x; d=np.where(np.isnan(d),d[1],d); d=np.clip(d,-1.2,1.2); v[i]*=np.exp(np.interp(np.log(v[i]),x,d)); done[i]=True
dc=np.array([b[:5] for b in bk])[bi]; left=~done
for c,i in pd.Series(np.nonzero(left)[0]).groupby(dc[left]):
    i=i.values; m=C.get(c); f=np.clip(m/tiers(raw[i])[1],.6,1.8) if m and m>0 and len(i)>=25 else 1.12; v[i]*=f
print("ZIP-matched share",done.mean().round(3),"median raw/now",np.median(raw),np.median(v),flush=True)
# real estimates in the covered counties
L=pd.concat([pd.read_parquet(f) for f in glob.glob("web/*.final.parquet")]); L=L[np.isfinite(L.v)&(L.v>2e4)&~((L.typ=="m")&(L.sq.isna()))]; L=L.sample(frac=.1,random_state=3); print("real sample",len(L))
lon=np.concatenate([lon,L.lon]); lat=np.concatenate([lat,L.lat]); v=np.concatenate([v,L.v]); real=np.arange(len(v))>=N
P=rng.permutation(len(v)); code=np.clip(np.round(np.log(v/1e4)/np.log(2000)*255),0,255).astype("u1")
def write(path,sel,z,wh):
    n=2**z; sub=sel; tx=np.floor((lon[sub]+180)/360*n).astype(int); ty=np.floor((1-np.arcsinh(np.tan(np.radians(lat[sub])))/np.pi)/2*n).astype(int); K=tx*1000+ty; o=np.argsort(K,kind="stable"); u,s=np.unique(K[o],return_index=True); out={}; tot=0
    for k,a,b in zip(u,s,[*s[1:],len(o)]):
        i=sub[o[a:b]]; w,e,so,no=lon[i].min(),lon[i].max()+1e-9,lat[i].min(),lat[i].max()+1e-9; i=i[np.argsort(lon[i])]
        Q=lambda a,l,h:np.round((a-l)/(h-l)*65535).astype("<u2")
        x=Q(lon[i],w,e); y=Q(lat[i],so,no); r=gzip.compress(struct.pack("<4dI",w,so,e,no,len(i))+x.tobytes()+y.tobytes()+code[i].tobytes(),9,mtime=0); nm=f"{k//1000}_{k%1000}"; open(wh(nm),"wb").write(r); out[nm]=len(i); tot+=len(r)
    print(path,len(out),"files",len(sub),"dots",round(tot/1e6,1),"MB; most",max(out.values()),flush=True); return out
for d in("s1","s2"): shutil.rmtree(f"{R}/hb/{d}",ignore_errors=True); os.makedirs(f"{R}/hb/{d}")
S={"per":[250,50,10],"s1":write("s1",P[:len(P)//5],4,lambda k:f"{R}/hb/s1/{k}.wasm"),"s2":write("s2",P,7,lambda k:f"{R}/hb/s2/{k}.wasm")}; write("s0",P[:len(P)//25],0,lambda k:f"{R}/hb/s0.wasm")
m=json.load(open(R+"/hb/meta.json")); m["sample"]=S; json.dump(m,open(R+"/hb/meta.json","w"),separators=(",",":"))
np.savez("web/nat.npz",lon=lon,lat=lat,v=v,P=P)
# ---- close-up dots for the age map's other metros: every building where it stands, with a value from its block group's spread
# (bigger buildings get the higher values). The page describes these as the neighborhood's mix, not single-home estimates.
o=np.lexsort((v[:N],bi)); vs=v[:N][o]; s0=np.concatenate([[0],np.cumsum(cnt)])
shutil.rmtree(R+"/hb/m",ignore_errors=True); os.makedirs(R+"/hb/m"); M={}; tot=0; al=0; known=0
for f in sorted(glob.glob(R+"/bl/10_*.wasm")):
    b=gzip.open(f).read(); w,s,e,n,m=struct.unpack_from("<4dI",b); q=np.frombuffer(b,"<u2",3*m,36); sz=np.frombuffer(b,"u1",m,36+6*m)&127
    x=w+q[:m]*((e-w)/65535); y=s+q[m:2*m]*((n-s)/65535); g=np.full(m,-1); j=t.query(shapely.points(x,y),predicate="intersects"); g[j[0]]=j[1]
    ok=(g>=0)&(sz<=34); ok[ok]&=(cnt[g[ok]]>=2)      # 17 m radius and up: shops, offices, big apartment blocks
    if ok.sum()<30: continue
    I=np.nonzero(ok)[0]; key=np.where(sz[I]>0,sz[I],15)+rng.random(len(I))*6-3; oo=np.lexsort((key,g[I])); gg=g[I][oo]; _,st2,ct=np.unique(gg,return_index=True,return_counts=True)
    pct=(np.arange(len(gg))-np.repeat(st2,ct)+.5)/np.repeat(ct,ct); pos=pct*(cnt[gg]-1); lo=np.floor(pos).astype(int); a=s0[gg]+lo; b2=np.minimum(a+1,s0[gg+1]-1); val=np.exp(np.log(vs[a])*(1-(pos-lo))+np.log(vs[b2])*(pos-lo))
    V2=np.empty(len(I)); V2[oo]=val; code2=np.clip(np.round(np.log(np.maximum(V2,1e4)/1e4)*7000),0,65535).astype("<u2")//70*70  # 1% steps compress better
    r=gzip.compress(struct.pack("<4dI",w,s,e,n,len(I))+q[:m][I].tobytes()+q[m:2*m][I].tobytes()+code2.astype("<u2").tobytes()+sz[I].tobytes(),9,mtime=0)
    nm=os.path.basename(f)[3:-5]; open(f"{R}/hb/m/10_{nm}.wasm","wb").write(r); M[nm]=len(I); tot+=len(r); al+=len(I); known+=(sz[I]>0).sum()
m=json.load(open(R+"/hb/meta.json")); m["metro"]=M; json.dump(m,open(R+"/hb/meta.json","w"),separators=(",",":")); print("metro tiles",len(M),"buildings",al,"size known",known/al,round(tot/1e6,1),"MB")
