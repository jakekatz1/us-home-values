"""python3 get2.py NAME...  -> raw2/NAME/*.json.gz  Resumable. Owner names and mailing addresses are never requested."""
import sys,os,json,gzip,time,csv,io,urllib.request,urllib.parse
from concurrent.futures import ThreadPoolExecutor
R="https://services%s.arcgis.com/%s/arcgis/rest/services/%s"; D="https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Property_and_Land_WebMercator/MapServer/"; FX=R%("1","ioennV6PpG5Xodq0","%s")
CO="countyName='%s'"
S={ # url, fields, where, oid, geometry: c=centroid p=point g=simplified shape -=none
"ma":(R%("1","hGdibHYSPO59RG1h","Massachusetts_Property_Tax_Parcels/FeatureServer/0"),"LOC_ID,TOWN_ID,BLDG_VAL,LAND_VAL,TOTAL_VAL,FY,LOT_SIZE,LS_DATE,LS_PRICE,USE_CODE,YEAR_BUILT,BLD_AREA,UNITS,RES_AREA,NUM_ROOMS,STORIES,STYLE,ZIP","1=1","OBJECTID","c"),
"nj":(R%("2","XVOqAjTOJ5P6ngMu","Parcels_Composite_NJ_WM/FeatureServer/0"),"PAMS_PIN,COUNTY,MUN_NAME,PROP_CLASS,LAND_VAL,IMPRVT_VAL,NET_VALUE,BLDG_DESC,CALC_ACRE,BLDG_CLASS,DEED_DATE,YR_CONSTR,SALES_CODE,SALE_PRICE,DWELL,ZIP5","PROP_CLASS='2' AND COUNTY IN ('BERGEN','HUDSON','ESSEX','PASSAIC','UNION','MORRIS','MIDDLESEX','MONMOUTH','SOMERSET','MERCER','CAMDEN','BURLINGTON','GLOUCESTER')","OBJECTID","c"),
"den":(R%("1","zdB7qR0BtYrg0Xpl","ODC_PROP_PARCELS_A/FeatureServer/245"),"SCHEDNUM,D_CLASS_CN,APPRAISED_LAND_VALUE,APPRAISED_IMP_VALUE,APPRAISED_TOTAL_VALUE,LAND_AREA,RES_ORIG_YEAR_BUILT,RES_ABOVE_GRADE_AREA,TOT_UNITS,ASAL_INSTR,SALE_DATE,SALE_PRICE,SITUS_ZIP","1=1","OBJECTID","c"),
"co":("https://gis.colorado.gov/public/rest/services/Address_and_Parcel/Colorado_Public_Parcels/FeatureServer/0","countyName,parcel_id,landSqft,landAcres,landUseDsc,saleDate,salePrice,apprValTot,sitAddZip","countyName IN ('Adams','Arapahoe','Jefferson','Boulder','Broomfield','Douglas')","OBJECTID","g"),
"sd":("https://geo.sandag.org/server/rest/services/Hosted/Parcels/FeatureServer/0","apn,parcelid,asr_land,asr_impr,asr_total,doctype,docdate,acreage,ownerocc,asr_landuse,unitqty,year_effective,total_lvg_area,bedrooms,baths,pool,par_view,usable_sq_feet,qual_class_shape,situs_zip,x_coord,y_coord","asr_landuse BETWEEN 10 AND 19","objectid","-"),
"mar":("https://gis.mcassessor.maricopa.gov/arcgis/rest/services/Parcels/MapServer/0","APN,PHYSICAL_ZIP,LONGITUDE,LATITUDE,DEED_DATE,SALE_DATE,SALE_PRICE,LAND_SIZE,CONST_YEAR,LIVING_SPACE,TAX_YR_CUR,FCV_CUR,FCV_PREV,LPV_CUR,PUC,LC_CUR","LIVING_SPACE IS NOT NULL","OBJECTID","-"),
"pdx":("https://www.portlandmaps.com/arcgis/rest/services/Public/Taxlots/MapServer/0","STATE_ID,PROP_CODE,PRPCD_DESC,LANDUSE,YEARBUILT,BLDGSQFT,BEDROOMS,FLOORS,UNITS,LANDVAL3,BLDGVAL3,TOTALVAL3,TOTALVAL2,SALEDATE,SALEPRICE,A_T_SQFT,COUNTY,SITEZIP","TOTALVAL3>20000","OBJECTID","g"),
"md":("https://mdgeodata.md.gov/imap/rest/services/PlanningCadastre/MD_PropertyData/MapServer/0","JURSCODE,ACCTID,RESITYP,PREMZIP,LU,LANDAREA,LUOM,YEARBLT,SQFTSTRC,STRUGRAD,STRUCNST,STRUSTYL,STRUBLDG,CONVEY1,TRADATE,CONSIDR1,NFMLNDVL,NFMIMPVL,NFMTTLVL,LASTASSD,BLDG_STORY,BLDG_UNITS,PTYPE","JURSCODE IN ('MONT','PRIN','ANNE','HOWA','BACI','BACO','FRED','CHAR','HARF','CARR') AND NFMIMPVL>0","OBJECTID","p"),
"dcown":(D+"40","SSL,ASSESSMENT,USECODE,LANDAREA,PROPTYPE,NEWLAND,NEWIMPR,UNDERLIES_CONDO","1=1","OBJECTID","g"),
"dcres":(D+"25","SSL,BATHRM,HF_BATHRM,AC,NUM_UNITS,BEDRM,AYB,YR_RMDL,EYB,STORIES,SALEDATE,PRICE,QUALIFIED,GBA,BLDG_NUM,STRUCT,GRADE,CNDTN,FIREPLACES,USECODE,LANDAREA","1=1","OBJECTID","-"),
"dccon":(D+"24","SSL,CMPLX_NUM,AYB,YR_RMDL,EYB,BEDRM,BATHRM,HF_BATHRM,SALEDATE,PRICE,QUALIFIED,LIVING_GBA,USECODE","1=1","OBJECTID","-"),
"dcits":(D+"53","SSL,ASSESSMENT,USECODE","1=1","OBJECTID","-"),
"dcrel":(D+"52","SSL,REGIME,MAT_SSL,ASSESSMENT","1=1","OBJECTID","-"),
"ffres":(FX%"XB_All_Residential/FeatureServer/0","NBHD,PARCEL_PIN,CALCACRES,LUC_DESC,YRBLT,FIXBATH,FIXHALF,SFLA,CDU_DESC,STYLE_DESC,GRADE_DESC","1=1","OBJECTID_1","p"),
"ffval":(FX%"Tax_Administration_Real_Estate_Assessed_Values/FeatureServer/0","PARID,TAXYR,APRLAND,APRBLDG,APRTOT,PRITOT","1=1","OBJECTID","-"),
"ffsal":(FX%"Tax_Administration_Real_Estate_Sales_Data/FeatureServer/0","PARID,SALEDT,PRICE,SALEVAL_DESC","SALEDT>=DATE '2019-01-01' AND PRICE>50000","OBJECTID","-"),
}
for i in range(7): S[f"msp{i}"]=(f"https://arcgis.metc.state.mn.us/data1/rest/services/parcels/Parcels/FeatureServer/{i}","COUNTY_PIN,CO_NAME,ZIP,ACRES_POLY,EMV_LAND,EMV_BLDG,EMV_TOTAL,MKT_YEAR,USECLASS1,DWELL_TYPE,HOME_STYLE,FIN_SQ_FT,GARAGESQFT,YEAR_BUILT,NUM_UNITS,SALE_DATE,SALE_VALUE","EMV_BLDG>0","OBJECTID","c")
G_="https://www.ocgis.com/arcpub/rest/services/"
S["oc_lot"]=(G_+"LegalLotsAttributeOpenData/FeatureServer/0","AssessmentNo,LotType,LegalStartDate,DocRefNo,LandVal,ImprovedVal,SiteZip5","AssessmentNo IS NOT NULL","OBJECTID","g")
S["oc_con"]=(G_+"Treasurer_Tax_Collector/TTC_Final/MapServer/0","AssessmentNo,LotType,DocRefNo,alv,aiv","UseDqLanduse='112'","OBJECTID","g")
S["oc_use"]=(G_+"Treasurer_Tax_Collector/TTC_Final/MapServer/0","AssessmentNo,UseDqLanduse,alv,aiv","AssessmentNo IS NOT NULL","OBJECTID","-")
S["oc_21"]=(G_+"Treasurer_Tax_Collector/21_22_Secured_Property_Tax_Information/MapServer/0","APN,ALV,AIV,TAV","1=1","OBJECTID","-")
S["oc_par"]=(G_+"Map_Layers/Parcels/MapServer/0","ASSESSMENT_NO,YEAR_BUILT,NBR_BEDROOMS","1=1","OBJECTID","-")
S["kcp"]=("https://gismaps.kingcounty.gov/arcgis/rest/services/Property/KingCo_PropertyInfo/MapServer/2","PIN,ZIP5,LOTSQFT,APPRLNDVAL,APPR_IMPR,PREUSE_CODE,PREUSE_DESC,PROPTYPE","1=1","OBJECTID","g")
def req(u,p=None,t=200,tries=9):
    d=urllib.parse.urlencode(p).encode() if p else None
    for i in range(tries):
        try:
            b=urllib.request.urlopen(urllib.request.Request(u,d,{"User-Agent":"home-value-map"}),timeout=t).read(); j=json.loads(b)
            if isinstance(j,dict) and "error" in j: raise RuntimeError(str(j["error"])[:160])
            return j
        except Exception as e: err=e; time.sleep(2+3*i)
    raise err
def save(f,r):
    with gzip.open(f+".t","wt",compresslevel=3) as o: json.dump(r,o,separators=(",",":"))
    os.rename(f+".t",f)
def arc(n,W=5):
    u,fl,w,oid,geo=S[n]; os.makedirs(f"raw2/{n}",exist_ok=True); idf=f"raw2/{n}.ids"
    if os.path.exists(idf): ids=json.load(open(idf))
    else:
        ids=[]
        while True:
            c=req(u+"/query",{"f":"json","where":f"({w}) AND {oid}>{ids[-1] if ids else -1}","returnIdsOnly":"true","orderByFields":oid}).get("objectIds") or []; c=sorted(c); ids+=c
            if len(c)<100: break
        json.dump(ids,open(idf,"w"))
    P=1000 if n in("co","mar","pdx","kcp","oc_con","oc_use","oc_21","oc_par") else 2000; ch=[ids[i:i+P] for i in range(0,len(ids),P)]; print(n,"rows",len(ids),flush=True)
    def one(i):
        f=f"raw2/{n}/{i:05d}.json.gz"
        if os.path.exists(f): return 0
        c=ch[i]; p={"f":"json","where":f"({w}) AND {oid}>={c[0]} AND {oid}<={c[-1]}","outFields":fl,"returnGeometry":str(geo in"pg").lower(),"outSR":4326,"geometryPrecision":6}
        if geo=="c": p["returnCentroid"]="true"
        if geo=="g": p["maxAllowableOffset"]=.00004
        try: d=req(u+"/query",p)
        except Exception as e: print(n,"FAIL",i,e,flush=True); return 1
        r=[]
        for x in d["features"]:
            a=x["attributes"]; g=x.get("centroid") or x.get("geometry"); X=Y=None
            if g and "x" in g: X,Y=g["x"],g["y"]
            elif g and g.get("rings"):
                q=max(g["rings"],key=len); A=cx=cy=0; x0,y0=q[0]
                for (a1,b1),(a2,b2) in zip(q,q[1:]): k=(a1-x0)*(b2-y0)-(a2-x0)*(b1-y0); A+=k; cx+=(a1+a2-2*x0)*k; cy+=(b1+b2-2*y0)*k
                X,Y=(x0+cx/(3*A),y0+cy/(3*A)) if A else (x0,y0)
            r.append([*a.values(),X and round(X,6),Y and round(Y,6)])
        if len(r)<len(c) and n!="ma": print(n,"short",i,len(r),len(c),flush=True)
        save(f,{"k":[*(d["features"][0]["attributes"] if r else []),"X","Y"],"r":r}); return 0
    t=time.time(); bad=0
    with ThreadPoolExecutor(W) as ex:
        for k,b in enumerate(ex.map(one,range(len(ch)))):
            bad+=b
            if k%200==0: print(n,k,len(ch),bad,round(time.time()-t),flush=True)
    print(n,"DONE bad",bad,round(time.time()-t),flush=True)
N="https://data.cityofnewyork.us/resource/%s.json"; K="https://datacatalog.cookcountyil.gov/resource/%s.json"
Q={"nyc_s1":(N%"w2pb-icbu","borough,block,lot,building_class_at_time_of,residential_units,total_units,gross_square_feet,address,sale_price,sale_date","sale_price>50000 AND sale_date>='2019-01-01'"),
"nyc_s2":(N%"usep-8jbt","borough,block,lot,building_class_at_time_of,residential_units,total_units,gross_square_feet,address,sale_price,sale_date","sale_price>50000 AND sale_date>='2026-01-01'"),
"nyc_pl":(N%"64uk-42ks","bbl,condono,zipcode,bldgclass,lotarea,bldgarea,resarea,comarea,numbldgs,numfloors,unitsres,unitstotal,yearbuilt,yearalter1,yearalter2,assessland,assesstot,builtfar,latitude,longitude","unitsres>0"),
"nyc_v":(N%"8y4t-faws","boro,block,lot,year,bldg_class,curmktland,curmkttot,gross_sqft,units,coop_apts,yrbuilt,zip_code,lot_frt,bld_story,condo_number","year='2027' AND rectype='1'"),
"nyc_c":(N%"p8u6-a6it","*",None),
"ck_s":(K%"wvhk-k5uv","pin,class,sale_date,sale_price,is_multisale,num_parcels_sale,deed_type,sale_filter_same_sale_within_365,sale_filter_less_than_10k,sale_filter_deed_type","sale_date>='2019-01-01' AND sale_price>30000"),
"ck_c":(K%"x54s-btds","pin,card,class,char_yrblt,char_bldg_sf,char_land_sf,char_beds,char_rooms,char_fbath,char_hbath,char_type_resd,char_cnst_qlty,char_gar1_size,char_bsmt,char_bsmt_fin,char_ext_wall,char_repair_cnd,char_use,char_air,char_apts","year=2026"),
"ck_k":(K%"3r7i-mrz4","pin,class,char_yrblt,char_building_sf,char_unit_sf,char_bedrooms,char_full_baths,char_building_pins,is_parking_space,is_common_area","year=2026"),
"ck_u":(K%"pabr-t5kh","pin,class,lon,lat,zip_code,nbhd_code",None),
"ck_v":(K%"uzyt-m557","pin,year,class,mailed_tot,certified_tot,board_tot","year=2026"),
"ck_w":(K%"uzyt-m557","pin,year,class,mailed_tot,certified_tot,board_tot","year=2025"),}
def soda(n):
    u,s,w=Q[n]; os.makedirs(f"raw2/{n}",exist_ok=True); i=0
    while True:
        f=f"raw2/{n}/{i:05d}.json.gz"
        if not os.path.exists(f):
            p={"$limit":50000,"$offset":i*50000,"$order":":id"}; 
            if s!="*": p["$select"]=s
            if w: p["$where"]=w
            save(f,req(u+"?"+urllib.parse.urlencode(p),t=400))
        m=len(json.load(gzip.open(f))); i+=1
        if i%5==0 or m<50000: print(n,i,m,flush=True)
        if m<50000: break
    print(n,"DONE",flush=True)
def philly(_):
    c="parcel_number,category_code,building_code_description,market_value,sale_price,sale_date,total_livable_area,total_area,year_built,number_of_bedrooms,number_of_bathrooms,number_stories,interior_condition,exterior_condition,basements,garage_spaces,central_air,quality_grade,view_type,zip_code,st_x(the_geom) x,st_y(the_geom) y"
    a=0; i=0; os.makedirs("raw2/phl",exist_ok=True)
    while True:
        d=req("https://phl.carto.com/api/v2/sql",{"q":f"select cartodb_id,{c} from opa_properties_public where cartodb_id>{a} and category_code in ('1','2','3','14') order by cartodb_id limit 40000"},400)["rows"]
        if not d: break
        a=d[-1]["cartodb_id"]; save(f"raw2/phl/{i:05d}.json.gz",d); i+=1; print("phl",i,a,flush=True)
    print("phl DONE",flush=True)
def king(_):
    os.makedirs("raw2/king",exist_ok=True)
    for f in("Real Property Sales","Residential Building","Condo Complex and Units","Parcel"):
        o=f"raw2/king/{f.replace(' ','_')}.zip"
        if not os.path.exists(o): urllib.request.urlretrieve("https://aqua.kingcounty.gov/extranet/assessor/"+f.replace(" ","%20")+".zip",o+".t"); os.rename(o+".t",o)
        print("king",f,os.path.getsize(o),flush=True)
for n in (sys.argv[1:] if __name__=="__main__" else []):
    try: (arc if n in S else soda if n in Q else {"phl":philly,"king":king}[n])(n)
    except Exception as e: print(n,"FAILED",str(e)[:300],flush=True)
