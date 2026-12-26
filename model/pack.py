"""Estimates -> map files. hb/r/10_x_y.wasm: homes in metros that pass the accuracy bar; hb/x/: single-home estimates that
don't (Philadelphia, New York co-op buildings), shown only with "Estimate more spots".
hb/s*: samples of real estimates (always shown); hb/e*: neighborhood stand-ins (only with the setting); hb/m: buildings with
neighborhood values, kept only where there are no real estimates.
Tile: header, then dx (uint16, sorted, difference from the dot before), y (uint16), value (uint16, 1% steps of 7000 ln(v/1e4)),
radius (uint8, half metres), info (uint8: 0 house, 1 condo or townhouse, 2 two to four units, 3 + n: building with n+1... homes, 255 co-op building),
then for each rental building (top bit of radius, in r/ and x/) its landlord price per apartment (uint16, as value)."""
import numpy as np,pandas as pd,gzip,struct,json,os,shutil,glob,math,sys
R=os.environ.get("MAP_DIR",".."); GOOD="oc dc ffx md king sd pdx msp den mar nyc ma nj jax orl tpa mia ck".split(); SOFT=["phl"]
def load(n):
    H=pd.read_parquet(f"tab2/{n}.est.parquet"); st=pd.read_parquet(f"tab2/{n}.parquet",columns=["id","st"]).set_index("id").st; H["st"]=H.id.map(st).values; v=H.raw.values; H=H[np.isfinite(v)&(v>15000)&(v<8e7)]; H["v"]=H.raw.astype(float); return H
def dots(H):
    kx=H.lon.round(5).values; ky=H.lat.round(5).values; o=np.lexsort((H.v.values,ky,kx)); X=kx[o];Y=ky[o]; new=np.ones(len(o),bool); new[1:]=(X[1:]!=X[:-1])|(Y[1:]!=Y[:-1]); s=np.nonzero(new)[0]; n=np.diff(np.append(s,len(o))); mid=o[s+n//2]
    q=H.iloc[mid]; st=q.st.values.astype(float); sq=np.nan_to_num(q.sq.values.astype(float),nan=0); sf=np.where(np.isfinite(st)&(st>=1),st,np.where(sq>1900,2,np.where(sq>0,1.35,1))); A=np.where(sq>0,sq,1700)/sf*.0929+(q.typ.values=="h")*25
    A=np.where(n>1,n*np.where(sq>0,sq,900)*.0929/np.clip(np.where(np.isfinite(st),st,0),3,60)*1.2,A); rad=np.clip(np.sqrt(A/np.pi),3.5,22); rad=np.where((n==1)&(q.typ.values=="c"),np.minimum(rad,6),rad)
    info=np.where(n>1,np.minimum(2+n,254),q.typ.map({"h":0,"c":1,"m":2,"p":255}).values.astype(int)); return pd.DataFrame(dict(lon=q.lon.values,lat=q.lat.values,v=q.v.values,r=np.round(rad*2).clip(1,127).astype("u1"),info=info.astype("u1")))
def tiles(D,d):
    shutil.rmtree(f"{R}/hb/{d}",ignore_errors=True); os.makedirs(f"{R}/hb/{d}"); n=1024; x=(D.lon.values+180)/360*n; y=(1-np.arcsinh(np.tan(np.radians(D.lat.values)))/np.pi)/2*n; tx=x.astype(int); ty=y.astype(int); k=tx*10000+ty; o=np.lexsort((x,k)); u,s=np.unique(k[o],return_index=True); out={}; tot=0; la=lambda t:math.degrees(math.atan(math.sinh(math.pi*(1-2*t/n))))
    code=np.clip(np.round(np.log(D.v.values/1e4)*100)*70,0,65535).astype("<u2"); code2=np.clip(np.round(np.log(np.maximum(D.v2.fillna(1e4).values,1e4)/1e4)*100)*70,0,65535).astype("<u2") if "v2" in D else None; lat=D.lat.values; r=D.r.values; inf=D["info"].values
    for K,a,b in zip(u,s,[*s[1:],len(o)]):
        i=o[a:b]; X,Y=int(K//10000),int(K%10000); w,E=X/n*360-180,(X+1)/n*360-180; N,S=la(Y),la(Y+1); qx=np.clip(np.round((x[i]-X)*65535),0,65535).astype(np.int64); dx=np.diff(qx,prepend=0).astype("<u2"); qy=np.clip(np.round((lat[i]-S)/(N-S)*65535),0,65535).astype("<u2")
        raw=struct.pack("<4dI",w,S,E,N,len(i))+dx.tobytes()+qy.tobytes()+code[i].tobytes()+r[i].tobytes()+inf[i].tobytes()+(code2[i][r[i]>127].tobytes() if code2 is not None else b""); z=gzip.compress(raw,9,mtime=0); open(f"{R}/hb/{d}/10_{X}_{Y}.wasm","wb").write(z); out[f"{X}_{Y}"]=len(i); tot+=len(z)
    print(d,len(out),"tiles",len(D),"dots",round(tot/1e6,1),"MB; most",max(out.values()),flush=True); return out
def write(path,lon,lat,v,z,wh):
    code=np.clip(np.round(np.log(np.clip(v,1e4,2e7)/1e4)/np.log(2000)*255),0,255).astype("u1"); n=2**z; tx=np.floor((lon+180)/360*n).astype(int); ty=np.floor((1-np.arcsinh(np.tan(np.radians(lat)))/np.pi)/2*n).astype(int); K=tx*1000+ty; o=np.lexsort((lon,K)); u,s=np.unique(K[o],return_index=True); out={}; tot=0
    for k,a,b in zip(u,s,[*s[1:],len(o)]):
        i=o[a:b]; w,e,so,no=lon[i].min(),lon[i].max()+1e-9,lat[i].min(),lat[i].max()+1e-9; Q=lambda a,l,h:np.round((a-l)/(h-l)*65535).astype("<u2")
        r=gzip.compress(struct.pack("<4dI",w,so,e,no,len(i))+Q(lon[i],w,e).tobytes()+Q(lat[i],so,no).tobytes()+code[i].tobytes(),9,mtime=0); nm=f"{k//1000}_{k%1000}"; open(wh(nm),"wb").write(r); out[nm]=len(i); tot+=len(r)
    print(path,len(out),"files",len(lon),"dots",round(tot/1e6,1),"MB; most",max(out.values()),flush=True); return out
def county(lon,lat):
    import shapefile,shapely
    r=shapefile.Reader("geo/cb_2024_us_bg_500k"); k=[];g=[]
    for s in r.iterShapeRecords(): k.append(s.record["GEOID"][:5]); g.append(shapely.geometry.shape(s.shape.__geo_interface__))
    k=np.array(k); t=shapely.STRtree(g); o=np.full(len(lon),"00000")
    for a in range(0,len(lon),1000000): q=t.query(shapely.points(lon[a:a+1000000],lat[a:a+1000000]),predicate="intersects"); o[a+q[0]]=k[q[1]]
    return o
if __name__=="__main__":
    rng=np.random.default_rng(5); H={n:load(n) for n in GOOD}; P={n:load(n) for n in SOFT}
    co=pd.read_parquet("tab2/nycp.est.parquet"); co=co[co.known]; co["v"]=co.est; co["typ"]="p"
    M=json.load(open(R+"/hb/meta.json")); all_=pd.concat([h[["lon","lat","v","typ","sq","st"]] for h in H.values()],ignore_index=True); print("homes",len(all_))
    M["r"]=tiles(dots(all_),"r"); M["x"]=tiles(pd.concat([dots(pd.concat([p[["lon","lat","v","typ","sq","st"]] for p in P.values()],ignore_index=True)),dots(co[["lon","lat","v","typ","sq","st"]])]),"x")
    # which counties have real single-home estimates
    FULL="06059 11001 51059 24031 24033 24003 24027 24005 24510 24021 24017 24025 24013 53033 06073 41051 08031 08001 08005 08059 08013 08014 08035 27003 27019 27037 27053 27123 27139 27163 04013 36005 36047 36061 36081 36085 34003 34017 34013 34031 34039 34027 34023 34025 34035 34021 34007 34005 34015 12031 12095 12097 12117 12057 12101 12103 12086 12011 12099 17031".split(); MA={"25025","25021","25017","25009","25023","25005"}
    a=np.load("web/nat.npz"); lon,lat,v,Pm=a["lon"],a["lat"],a["v"],a["P"]; CA=pd.concat([pd.read_parquet(f) for f in glob.glob("web/*.final.parquet")]); CA=CA[np.isfinite(CA.v)&(CA.v>2e4)&~((CA.typ=="m")&(CA.sq.isna()))]; Nn=len(lon)-len(CA.sample(frac=.1,random_state=3)); print("neighborhood dots",Nn)
    lon,lat,v=lon[:Nn],lat[:Nn],v[:Nn]; c=county(lon,lat); box=(lon>-71.62)&(lon<-70.6)&(lat>41.93); keep=~(np.isin(c,FULL)|(np.isin(c,list(MA))&box)|(c=="42101")); print("kept outside",keep.sum()); lon,lat,v=lon[keep],lat[keep],v[keep]
    sf=pd.concat([*P.values()]).sample(frac=.1,random_state=4); lon=np.concatenate([lon,sf.lon]); lat=np.concatenate([lat,sf.lat]); v=np.concatenate([v,sf.v]); p=rng.permutation(len(lon)); lon,lat,v=lon[p],lat[p],v[p]
    real=pd.concat([all_[["lon","lat","v"]].sample(frac=.1,random_state=6),CA[["lon","lat","v"]].sample(frac=.1,random_state=3)]).sample(frac=1,random_state=7); np.savez("web/real.npz",lon=real.lon,lat=real.lat,v=real.v)
    S={"per":[250,50,10]}
    for d in("s","e"):
        for z in(1,2): shutil.rmtree(f"{R}/hb/{d}{z}",ignore_errors=True); os.makedirs(f"{R}/hb/{d}{z}")
        L=(real.lon.values,real.lat.values,real.v.values) if d=="s" else (lon,lat,v); n=len(L[0]); cut=lambda k:[q[:n//k] for q in L]
        write(d+"0",*cut(25),0,lambda k:f"{R}/hb/{d}0.wasm"); S[d+"1"]=write(d+"1",*cut(5),4,lambda k:f"{R}/hb/{d}1/{k}.wasm"); S[d+"2"]=write(d+"2",*L,7,lambda k:f"{R}/hb/{d}2/{k}.wasm")
    M["sample"]=S
    MS=json.load(open("miss.json")); M["miss"]={}
    for pre,G in(("r/",H),("x/",P)):
        w={};
        for n_,h in G.items():
            X=np.floor((h.lon.values+180)/360*1024).astype(int); Y=np.floor((1-np.arcsinh(np.tan(np.radians(h.lat.values)))/np.pi)/2*1024).astype(int); u,ct=np.unique(X*10000+Y,return_counts=True)
            for k,q in zip(u,ct): a_=w.setdefault(f"{k//10000}_{k%10000}",[0,0]); a_[0]+=q*MS[n_]; a_[1]+=q
        for k,(a_,b_) in w.items(): M["miss"][pre+k]=round(a_/b_)
    for k in M["x"]: M["miss"].setdefault("x/"+k,13)
    # neighborhood-valued buildings: only outside the counties above
    if not os.path.exists("m_bak"): shutil.copytree(R+"/hb/m","m_bak")
    shutil.rmtree(R+"/hb/m"); os.makedirs(R+"/hb/m"); mm={}; tot=0
    fs=sorted(glob.glob("m_bak/*.wasm")); B=[]
    for f in fs:
        b=gzip.open(f).read(); w,s,e,n,m=struct.unpack_from("<4dI",b); q=np.frombuffer(b,"<u2",3*m,36); B.append((f,w,s,e,n,m,q,np.frombuffer(b,"u1",m,36+6*m),w+q[:m]*((e-w)/65535),s+q[m:2*m]*((n-s)/65535)))
    cc=county(np.concatenate([z[8] for z in B]),np.concatenate([z[9] for z in B])); at=0
    for f,w,s,e,n,m,q,sz,x,y in B:
        k=cc[at:at+m]; at+=m; I=np.nonzero(~(np.isin(k,FULL)|(k=="42101")|(k=="00000")))[0]
        if len(I)<30: continue
        r=gzip.compress(struct.pack("<4dI",w,s,e,n,len(I))+q[:m][I].tobytes()+q[m:2*m][I].tobytes()+q[2*m:][I].tobytes()+sz[I].tobytes(),9,mtime=0); nm=os.path.basename(f)[3:-5]; open(f"{R}/hb/m/{os.path.basename(f)}","wb").write(r); mm[nm]=len(I); tot+=len(r)
    M["metro"]=mm; print("neighborhood buildings",sum(mm.values()),round(tot/1e6,1),"MB")
    M["count"]={"homes":int(M["homes"]+len(all_)),"dots":int(M["n"]+sum(M["r"].values()))}
    json.dump(M,open(R+"/hb/meta.json","w"),separators=(",",":")); print("meta",os.path.getsize(R+"/hb/meta.json"),M["count"])
