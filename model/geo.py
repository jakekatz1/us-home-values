"""Add ZIP, census block group values to every home."""
import shapefile,shapely,numpy as np,pandas as pd
def rd(f,key):
    r=shapefile.Reader(f); ks=[];gs=[]
    for s in r.iterShapeRecords():
        b=s.shape.bbox
        if b[2]<-124 or b[0]>-116.5 or b[1]>39.6 or b[3]<32.5: continue
        ks.append(s.record[key]); gs.append(shapely.geometry.shape(s.shape.__geo_interface__))
    return np.array(ks),np.array(gs,dtype=object)
zk,zg=rd("geo/cb_2020_us_zcta520_500k","ZCTA5CE20"); bk,bg=rd("geo/cb_2024_06_bg_500k","GEOID")
def acs(t):
    d={}
    for l in open(f"geo/{t}.dat"):
        p=l.split("|")
        if p[0].startswith(("1500000US06","1400000US06")):
            try:v=float(p[1])
            except:continue
            if v>0:d[p[0][9:]]=v
    return d
A={t:acs(t) for t in("b25077","b19013","b25018")}
def look(d): return np.array([d.get(k) or d.get(k[:11]) or np.nan for k in bk])
V,I,R=(look(A[t]) for t in("b25077","b19013","b25018"))
zt,bt=shapely.STRtree(zg),shapely.STRtree(bg)
def near(t,P):
    out=np.full(len(P),-1); q=t.query(P,predicate="intersects"); out[q[0]]=q[1]; m=out<0
    if m.any(): out[m]=t.nearest(P[m])
    return out
for c in "sf sm mar ala scc ccc son sol nap la".split():
    D=pd.read_parquet(f"tab/{c}.2.parquet"); P=shapely.points(D.lon.values,D.lat.values)
    z=near(zt,P); b=near(bt,P); D["zcta"]=zk[z].astype(int); D["bg"]=bk[b]; D["bv"]=V[b]; D["bi"]=I[b]; D["br"]=R[b]
    D.to_parquet(f"tab/{c}.3.parquet"); print(c,len(D),D.bv.notna().mean().round(3),((D.zip==D.zcta)|(D.zip==0)).mean().round(3),flush=True)
