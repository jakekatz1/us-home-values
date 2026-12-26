"""One table of homes per county: python3 prep.py la|sf|ala|scc|ccc|son|sol|sm|mar|nap -> tab/X.parquet + tab/X.geom.npy (parcel polygons)"""
import sys,gzip,json,glob,datetime,re,numpy as np,pandas as pd,shapely
C=sys.argv[1]
def num(v):
    try: return float(v)
    except: return 0.
UTC=datetime.timezone.utc
def ms(v): return pd.Timestamp(v,unit="ms") if v is not None and v>0 else pd.NaT
def rings(rs):
    if not rs: return None
    rs=[np.asarray(r,float) for r in rs if len(r)>3]
    if not rs: return None
    def a(r): x,y=r[:,0]-r[0,0],r[:,1]-r[0,1]; return (np.dot(x[:-1],y[1:])-np.dot(x[1:],y[:-1]))/2
    # esri: outer clockwise (negative)
    out=[r for r in rs if a(r)<0] or [max(rs,key=lambda r:abs(a(r)))]
    ho=[r for r in rs if a(r)>0] if len(out)<len(rs) else []
    if len(out)==1: return shapely.polygons(out[0])
    return shapely.multipolygons([shapely.polygons(o) for o in out])
def load(n):
    for f in sorted(glob.glob(f"raw/{n}/0*.gz")):
        for r in json.load(gzip.open(f,"rt")): yield r
rows=[];geo=[]
def add(id,typ,g,zip=0,lot=0,sq=0,bd=0,ba=0,yb=0,un=1,val=0,sd=None,price=0,base=0):
    rows.append((str(id),typ,int(num(str(zip)[:5])),lot,sq,bd,ba,int(num(yb)),un,val,sd,price,base)); geo.append(g)
if C=="la":
    R={}
    for (a,) in load("la_roll"):
        t=a["UseType"]
        if t in("SFR","CND","R-I"): R[a["AIN"]]=a
    seen=set()
    G={}
    for a,g in load("la_par"):
        k=a["AIN"]
        if k in R and g and k not in G: G[k]=rings(g)
    for k,a in R.items():
        g=G.get(k); T={"SFR":"h","CND":"c","R-I":"m"}[a["UseType"]]
        pt=shapely.points(num(a["CENTER_LON"]),num(a["CENTER_LAT"]))
        lb,ib=a["Roll_LandBaseYear"],a["Roll_ImpBaseYear"]
        add(k,T,g if g is not None else pt,a["SitusZIP5"],0,num(a["SQFTmain"]),num(a["Bedrooms"]),num(a["Bathrooms"]),a["YearBuilt"],num(a["Units"]) or 1,num(a["Roll_LandValue"])+num(a["Roll_ImpValue"]),ms(a["RecordingDate"]),0,int(num(lb)) if lb==ib else -1)
elif C=="ala":
    for a,g in load("ala"):
        u=(a["UseCode"] or "")
        T="h" if u[:2] in("11","12","13","14","15","16","18","19") and u!="1500" else "c" if u[:2]=="73" or u=="1500" else "m" if u[:2] in("21","22","23","24","25","26","27","28","71","72","77") else None
        if T and g: add(a["APN"],T,rings(g),a["SitusZip"],val=num(a["Land"])+num(a["Imps"]),sd=ms(a["LatestDocumentDate"]))
elif C=="scc":
    for a,g in load("scc"):
        if g:
            z=re.search(r"CA (\d{5})",a["Situs_Address_Full"] or ""); add(a["APN"],"?",rings(g),z and z[1] or 0,num(a["Sq_Ft_Rec"]),yb=a["Year_Built"])
elif C=="sm":
    for a,g in load("sm"):
        if g: add(a["APN"],"?",rings(g))
elif C=="mar":
    for a,g in load("mar"):
        if g: add(a["Prop_ID"],"?",rings(g))
elif C=="ccc":
    for a,g in load("ccc"):
        u=a["USE_CODE"]; T={11:"h",12:"h",13:"h",14:"h",19:"h",61:"h",15:"c",16:"c",29:"c",21:"m",22:"m",23:"m",24:"m",25:"m",26:"m",27:"m"}.get(u)
        if T and g: 
            d=a["C_DED_DT"]; sd=pd.to_datetime(d,format="%Y%m%d",errors="coerce") if d else None
            add(a["APN"],T,rings(g),a["S_ZIP"],num(a["GR_LND_AR"]),num(a["TLA"]),0,0,a["YR_HS_BLT"] or a["YR_BUILT"],1,num(a["LAND_VALUE"])+num(a["IMP_VAL"]),sd)
elif C=="son":
    M={"0010":"h","0051":"h","0017":"h","0015":"c","0011":"c","0052":"m","0023":"h","0021":"m","0022":"m","0031":"m","0041":"m"}
    for a,g in load("son"):
        u=a["UseCode"] or ""; d=(a["UseCodeDescription"] or "")
        T=M.get(u) or ("h" if "SFD" in d or "SINGLE FAM" in d else "m" if any(t in d for t in("PLEX","APARTMENT","UNITS/")) and a["UseCodeType"]!="Commercial" else None)
        if T and g: add(a["APN"],T,rings(g),0,num(a["LandSizeSqft"]),num(a["BuildingPrimarySize"]),num(a["BuildingPrimaryBedRooms"]),num(a["BuildingPrimaryBaths"]),a["BuildingPrimaryYearBuilt"],num(a["BuildingPrimaryUnitCount"]) or 1,num(a["Value601Land"])+num(a["Value601Structure"]),ms(a["SaleRecordingDate"]),num(a["SaleSalesPrice"]) if a["SaleTranserType"] in("FV","fv") and not a["SaleMultiParcel"] else 0)
elif C=="sol":
    for a,g in load("sol"):
        u=a["usecode"] or ""; d=a["use_desc"] or ""
        T="c" if u in("1500","1014") else "h" if u[:2]=="10" or u in("1191","1192") else "m" if u[:1]=="2" and "RES" in d else None
        if T and g: add(a["parcelid"],T,rings(g),0,num(a["lotsize"]),num(a["total_area"]),num(a["bedroom"]),num(a["bathroom"]),a["yrbuilt"],1,num(a["valland"])+num(a["valimp"]))
elif C=="nap":
    for a,g in load("nap"):
        u=(a["Landuse1"] or "").strip(); T="c" if u[:2]=="12" else "h" if u[:2]=="11" or u in("31","32") else "m" if u[:2] in("21","22","23","24") or u=="312" else None
        if T and g: add(a["ASMT"],T,rings(g),a["Zip"],num(a["Prcl_Size_SqFt"]) or num(a["Acres"])*43560,num(a["Building_Size_SqFt"]),num(a["BedroomsCount"]),num(a["FullBathsCount"])+.5*num(a["HalfBathsCount"]),a["YearBuilt"],1,num(a["TotalLandImprValue"]),ms(a["CurrentDocumentDate"]))
elif C=="sf":
    P={};MB={}
    for l in gzip.open("raw/sf_par.gz","rt"):
        r=json.loads(l)
        if r.get("shape"): P[r["blklot"]]=shapely.geometry.shape(r["shape"]) ; MB[r["blklot"]]=r["mapblklot"]
    old={}
    for y in("24","23"):
        for l in gzip.open(f"raw/sf_roll{y}.gz","rt"):
            r=json.loads(l); old.setdefault(r["parcel_number"],{})[y]=num(r.get("assessed_land_value"))+num(r.get("assessed_improvement_value"))
    ex=[]
    for l in gzip.open("raw/sf_roll25.gz","rt"):
        r=json.loads(l); pc=r.get("property_class_code") or ""; u=r.get("use_code")
        T="c" if pc in("Z","LZ","ZBM","ZEU","CO","TIC","TH","THBM") else "h" if u=="SRES" else "m" if u=="MRES" and pc[:1] in("F","A","D") else None
        if not T: continue
        k=r["parcel_number"]; g=P.get(k)
        if g is None:
            if "the_geom" not in r: continue
            g=shapely.points(*r["the_geom"]["coordinates"])
        ba=num(r.get("number_of_bathrooms"))
        add(k,T,g,0,num(r.get("lot_area")),num(r.get("property_area")),num(r.get("number_of_bedrooms")),ba,r.get("year_property_built") or 0,num(r.get("number_of_units")) or 1,num(r.get("assessed_land_value"))+num(r.get("assessed_improvement_value")),pd.to_datetime(r.get("current_sales_date"),errors="coerce"))
        o=old.get(k,{}); ex.append((o.get("24",0),o.get("23",0),r.get("property_location")))
D=pd.DataFrame(rows,columns="id typ zip lot sq bd ba yb un val sd price base".split()); D["sd"]=pd.to_datetime(D["sd"])
if C=="sf": D["v24"],D["v23"],D["addr"]=zip(*ex)
G=np.array(geo,dtype=object); ok=~pd.isna(G); D=D[ok].reset_index(drop=True); G=G[ok]
c=shapely.centroid(G); D["lon"]=shapely.get_x(c); D["lat"]=shapely.get_y(c)
k=np.cos(np.radians(D.lat.values)); D["parea"]=shapely.area(G)*111320*110574*k*10.7639  # sq ft
import os; os.makedirs("tab",exist_ok=True); D.to_parquet(f"tab/{C}.parquet"); np.save(f"tab/{C}.geom.npy",shapely.to_wkb(G),allow_pickle=True)
print(C,len(D),D.typ.value_counts().to_dict(),"sq",(D.sq>0).mean().round(2),"yb",(D.yb>0).mean().round(2),"sd2020+",(D.sd>="2020").sum(),flush=True)
