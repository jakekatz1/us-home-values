"""Adds to the map: homes that had no building outline, apartment buildings, and home counts for every Bay Area / LA dot."""
from pack import *
from scipy.spatial import cKDTree
import pack
def km(lon,lat): return np.column_stack([lon*88.0,lat*111.0])   # close enough at these latitudes for matching within metres
M=json.load(open(R+"/hb/meta.json")); d=np.load("web/dots2.npz"); W=4096*2**14; lon=d["x"]/W*360-180; lat=np.degrees(np.arctan(np.sinh(np.pi*(1-2*d["y"]/W)))); n=d["n"].copy(); ty=d["t"]
L=pd.read_parquet("web/lost.parquet"); L=L[np.isfinite(L.lon)&(L.lon!=0)]
# condos whose building already has a dot: count them there
c=(n>1)|(ty=="c"); ci=np.nonzero(c)[0]; lc=L[L.typ=="c"]; dist,j=cKDTree(km(lon[ci],lat[ci])).query(km(lc.lon.values,lc.lat.values)); near=dist<.012; np.add.at(n,ci[j[near]],1); print("condos joined to a building that has a dot",near.sum(),"new",(~near).sum()); L=pd.concat([L[L.typ!="c"],lc[~near]]); L["v"]=L.v.clip(2e4,8e7); L["st"]=np.nan
big=lambda r,n:np.where(n>1,np.clip(np.maximum(r,2.2*np.sqrt(n)),3.5,60),np.clip(r,1,22))
CA=pd.DataFrame(dict(lon=lon,lat=lat,v=d["v"],r=(np.round(big(d["rad"],n)*2).clip(1,127).astype(np.uint8)|(d["rough"].astype(np.uint8)<<7)),info=np.where(n>1,np.minimum(2+n,252+2),np.select([ty=="c",ty=="m"],[1,2],0)).astype(np.uint8)))
os.makedirs(R+"/hb/tmp",exist_ok=True); t=tiles(CA,"tmp"); assert set(t)==set(M["tiles"]),(len(t),len(M["tiles"]))
for f in glob.glob(R+"/hb/tmp/*.wasm"): os.replace(f,R+"/hb/"+os.path.basename(f))
os.rmdir(R+"/hb/tmp"); M["tiles"]=t; M["n"]=len(CA)
def apt(c):
    H=pd.read_parquet(f"tab2/aptc_{c}.parquet"); H=H[np.isfinite(H.v)&np.isfinite(H.vc)]; un=H.un.values.astype(int); r=np.clip(2.2*np.sqrt(un),4,60); return pd.DataFrame(dict(lon=H.lon.values,lat=H.lat.values,v=H.vc.values,v2=H.v.values,r=(np.round(r*2).clip(1,127).astype(np.uint8)|128),info=np.minimum(2+un,254).astype(np.uint8),un=un))
def grow(D): n=np.where((D["info"]>3)&(D["info"]<255),D["info"].astype(int)-2,1); return D.assign(r=np.where(n>1,np.round(np.clip(np.maximum(D.r/2,2.2*np.sqrt(n)),3.5,60)*2),D.r).clip(1,127).astype(np.uint8))
H={k:load(k) for k in GOOD}; all_=pd.concat([h[["lon","lat","v","typ","sq","st"]] for h in H.values()],ignore_index=True); P=load("phl"); co=pd.read_parquet("tab2/nycp.est.parquet"); co=co[co.known]; co["v"]=co.est; co["typ"]="p"
A={c:apt(c) for c in("sf","la","sd","ma")}; B={c:apt(c) for c in("nyc",)}
# the big ones first in the list so small ones stay on top? order is by longitude, so nothing to do
cols=["lon","lat","v","r","info","v2"]; M["r"]=tiles(pd.concat([grow(dots(all_)),grow(dots(L[["lon","lat","v","typ","sq","st"]])),*[a[cols] for a in A.values()]],ignore_index=True),"r"); M["x"]=tiles(pd.concat([grow(dots(P[["lon","lat","v","typ","sq","st"]])),grow(dots(co[["lon","lat","v","typ","sq","st"]])),*[a[cols] for a in B.values()]],ignore_index=True),"x")
MS=json.load(open("miss.json")); AM=dict(sf=16,la=13,sd=14,nyc=29,ma=18); miss={}; rent={}
def share(pre,G,ms,out):
    w={}
    for k_,h in G.items():
        X=np.floor((h.lon.values+180)/360*1024).astype(int); Y=np.floor((1-np.arcsinh(np.tan(np.radians(h.lat.values)))/np.pi)/2*1024).astype(int); u,ct=np.unique(X*10000+Y,return_counts=True)
        for k,q in zip(u,ct): a=w.setdefault(f"{k//10000}_{k%10000}",[0,0]); a[0]+=q*ms[k_]; a[1]+=q
    for k,(a,b) in w.items(): out[pre+k]=int(a/b+.5)
share("r/",H,MS,miss); share("x/",dict(phl=P),MS,miss)
for k in M["x"]: miss.setdefault("x/"+k,13)
share("r/",A,AM,rent); share("x/",B,AM,rent); M["miss"]=miss; M.pop("rent",None)
S=pd.read_json("web/stats.json",orient="index"); M["count"]={"homes":int(S.homes.sum()+len(L)+near.sum()+len(all_)),"apartments":int(sum(a.un.sum() for a in A.values())),"dots":int(M["n"]+sum(M["r"].values()))}; print(M["count"],{k:(len(a),int(a.un.sum())) for k,a in {**A,**B}.items()})
json.dump(M,open(R+"/hb/meta.json","w"),separators=(",",":"))
