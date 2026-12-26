"""Co-op buildings: typical apartment price from the building's own sales, pulled toward nearby co-ops. Tested by hiding each sale."""
from model2 import *
H=pd.read_parquet("tab2/nycp.parquet"); S=pd.read_parquet("tab2/nycp.s.parquet"); H["typ"]="c"; zc=zcta(H.lon.values,H.lat.values); H["zz"]=np.where(np.isin(H["zip"],ZI),H["zip"],zc); I,inv=index(H); H["znow"]=I[inv,-1]
row=pd.Series(np.arange(len(H)),index=H.id.values); r=S.id.map(row).values; m=mon(S.date); y=np.log(S.price.values*I[inv[r],-1]/I[inv[r],m]/H.znow.values[r]); age=NM-1-m; k=(age<=60)&(np.abs(y)<2.5); r,y,age=r[k],y[k],age[k]
def tr(X): return np.column_stack([X.lon.values*84.4,X.lat.values*111.3])
def est(r,y,age,q,skip=None):
    w=np.exp(-age/24); n=len(H); sw=np.bincount(r,w,n); sy=np.bincount(r,w*y,n); mu=np.divide(sy,sw,out=np.zeros(n),where=sw>0); has=np.nonzero(sw>.5)[0]; t=cKDTree(tr(H)[has]); d,i=t.query(tr(H)[q],k=12); j=has[i]; W=np.minimum(sw[j],8)/(d+.08); W[j==q[:,None]]=0; nb=(W*mu[j]).sum(1)/W.sum(1); return sw,sy,nb
sw,sy,nb=est(r,y,age,np.arange(len(H))); lam=1.2
P=(sy+lam*nb)/(sw+lam); c=age<=12; w=np.exp(-age/24); o=(sy[r]-w*y+lam*nb[r])/(sw[r]-w+lam); e=np.abs(np.exp(o-y)-1)
for b in(0,5,20,60): q=c&(sw[r]>=b); print("buildings with weight >=",b,"n",q.sum(),"typical miss (one apartment vs the building's typical price)",round(np.median(e[q])*100,1),"within20",round((e[q]<.2).mean()*100))
# what is shown is the building's typical apartment: test that median of last-year sales against the estimate made from older sales only
old=age>12; sw2,sy2,nb2=est(r[old],y[old],age[old],np.arange(len(H))); P2=(sy2+lam*nb2)/(sw2+lam); g=pd.DataFrame(dict(r=r[c],y=y[c])).groupby("r").y.agg(["median","size"]); g=g[g["size"]>=5]; ee=np.abs(np.exp(P2[g.index]-g["median"])-1); print("building's typical apartment, last 12 months hidden: n",len(g),"typical miss",round(np.median(ee)*100,1),"within20",round((ee<.2).mean()*100))
H["est"]=np.exp(P)*H.znow; H["known"]=sw>=1.5; print(H.known.mean(),(H.un*H.known).sum(),H.est.describe()); H.to_parquet("tab2/nycp.est.parquet")
