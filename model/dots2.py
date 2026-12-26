"""Bay Area and LA dots again, now with the number of homes per building, plus homes whose building wasn't in the outlines."""
import numpy as np,pandas as pd
def make():
    d0=np.load("web/dots.npz"); d0=[d0[f"arr_{i}"] for i in range(5)]; out=[];lost=[]
    for c in "la sf ala scc ccc son sol sm mar nap".split():
        D=pd.read_parquet(f"web/{c}.final.parquet"); T=pd.read_parquet(f"tab/{c}.4.parquet"); assert len(T)==len(D) and (T.id.values==D.id.values).all(),c
        for k in("un","sq","farea","nb"): D[k]=T[k].values
        ok=np.isfinite(D.v.values)&(D.v.values>20000); big=((D.typ=="m")&((D.un>4)|((D.sq.isna()|(D.un<=1))&(D.farea>3600))|(D.farea>7000))).values; nobld=ok&~big&(D.nb.values==0)&(D.typ.values!="?"); ok&=~big&(D.nb.values!=0); v=np.clip(D.v.values,2e4,1.2e8)
        L=D[nobld]; lost.append(L.assign(c=c)[["lon","lat","v","typ","sq","c"]])
        o=pd.read_parquet(f"tab/{c}.3.parquet",columns=["id"]).id.values
        if len(o)!=len(D):
            mp=np.full(len(o),-1); j=0; ids=D.id.values
            for i,a in enumerate(o):
                if j<len(ids) and a==ids[j]: mp[i]=j; j+=1
            assert j==len(ids),(c,j,len(ids))

        else: mp=np.arange(len(o))
        B=np.load(f"tab/{c}.bld.npz"); pi=mp[B["pi"]]; bi=B["bi"]; k=pi>=0; pi,bi=pi[k],bi[k]; k=ok[pi]; pi,bi=pi[k],bi[k]; od=np.lexsort((v[pi],bi)); pi,bi=pi[od],bi[od]; u,s,n=np.unique(bi,return_index=True,return_counts=True); m=pi[s+n//2]; A=B["area"][u]; q=A>28; u,m,n,A=u[q],m[q],n[q],A[q]
        od=np.lexsort((-A,m)); f=np.ones(len(od),bool); f[1:]=m[od][1:]!=m[od][:-1]; main=np.zeros(len(od),bool); main[od[f]]=True
        out.append((B["cx"][u][main],B["cy"][u][main],v[m][main],np.sqrt(A[main]/np.pi),n[main],D.typ.values[m][main],(np.isin(c,["scc","sm","mar","ala"])|D.sq.isna().values)[m][main])); print(c,"dots",main.sum(),"homes without a building outline",len(L),L.typ.value_counts().to_dict(),flush=True)
    z=[np.concatenate(x) for x in zip(*out)]; print("before",len(d0[0]),"now",len(z[0])); return z,d0,pd.concat(lost)
if __name__=="__main__":
    z,d0,L=make(); same=len(z[0])==len(d0[0]) and np.array_equal(z[0],d0[0]); print("same buildings",same, "value match",np.mean(np.abs(z[2]-d0[2])/d0[2]<.01) if same else "")
    q=L[L.lon.between(-122.397,-122.386)&L.lat.between(37.765,37.778)]; print("mission bay without outline",len(q))
    np.savez("web/dots2.npz",x=z[0],y=z[1],v=z[2],rad=z[3],n=z[4],t=z[5].astype(str),rough=z[6]); L.to_parquet("web/lost.parquet")
