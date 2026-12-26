"""Buildings on each county's home parcels: python3 bld.py X -> tab/X.bld.npz (parcel index, area, height, class, year from the age map, outline)"""
import sys,gzip,json,glob,numpy as np,pandas as pd,shapely
C=sys.argv[1]; W=4096*2**14
D=pd.read_parquet(f"tab/{C}.parquet"); G=shapely.from_wkb(np.load(f"tab/{C}.geom.npy",allow_pickle=True))
def tog(lon,lat): return np.rint((lon+180)/360*W).astype(np.int64),np.rint((1-np.arcsinh(np.tan(np.radians(lat)))/np.pi)/2*W).astype(np.int64)
def tol(gx,gy): return gx/W*360-180,np.degrees(np.arctan(np.sinh(np.pi*(1-2*gy/W))))
# age-map outlines
b=np.fromfile("fp.bin","<i4")
# walk headers
import numba
@numba.njit
def walk(b):
    o=[];i=0
    while i<len(b): o.append(i); i+=2+2*b[i+1]
    return np.array(o)
h=walk(b); n=b[h+1]
x0,x1,y0,y1=D.lon.min(),D.lon.max(),D.lat.min(),D.lat.max(); (gx0,gx1),(gy1,gy0)=tog(np.array([x0,x1]),np.array([y0,y1]))
m=(b[h+2]>gx0-300)&(b[h+2]<gx1+300)&(b[h+3]>gy0-300)&(b[h+3]<gy1+300); h=h[m]; n=n[m]
off=np.concatenate([[0],np.cumsum(n)]); idx=np.arange(off[-1])-np.repeat(off[:-1],n)+0
base=np.repeat(h+2,n)+2*idx; XY=np.column_stack([b[base],b[base+1]]).astype(np.int64); yb=b[h]>>1; unc=b[h]&1
L=[XY]; N=[n]; H=[np.zeros(len(n))]; K=[np.zeros(len(n),int)]; Y=[yb]; S=[np.zeros(len(n),int)]
if C!="la":
    X=[];nn=[];hh=[];kk=[]
    for f in sorted(glob.glob(f"raw/b_{C}/0*.gz")):
        for a,g in json.load(gzip.open(f,"rt")):
            if not g: continue
            r=max(g,key=len); 
            if len(r)<4: continue
            X.append(np.asarray(r[:-1],float)); nn.append(len(r)-1); hh.append(a["HEIGHT"] or 0); p=a["PRIM_OCC"] or ""; kk.append(1 if "Single" in p else 2 if "Multi" in p else 3 if "Manufactured" in p or "Mobile" in p else 4 if a["OCC_CLS"]=="Residential" else 5)
    X=np.concatenate(X); gx,gy=tog(X[:,0],X[:,1]); L.append(np.column_stack([gx,gy])); N.append(np.array(nn)); H.append(np.array(hh,float)); K.append(np.array(kk)); Y.append(np.zeros(len(nn),int)); S.append(np.ones(len(nn),int))
XY=np.concatenate(L); n=np.concatenate(N); hgt=np.concatenate(H); cls=np.concatenate(K); yb=np.concatenate(Y); src=np.concatenate(S)
off=np.concatenate([[0],np.cumsum(n)])
@numba.njit
def cen(XY,off):
    m=len(off)-1; A=np.zeros(m);cx=np.zeros(m);cy=np.zeros(m)
    for i in range(m):
        s,e=off[i],off[i+1]; ox,oy=XY[s]; a=0.;u=0.;v=0.
        for j in range(s,e):
            k=j+1 if j+1<e else s
            x,y=XY[j,0]-ox,XY[j,1]-oy; X,Y=XY[k,0]-ox,XY[k,1]-oy; c=x*Y-X*y; a+=c;u+=(x+X)*c;v+=(y+Y)*c
        if a==0: cx[i],cy[i]=ox,oy
        else: cx[i],cy[i]=ox+u/(3*a),oy+v/(3*a)
        A[i]=abs(a)/2
    return A,cx,cy
A,cx,cy=cen(XY,off); lon,lat=tol(cx,cy); A=A*(40075016.686/W*np.cos(np.radians(lat)))**2
t=shapely.STRtree(G); P=shapely.points(lon,lat); q=t.query(P,predicate="intersects")  # [building, parcel]
# also points inside nothing: skip. Keep every (building, parcel) pair for stacked condos; first parcel is the building's own
print(C,"buildings",len(n),"age-map",(src==0).sum(),"pairs",q.shape[1],"bldg matched",len(np.unique(q[0])))
bi,pi=q
# where a parcel has an age-map outline, drop the federal ones
has=np.zeros(len(D),bool); has[pi[src[bi]==0]]=True
keep=~((src[bi]==1)&has[pi]); # but take height and class from them
hp=np.zeros(len(D)); np.maximum.at(hp,pi,hgt[bi]); kp=np.zeros(len(D),int)
big=np.argsort(A[bi]); sel=src[bi][big]==1; kp[pi[big][sel]]=cls[bi][big][sel]
bi,pi=bi[keep],pi[keep]
ta=np.zeros(len(D)); np.add.at(ta,pi,np.where(A[bi]>35,A[bi],0)); mx=np.zeros(len(D)); np.maximum.at(mx,pi,A[bi]); nb=np.bincount(pi,minlength=len(D))
o=np.argsort(A[bi]); yy=np.zeros(len(D),int); s2=yb[bi][o]>0; yy[pi[o][s2]]=yb[bi][o][s2]
D["farea"]=ta; D["fmax"]=mx; D["nb"]=nb; D["hgt"]=hp; D["occ"]=kp; D["yfp"]=yy
u,inv=np.unique(bi,return_inverse=True)
nl=n[u]; o2=np.concatenate([[0],np.cumsum(nl)]); ii=np.repeat(off[u],nl)+np.arange(o2[-1])-np.repeat(o2[:-1],nl)
np.savez(f"tab/{C}.bld.npz",bi=inv,pi=pi,area=A[u],cx=cx[u],cy=cy[u],off=o2,xy=XY[ii].astype(np.int32),src=src[u])
D.to_parquet(f"tab/{C}.2.parquet"); print(D[["farea","hgt","occ","yfp"]].gt(0).mean().round(2).to_dict(),flush=True)
