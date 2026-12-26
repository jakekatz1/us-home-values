"""Florida DOR parcels: attributes first (fast), then positions of the homes only. No owner fields requested."""
import json,gzip,os,time,urllib.request,urllib.parse,sys
from concurrent.futures import ThreadPoolExecutor
U="https://services9.arcgis.com/Gh9awoU677aKree0/arcgis/rest/services/Florida_Statewide_Cadastral/FeatureServer/0/query"
F="OBJECTID,CO_NO,PARCEL_ID,DOR_UC,JV,LND_VAL,LND_SQFOOT,IMP_QUAL,EFF_YR_BLT,ACT_YR_BLT,TOT_LVG_AR,NO_RES_UNT,SPEC_FEAT_,QUAL_CD1,VI_CD1,SALE_PRC1,SALE_YR1,SALE_MO1,M_PAR_SAL1,QUAL_CD2,VI_CD2,SALE_PRC2,SALE_YR2,SALE_MO2,M_PAR_SAL2,NBRHD_CD,PHY_ZIPCD"
C={16,23,26,39,58,59,60,61,62,69}; UC={"001","004","005","008"}; R=[(690000,1470000),(2330000,2925000),(3280000,4020000),(5650000,6390000),(6560000,8950000),(9660000,10040000)]
def post(p,to,n=14):
    for i in range(n):
        try:
            j=json.load(urllib.request.urlopen(urllib.request.Request(U,urllib.parse.urlencode({**p,"f":"json"}).encode(),{"User-Agent":"home-value-map"}),timeout=to))
            if "error" in j: raise RuntimeError(str(j["error"])[:120])
            return j
        except Exception as e: err=e; time.sleep(1+i)
    raise err
def save(f,r):
    with gzip.open(f+".t","wt",compresslevel=3) as o: json.dump(r,o,separators=(",",":"))
    os.rename(f+".t",f)
def go(d,ch,fn,W):
    t=time.time(); bad=0; os.makedirs(d,exist_ok=True)
    def one(a):
        f=f"{d}/{a}.json.gz"
        if os.path.exists(f): return 0
        try: save(f,fn(a)); return 0
        except Exception as e: print("FAIL",a,str(e)[:90],flush=True); return 1
    with ThreadPoolExecutor(W) as ex:
        for k,b in enumerate(ex.map(one,ch)):
            bad+=b
            if k%100==0: print(d,k,len(ch),bad,round(time.time()-t),flush=True)
    print(d,"DONE bad",bad,flush=True)
A=[a for lo,hi in R for a in range(lo,hi,2000)]
go("raw2/fla",A,lambda a:[list(x["attributes"].values()) for x in post({"where":f"OBJECTID>={a} AND OBJECTID<{a+2000}","outFields":F,"returnGeometry":"false"},60)["features"] if x["attributes"]["CO_NO"] in C and x["attributes"]["DOR_UC"] in UC],6)
ids=sorted(r[0] for a in A if os.path.exists(f"raw2/fla/{a}.json.gz") for r in json.load(gzip.open(f"raw2/fla/{a}.json.gz"))); print("homes",len(ids),flush=True); json.dump(ids,open("raw2/fl.ids","w"))
def cen(k):
    c=ids[k*1000:(k+1)*1000]; own=set(c); d=c[-1]-c[0]+1
    w=f"OBJECTID>={c[0]} AND OBJECTID<={c[-1]}" if d<=1500 else "OBJECTID IN ("+",".join(map(str,c))+")"
    return [[x["attributes"]["OBJECTID"],round(x["centroid"]["x"],6),round(x["centroid"]["y"],6)] for x in post({"where":w,"outFields":"OBJECTID","returnGeometry":"false","returnCentroid":"true","outSR":4326},14)["features"] if x.get("centroid") and x["attributes"]["OBJECTID"] in own]
go("raw2/flc",range((len(ids)+999)//1000),cen,4)
