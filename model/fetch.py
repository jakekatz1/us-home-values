"""Resumable ArcGIS download, by object-id ranges. python3 fetch.py NAME   -> raw/NAME/*.json.gz
No owner names or mailing addresses are requested from any source."""
import sys,os,json,gzip,time,urllib.request,urllib.parse
from concurrent.futures import ThreadPoolExecutor
R="https://services%s.arcgis.com/%s/arcgis/rest/services/%s"
USS=R%("2","FiaPA4ga0iQKduv3","USA_Structures_View/FeatureServer/0")
LAC=R%("","RmCCgQtiZLDCtblq","")
uss=lambda f:(USS,"OCC_CLS,PRIM_OCC,HEIGHT,SQMETERS",f"FIPS='{f}'","OBJECTID",True)
S={
"la_roll":(LAC+"Assessor%20Parcel%20Data%20Roll%202026/FeatureServer/0","AIN,UseType,UseCode,YearBuilt,EffectiveYearBuilt,SQFTmain,Bedrooms,Bathrooms,Units,RecordingDate,Roll_LandValue,Roll_LandBaseYear,Roll_ImpValue,Roll_ImpBaseYear,SitusZIP5,CENTER_LAT,CENTER_LON","RollYear='2026'","OBJECTID",False),
"la_par":(LAC+"ASSR_PARCELS_25_View/FeatureServer/0","AIN","1=1","OBJECTID",True),
"ala":(R%("5","ROBnTHSNjoZ2Wm1P","Parcels/FeatureServer/0"),"APN,SitusZip,Land,Imps,LatestDocumentDate,LatestDocument_Prefix,UseCode","1=1","OBJECTID",True),
"scc":(R%("2","tcv2cMrq63AgvbHF","Parcels_Public_View/FeatureServer/0"),"APN,TRA,Year_Built,Document_Number,Sq_Ft_Rec,Situs_Address_Full","1=1","OBJECTID_1",True),
"ccc":("https://gis.cccounty.us/arcgis/rest/services/CCMAP/Assessment_Parcels_ArcPro/MapServer/0","APN,S_ZIP,C_DED_DT,USE_CODE,LAND_VALUE,IMP_VAL,TLA,GR_LND_AR,YR_BUILT,YR_HS_BLT,BLDG_SQFT","1=1","OBJECTID",True),
"son":(R%("1","P5Mv5GY5S66M8Z1Q","Parcels_Public/FeatureServer/0"),"APN,UseCode,UseCodeDescription,UseCodeType,LandSizeSqft,HasPool,Value601Land,Value601Structure,BuildingPrimarySize,BuildingPrimaryUnitCount,BuildingPrimaryYearBuilt,BuildingPrimaryBedRooms,BuildingPrimaryBaths,SaleRecordingDate,SaleSalesPrice,SaleTranserType,SaleMultiParcel,SalePriorRecordingDate,SalePriorSalesPrice","1=1","OBJECTID",True),
"sol":(R%("2","SCn6czzcqKAFwdGU","Parcels_Public_Aumentum/FeatureServer/0"),"parcelid,lotsize,usecode,use_desc,yrbuilt,valland,valimp,total_area,bedroom,bathroom,pool","1=1","objectid",True),
"sm":(R%("","PmM1Bg9qFLS54qH7","SAN_MATEO_COUNTY_ACTIVE_PARCELS_FGDB_/FeatureServer/0"),"APN,SITUS_CITY,UNIT_ADDR","1=1","OBJECTID",True),
"mar":(R%("6","T8eS7sop5hLmgRRH","PARCEL1/FeatureServer/0"),"Prop_ID","1=1","OBJECTID",True),
"nap":(R%("1","Ko5rxt00spOfjMqj","Napa_County_Public_Parcels/FeatureServer/1"),"*","1=1","OBJECTID",True),
}
for k,f in dict(sf="06075",sm="06081",scc="06085",ala="06001",ccc="06013",mar="06041",nap="06055",son="06097",sol="06095",la="06037").items(): S["b_"+k]=uss(f)
S["b_oc"]=uss("06059")
S["oc"]=("https://www.ocgis.com/arcpub/rest/services/LegalLotsAttributeOpenData/FeatureServer/0","AssessmentNo","AssessmentNo IS NOT NULL","OBJECTID",True)
def post(u,p,tries=8):
    d=urllib.parse.urlencode({**p,"f":p.get("f","json")}).encode()
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u+"/query",d,{"User-Agent":"home-value-map"}),timeout=240) as r:j=json.load(r)
            if "error" in j: raise RuntimeError(str(j["error"])[:200])
            return j
        except Exception as e: err=e; print("retry",i,str(e)[:160],flush=True); time.sleep(2+4*i)
    raise err
def run(n,workers=6):
    u,fl,w,oid,geom=S[n]; os.makedirs(f"raw/{n}",exist_ok=True)
    idf=f"raw/{n}/ids.json"
    if os.path.exists(idf): ids=json.load(open(idf))
    else:
        ids=[]
        while True:  # the server caps an id list at 1,000,000
            c=post(u,{"where":f"({w}) AND {oid}>{ids[-1] if ids else -1}","returnIdsOnly":"true","orderByFields":oid}).get("objectIds") or []
            ids+=sorted(c); print(n,"ids",len(ids),flush=True)
            if not c: break
        json.dump(ids,open(idf,"w"))
    P=1000 if n in("la_roll",) else 2000
    ch=[ids[i:i+P] for i in range(0,len(ids),P)]
    def one(i):
        f=f"raw/{n}/{i:05d}.json.gz"
        if os.path.exists(f): return
        c=ch[i]
        d=post(u,{"where":f"({w}) AND {oid}>={c[0]} AND {oid}<={c[-1]}","outFields":fl,"returnGeometry":str(geom).lower(),"outSR":4326,"geometryPrecision":6,"returnZ":"false","returnM":"false"})
        rows=[]
        for x in d["features"]:
            a=x["attributes"]
            if n=="nap": a={k:v for k,v in a.items() if not any(t in k.upper() for t in("OWN","MAIL","NAME","CAREOF"))}
            rows.append([a,(x.get("geometry")or{}).get("rings")] if geom else [a])
        if len(rows)<len(c): print("short",i,len(rows),len(c),d.get("exceededTransferLimit"),flush=True)
        with gzip.open(f+".t","wt",compresslevel=3) as o: json.dump(rows,o,separators=(",",":"))
        os.rename(f+".t",f)
    t=time.time()
    with ThreadPoolExecutor(workers) as ex:
        for k,_ in enumerate(ex.map(one,range(len(ch)))):
            if k%100==0: print(n,k,len(ch),round(time.time()-t),flush=True)
    print(n,"done",len(ids),round(time.time()-t),flush=True)
for n in sys.argv[1:]: 
    try: run(n)
    except Exception as e: print(n,"FAILED",e,flush=True)
