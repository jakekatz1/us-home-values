"""One table per metro -> tab2/NAME.parquet (homes) and tab2/NAME.s.parquet (sales).  python3 prep2.py NAME..."""
from lk import *
import numpy as np,sys,os,re
os.makedirs("tab2",exist_ok=True)
N=lambda s:pd.to_numeric(s.astype(str).str.replace(r"[ ,$]","",regex=True),errors="coerce")
ms=lambda s:pd.to_datetime(s,unit="ms",errors="coerce")
z5=lambda s:pd.to_numeric(s.astype(str).str.strip().str[:5],errors="coerce").fillna(0).astype(int)
D=pd.Timestamp
def out(n,H,S,vd):
    """H: id typ lon lat zip sq lot yb av (value the county gives) + any extras (x_*). S: id date price. vd: date the county value describes"""
    H=H.copy(); 
    for c in("sq","lot","yb","bd","ba","av","avl","un","st"): 
        if c not in H: H[c]=np.nan
        H[c]=pd.to_numeric(H[c],errors="coerce").astype("float32").replace(0,np.nan)
    H["vd"]=vd if not isinstance(vd,str) else H[vd]; H=H[H.lon.notna()&H.lat.notna()&(H.lon!=0)].drop_duplicates("id"); H.loc[(H.yb<1650)|(H.yb>2027),"yb"]=np.nan
    k=H.groupby([H.lon.round(5),H.lat.round(5)]).id.transform("size"); H["stack"]=k.astype("float32")
    for c in H.columns:
        if c[:2]=="x_" and not pd.api.types.is_numeric_dtype(H[c]): H[c]=pd.factorize(H[c].fillna("").astype(str).str.strip(),sort=True)[0].astype("float32")
    S=S[["id","date","price"]].copy(); S["price"]=pd.to_numeric(S.price,errors="coerce"); S["date"]=pd.to_datetime(S.date,errors="coerce"); S=S[(S.price>30000)&(S.date>="2000-01-01")&(S.date<"2026-12-25")&S.id.isin(H.id)].drop_duplicates(["id","date"]).sort_values(["id","date"])
    H.reset_index(drop=True).to_parquet(f"tab2/{n}.parquet"); S.reset_index(drop=True).to_parquet(f"tab2/{n}.s.parquet")
    print(n,"homes",len(H),H.typ.value_counts().to_dict(),"size known",round(H.sq.notna().mean(),2),"value known",round(H.av.notna().mean(),2),"| sales",len(S),"since value date",int((S.date>S.id.map(H.set_index("id").vd)).sum()),S.date.max().date(),flush=True)
def ma():
    d=L("ma"); d=d[(d.X>-71.62)&(d.X<-70.60)&(d.Y>41.93)&d.USE_CODE.astype(str).str[:3].isin(["101","102","104","105","109"])]; u=d.USE_CODE.str[:3]
    d["id"]=np.arange(len(d)); H=pd.DataFrame(dict(id=d.id,typ=np.select([u=="102",u.isin(["104","105","109"])],["c","m"],"h"),lon=d.X,lat=d.Y,zip=z5(d.ZIP),sq=np.where(N(d.RES_AREA)>200,N(d.RES_AREA),N(d.BLD_AREA)),lot=N(d.LOT_SIZE)*43560,yb=N(d.YEAR_BUILT),av=d.TOTAL_VAL,avl=d.LAND_VAL,un=np.where(u=="105",3,np.where(u=="104",2,1)),st=N(d.STORIES),x_rooms=N(d.NUM_ROOMS),x_style=d.STYLE,x_town=d.TOWN_ID)); H["v0"]=pd.to_datetime((N(d.FY)-1).fillna(2025).astype(int).astype(str)+"-01-01"); H.loc[H.typ=="c","lot"]=np.nan
    out("ma",H,pd.DataFrame(dict(id=d.id,date=pd.to_datetime(d.LS_DATE,format="%Y%m%d",errors="coerce"),price=d.LS_PRICE)),"v0")
def nj():
    d=L("nj").drop_duplicates("PAMS_PIN"); b=d.BLDG_DESC.fillna("").str.upper(); q=b.str.extract(r"(\d{3,4})\s*SF")[0]; st=pd.to_numeric(b.str.extract(r"(\d(?:\.5)?)\s*S")[0],errors="coerce"); con=d.PAMS_PIN.str.contains("_C")|b.str.contains("CONDO"); dw=N(d.DWELL)
    H=pd.DataFrame(dict(id=d.PAMS_PIN,typ=np.select([con,(dw>=2)&(dw<=4)],["c","m"],"h"),lon=d.X,lat=d.Y,zip=z5(d.ZIP5),sq=N(q).where(lambda s:s>400),lot=N(d.CALC_ACRE)*43560,yb=N(d.YR_CONSTR),av=d.NET_VALUE,avl=d.LAND_VAL,un=dw,st=st,x_class=N(d.BLDG_CLASS),x_gar=N(b.str.extract(r"(\d)\s*U?A?G")[0]),x_town=d.MUN_NAME,x_mun=d.PAMS_PIN.str[:4]))
    y=d.DEED_DATE.astype(str).str.zfill(6); dt=pd.to_datetime(np.where(y.str[:2].astype(str)<"30","20","19")+y,format="%Y%m%d",errors="coerce"); ok=d.SALES_CODE.isna()|d.SALES_CODE.isin(["A","Z","0"," ",""])
    out("nj",H,pd.DataFrame(dict(id=d.PAMS_PIN,date=dt,price=d.SALE_PRICE))[ok],D("2022-01-01"))
def md():
    d=L("md"); d=d[d.LU.isin(["R","U","TH"])&~d.RESITYP.isin(["AP","MH"])&(N(d.SQFTSTRC)>250)].drop_duplicates(["JURSCODE","ACCTID"]); i=d.JURSCODE+d.ACCTID; a=N(d.LANDAREA)*np.where(d.LUOM=="A",43560,1); con=(d.RESITYP=="CN")|(d.LU=="U"); v=pd.to_datetime(d.LASTASSD,format="%Y%m",errors="coerce")
    H=pd.DataFrame(dict(id=i,typ=np.where(con,"c","h"),lon=d.X,lat=d.Y,zip=z5(d.PREMZIP),sq=d.SQFTSTRC,lot=np.where(con,np.nan,a),yb=N(d.YEARBLT),av=d.NFMTTLVL,avl=d.NFMLNDVL,un=d.BLDG_UNITS,st=d.BLDG_STORY,x_grade=N(d.STRUGRAD),x_style=d.STRUSTYL,x_cnst=d.STRUCNST,x_th=(d.RESITYP=="TH")*1.,x_co=d.JURSCODE)); H["v0"]=pd.to_datetime(np.where(v.dt.month>=7,v.dt.year+1,v.dt.year).astype(float).astype(object) if False else (v.dt.year+(v.dt.month>=7)).fillna(2024).astype(int).astype(str)+"-01-01")
    m=N(d.CONVEY1)==1; out("md",H,pd.DataFrame(dict(id=i,date=pd.to_datetime(d.TRADATE,format="%Y%m%d",errors="coerce"),price=d.CONSIDR1))[m],"v0")
def dc():
    o=L("dcown").drop_duplicates("SSL").set_index("SSL"); r=L("dcres"); r=r[(r.GBA>200)].sort_values("GBA",ascending=False).drop_duplicates("SSL"); c=L("dccon"); c=c[c.LIVING_GBA>150].drop_duplicates("SSL"); a=L("dcits").drop_duplicates("SSL").set_index("SSL").ASSESSMENT; rel=L("dcrel").drop_duplicates("SSL").set_index("SSL").MAT_SSL
    from pyproj import Transformer
    uc=N(r.USECODE); H1=pd.DataFrame(dict(id=r.SSL,typ=np.where(uc.isin([23,24])|(r.NUM_UNITS.between(2,4)),"m","h"),lon=r.SSL.map(o.X),lat=r.SSL.map(o.Y),sq=r.GBA,lot=r.LANDAREA,yb=r.AYB,bd=r.BEDRM,ba=r.BATHRM+.5*r.HF_BATHRM,av=r.SSL.map(a),avl=r.SSL.map(o.NEWLAND),un=r.NUM_UNITS,st=r.STORIES,x_grade=r.GRADE,x_cond=r.CNDTN,x_eyb=r.EYB,x_rm=r.YR_RMDL,x_str=r.STRUCT,x_fp=r.FIREPLACES,x_ac=(r.AC=="Y")*1.))
    p=c.SSL.map(rel); H2=pd.DataFrame(dict(id=c.SSL,typ="c",lon=p.map(o.X),lat=p.map(o.Y),sq=c.LIVING_GBA,yb=c.AYB,bd=c.BEDRM,ba=c.BATHRM+.5*c.HF_BATHRM,av=c.SSL.map(a),un=1,x_eyb=c.EYB,x_rm=c.YR_RMDL)); print("dc condo placed",H2.lon.notna().mean()); H=pd.concat([H1,H2]); H["zip"]=0
    S=pd.concat([r,c]); S=S[S.QUALIFIED=="Q"]; out("dc",H,pd.DataFrame(dict(id=S.SSL,date=ms(S.SALEDATE),price=S.PRICE)),D("2026-01-01"))
def ffx():
    r=L("ffres"); r=r[N(r.SFLA)>250].drop_duplicates("PARCEL_PIN"); n=lambda s:s.astype(str).str.replace(r"\s+","",regex=True); r["id"]=n(r.PARCEL_PIN); v=L("ffval"); v["id"]=n(v.PARID); v=v.drop_duplicates("id").set_index("id"); s=L("ffsal"); s["id"]=n(s.PARID); print(s.SALEVAL_DESC.value_counts().head(12).to_dict(), r.LUC_DESC.value_counts().head(12).to_dict(),"value match",r.id.isin(v.index).mean())
    l=r.LUC_DESC.fillna("").str.lower(); con=l.str.contains("condo|rise|garden|multiplex")
    H=pd.DataFrame(dict(id=r.id,typ=np.where(con,"c","h"),lon=r.X,lat=r.Y,zip=0,sq=r.SFLA,lot=np.where(con,np.nan,N(r.CALCACRES)*43560),yb=r.YRBLT,ba=N(r.FIXBATH)+.5*N(r.FIXHALF),av=r.id.map(v.APRTOT),avl=r.id.map(v.APRLAND),x_cond=r.CDU_DESC,x_grade=r.GRADE_DESC,x_style=r.STYLE_DESC,x_luc=r.LUC_DESC,x_nb=r.NBHD))
    ok=s.SALEVAL_DESC.fillna("").str.contains("Valid and verified",case=False); out("ffx",H,pd.DataFrame(dict(id=s.id,date=ms(s.SALEDT),price=s.PRICE))[ok],D("2026-01-01"))
def mar():
    d=L("mar").drop_duplicates("APN"); p=d.PUC.astype(str).str.strip().str.zfill(4); d=d[p.str[:2].isin(["01","07"])&(N(d.LIVING_SPACE)>250)&~p.str[:3].isin(["010"])]; p=d.PUC.astype(str).str.strip().str.zfill(4); con=p.str[:2]=="07"
    H=pd.DataFrame(dict(id=d.APN,typ=np.where(con,"c","h"),lon=d.LONGITUDE,lat=d.LATITUDE,zip=z5(d.PHYSICAL_ZIP),sq=N(d.LIVING_SPACE),lot=np.where(con,np.nan,N(d.LAND_SIZE)),yb=N(d.CONST_YEAR),av=N(d.FCV_CUR),x_prev=np.log(N(d.FCV_CUR)/N(d.FCV_PREV)),x_puc=p,x_lc=d.LC_CUR))
    out("mar",H,pd.DataFrame(dict(id=d.APN,date=pd.to_datetime(d.SALE_DATE,format="%m/%d/%Y",errors="coerce"),price=N(d.SALE_PRICE))),D("2026-01-01"))
def pdx():
    d=L("pdx"); u=d.PRPCD_DESC.fillna(""); d=d[u.str.contains("RESIDENTIAL IMPROVED|2-4 UNIT|ROW/ATT|CONDO")&(d.BLDGVAL3>5000)&(d.BLDGSQFT>250)].drop_duplicates("STATE_ID"); u=d.PRPCD_DESC; print(u.value_counts().to_dict())
    H=pd.DataFrame(dict(id=d.STATE_ID,typ=np.select([u.str.contains("CONDO"),u.str.contains("2-4")],["c","m"],"h"),lon=d.X,lat=d.Y,zip=z5(d.SITEZIP),sq=d.BLDGSQFT,lot=d.A_T_SQFT,yb=N(d.YEARBUILT),av=d.TOTALVAL3,avl=d.LANDVAL3,un=d.UNITS,x_prev=np.log(d.TOTALVAL3/d.TOTALVAL2.replace(0,np.nan)),x_row=u.str.contains("ROW")*1.))
    out("pdx",H,pd.DataFrame(dict(id=d.STATE_ID,date=pd.to_datetime(d.SALEDATE,format="%m/%d/%Y",errors="coerce"),price=d.SALEPRICE)),D("2025-01-01"))
def den():
    d=L("den"); c=d.D_CLASS_CN.fillna(""); d=d[c.str.contains("^SFR|CONDOMINIUM|ROWHOUSE|DUPLEX|TRIPLEX")&~c.str.contains("COMMERCIAL|INDUSTRIAL")&(N(d.RES_ABOVE_GRADE_AREA)>250)].drop_duplicates("SCHEDNUM"); c=d.D_CLASS_CN
    H=pd.DataFrame(dict(id="D"+d.SCHEDNUM.astype(str),typ=np.select([c.str.contains("CONDOM"),c.str.contains("PLEX")],["c","m"],"h"),lon=d.X,lat=d.Y,zip=z5(d.SITUS_ZIP),sq=d.RES_ABOVE_GRADE_AREA,lot=N(d.LAND_AREA),yb=d.RES_ORIG_YEAR_BUILT,av=d.APPRAISED_TOTAL_VALUE,avl=d.APPRAISED_LAND_VALUE,un=d.TOT_UNITS,x_class=c,x_co="Denver")); H.loc[H.typ=="c","lot"]=np.nan
    ok=~d.ASAL_INSTR.fillna("").str[:2].isin(["QC","DC","PS"]); S=pd.DataFrame(dict(id=H.id,date=ms(d.SALE_DATE),price=d.SALE_PRICE))[ok]
    e=L("co"); u=e.landUseDsc.fillna(""); e=e[(u.str.contains("^Residential$|Single Family|Condo|Townho|Duplex",case=False)&~u.str.contains("Commercial|Industrial|Office|Common|Vacant|Land|Retail",case=False))|((e.countyName=="Boulder")&(N(e.apprValTot)>150000))].copy(); e=e[N(e.apprValTot)>60000]; e["id"]=e.countyName.str[:2]+e.parcel_id.astype(str); e=e.drop_duplicates("id"); u=e.landUseDsc.fillna(""); k=e.groupby(["X","Y"]).id.transform("size")
    H2=pd.DataFrame(dict(id=e.id,typ=np.select([u.str.contains("Condo",case=False)|(k>2),u.str.contains("Duplex")],["c","m"],"h"),lon=e.X,lat=e.Y,zip=z5(e.sitAddZip),lot=np.where(N(e.landSqft)>0,N(e.landSqft),N(e.landAcres)*43560),av=N(e.apprValTot),x_class=u,x_co=e.countyName))
    out("den",pd.concat([H,H2]),pd.concat([S,pd.DataFrame(dict(id=e.id,date=pd.to_datetime(e.saleDate,format="%m/%d/%Y",errors="coerce"),price=N(e.salePrice)))]),D("2024-07-01"))
def msp():
    d=pd.concat([L(f"msp{i}") for i in range(7)]); t=(d.DWELL_TYPE.fillna("").astype(str)+" "+d.USECLASS1.fillna("").astype(str)).str.lower(); bad=t.str.contains("commercial|industrial|garage/|apartment|manufactured|agric|exempt|storage|limited equity|condo garage|3a |detached str")|(d.EMV_BLDG<15000); d=d[~bad].drop_duplicates(["CO_NAME","COUNTY_PIN"]); t=t[~bad].loc[d.index] if d.index.is_unique else (d.DWELL_TYPE.fillna("").astype(str)+" "+d.USECLASS1.fillna("").astype(str)).str.lower()
    i=d.CO_NAME+d.COUNTY_PIN.astype(str); H=pd.DataFrame(dict(id=i.values,typ=np.select([t.str.contains("condo|co-op"),t.str.contains("duplex|two family|double bung|triplex")],["c","m"],"h"),lon=d.X.values,lat=d.Y.values,zip=z5(d.ZIP).values,sq=N(d.FIN_SQ_FT).values,lot=N(d.ACRES_POLY).values*43560,yb=N(d.YEAR_BUILT).values,av=d.EMV_TOTAL.values,avl=d.EMV_LAND.values,un=N(d.NUM_UNITS).values,x_gar=N(d.GARAGESQFT).values,x_style=d.HOME_STYLE.values,x_dw=d.DWELL_TYPE.values,x_co=d.CO_NAME.values)); H.loc[H.typ=="c","lot"]=np.nan; H["v0"]=pd.to_datetime(N(d.MKT_YEAR).fillna(2025).astype(int).astype(str)+"-01-02").values
    out("msp",H,pd.DataFrame(dict(id=i.values,date=ms(d.SALE_DATE).values,price=d.SALE_VALUE.values)),"v0")
def phl():
    d=L("phl").drop_duplicates("parcel_number"); b=d.building_code_description.fillna(""); d=d[d.category_code.isin(["1","2","3"])&(N(d.total_livable_area)>250)&(N(d.market_value)>10000)&((d.category_code!="3")|b.str.contains("ROW|SEMI|DET|S/D"))]; b=d.building_code_description.fillna(""); con=b.str.contains("CONDO")|d.parcel_number.str.startswith("888")
    H=pd.DataFrame(dict(id=d.parcel_number,typ=np.select([con,d.category_code!="1"],["c","m"],"h"),lon=d.x,lat=d.y,zip=z5(d.zip_code),sq=d.total_livable_area,lot=np.where(con,np.nan,N(d.total_area)),yb=N(d.year_built),bd=d.number_of_bedrooms,ba=d.number_of_bathrooms,av=d.market_value,st=d.number_stories,x_in=N(d.interior_condition),x_ex=N(d.exterior_condition),x_bs=d.basements,x_gar=d.garage_spaces,x_ac=d.central_air,x_q=d.quality_grade,x_v=d.view_type,x_code=b))
    q=L("rtt"); q=q[(q.document_type=="DEED")&(N(q.property_count).fillna(1)<=1)]; out("phl",H,pd.DataFrame(dict(id=q.opa_account_num.astype(str),date=pd.to_datetime(q.document_date.str[:10],errors="coerce"),price=N(q.total_consideration))),D("2026-01-01"))
def ck():
    s=L("ck_s"); c=L("ck_c"); u=L("ck_u").drop_duplicates("pin").set_index("pin"); k=L("ck_k"); a=pd.concat([L("ck_v"),L("ck_w")])
    for q in("mailed_tot","certified_tot","board_tot"): a[q]=N(a[q])
    a["v"]=a.board_tot.where(a.board_tot>0,a.certified_tot.where(a.certified_tot>0,a.mailed_tot)); a["y"]=N(a.year); a=a[a.v>0].sort_values("y",ascending=False).drop_duplicates("pin").set_index("pin")
    c["sf"]=N(c.char_bldg_sf); g=c.groupby("pin").sf.sum(); c=c.sort_values("sf",ascending=False).drop_duplicates("pin"); t=c["class"].astype(str)
    H1=pd.DataFrame(dict(id=c.pin,typ=np.where(t.isin(["211","212"]),"m","h"),sq=c.pin.map(g),lot=N(c.char_land_sf),yb=N(c.char_yrblt),bd=N(c.char_beds),ba=N(c.char_fbath)+.5*N(c.char_hbath),x_class=t,x_type=c.char_type_resd,x_q=c.char_cnst_qlty,x_gar=c.char_gar1_size,x_bs=c.char_bsmt,x_bf=c.char_bsmt_fin,x_wall=c.char_ext_wall,x_cond=c.char_repair_cnd,x_air=c.char_air,un=c.char_apts.map({"Two":2,"Three":3,"Four":4,"Five":5,"Six":6})))
    k=k[~k.is_parking_space.fillna(False).astype(bool)&~k.is_common_area.fillna(False).astype(bool)].drop_duplicates("pin"); H2=pd.DataFrame(dict(id=k.pin,typ="c",sq=N(k.char_unit_sf),yb=N(k.char_yrblt),bd=N(k.char_bedrooms),ba=N(k.char_full_baths),x_pins=N(k.char_building_pins),x_class=k["class"].astype(str)))
    H=pd.concat([H1,H2]); H["lon"]=N(H.id.map(u.lon)); H["lat"]=N(H.id.map(u.lat)); H["zip"]=z5(H.id.map(u.zip_code)); H["x_nb"]=N(H.id.map(u.nbhd_code)); H["av"]=H.id.map(a.v)*10; H["v0"]=pd.to_datetime(H.id.map(a.y).fillna(2025).astype(int).astype(str)+"-01-01"); H=H[(H.typ!="c")|(H.av>25000)]
    ok=~s.is_multisale.astype(bool)&~s.sale_filter_deed_type.fillna(False).astype(bool)&~s.sale_filter_same_sale_within_365.fillna(False).astype(bool); s=s[ok]; out("ck",H,pd.DataFrame(dict(id=s.pin,date=s.sale_date.str[:10],price=s.sale_price)),"v0")
def nyc():
    p=L("nyc_pl"); f=lambda b,k,l:b.astype(float).astype(int).astype(str)+k.astype(float).astype(int).astype(str).str.zfill(5)+l.astype(float).astype(int).astype(str).str.zfill(4)
    p["b"]=p.bbl.str[:10]; p=p.drop_duplicates("b"); c=p.bldgclass.fillna(""); v=L("nyc_v"); v["b"]=f(v.boro,v.block,v.lot); v=v.drop_duplicates("b").set_index("b"); s=pd.concat([L("nyc_s1"),L("nyc_s2")]); s["b"]=f(s.borough,s.block,s.lot); s["price"]=N(s.sale_price); s["date"]=pd.to_datetime(s.sale_date.str[:10]); s["bc"]=s.building_class_at_time_of.fillna("")
    c=p.bldgclass.fillna("")
    p["ck"]=p.bbl.str[0]+N(p.condono).fillna(0).astype(int).astype(str).str.zfill(5); kk=p[N(p.condono)>0].drop_duplicates("ck").set_index("ck").b
    P=p.set_index("b"); LAT,LON=N(P.latitude),N(P.longitude)
    h=p[c.str[0].isin(["A","B"])|c.isin(["C0","S1","S2"])]; hc=h.bldgclass
    H1=pd.DataFrame(dict(id=h.b,typ=np.where(hc.str[0]=="A","h","m"),lon=N(h.longitude),lat=N(h.latitude),zip=z5(h.zipcode),sq=N(h.resarea).where(lambda q:q>300,N(h.bldgarea)),lot=N(h.lotarea),yb=N(h.yearbuilt),av=h.b.map(N(v.curmkttot)),avl=h.b.map(N(v.curmktland)),un=N(h.unitsres),st=N(h.numfloors),x_far=N(h.builtfar),x_alt=np.maximum(N(h.yearalter1),N(h.yearalter2)),x_class=hc,x_boro=h.b.str[0],x_com=N(h.comarea)))
    w=v[v.bldg_class.astype(str).str.startswith("R")&(N(v.lot)>=1001)&(N(v.lot)<7500)]; q=(w.boro.astype(str)+N(w.condo_number).fillna(0).astype(int).astype(str).str.zfill(6).str[-5:]).map(kk); cl=w.bldg_class.astype(str); keep=cl.isin(["R1","R2","R3","R4","R6","R9"])&(N(w.gross_sqft)>200)|cl.isin(["R1","R2","R3","R4","R6"]); w,q=w[keep],q[keep]
    H2=pd.DataFrame(dict(id=w.index,typ="c",lon=q.map(LON).values,lat=q.map(LAT).values,zip=z5(w.zip_code).values,sq=N(w.gross_sqft).values,yb=N(w.yrbuilt).values,av=N(w.curmkttot).values,un=1,st=q.map(N(P.numfloors)).values,x_bu=q.map(N(P.unitsres)).values,x_class=w.bldg_class.values,x_boro=w.index.str[0])); print("nyc condo placed",H2.lon.notna().mean(),len(H2))
    # co-ops: one record per building, priced from its own apartment sales
    co=p[c.isin(["D4","C6","D0","C8","DC","CC"])]; sc=s[s.bc.isin(["D4","C6","D0","C8"])&(s.price>60000)]; sc=sc.rename(columns={"b":"id"}); H3=pd.DataFrame(dict(id=co.b,typ="p",lon=N(co.longitude),lat=N(co.latitude),zip=z5(co.zipcode),yb=N(co.yearbuilt),un=N(co.unitsres),st=N(co.numfloors),sq=N(co.resarea)/N(co.unitsres).replace(0,np.nan),av=co.b.map(N(v.curmkttot))/N(co.unitsres).replace(0,np.nan),x_boro=co.b.str[0]))
    S=pd.concat([s.rename(columns={"b":"id"})[["id","date","price"]][~s.bc.isin(["D4","C6","D0","C8"]).values]]); out("nyc",pd.concat([H1,H2]),S,D("2026-01-05")); H3=H3[H3.lon.notna()]; sc=sc[sc.id.isin(H3.id)&(sc.date<"2026-12-25")]; H3.to_parquet("tab2/nycp.parquet"); sc[["id","date","price"]].to_parquet("tab2/nycp.s.parquet"); print("co-op buildings",len(H3),"apartment sales",len(sc),"buildings with sales",sc.id.nunique())
def sd():
    from pyproj import Transformer
    d=L("sd").drop_duplicates("apn"); d=d[(N(d.total_lvg_area)>250)&(d.asr_landuse.isin([11,17,12,13,14,18]))&(d.asr_impr>5000)]; x,y=Transformer.from_crs(2230,4326,always_xy=True).transform(d.x_coord.values,d.y_coord.values); u=d.asr_landuse; b=lambda s,k:N(s)/k
    t=d.docdate.astype(str).str.strip().str.zfill(6); yy=N(t.str[4:]); dt=pd.to_datetime(pd.Series(np.where(yy<=26,"20","19"),index=t.index)+t.str[4:]+t.str[:4],format="%Y%m%d",errors="coerce"); ye=N(d.year_effective)
    H=pd.DataFrame(dict(id=d.apn,typ=np.select([u==17,u.isin([12,13,14])],["c","m"],"h"),lon=x,lat=y,zip=z5(d.situs_zip),sq=d.total_lvg_area,lot=np.where(u==17,np.nan,np.where(N(d.acreage)>0,N(d.acreage)*43560,N(d.usable_sq_feet))),yb=np.where(ye>26,1900+ye,2000+ye),bd=N(d.bedrooms),ba=b(d.baths,10),un=d.unitqty,x_q=N(d.qual_class_shape.str[1:4]),x_pool=(d.pool=="Y")*1.,x_view=(d.par_view=="Y")*1.,cur=d.asr_total,ds=dt,dty=d.doctype))
    from sales import fac,rnd
    v=H.cur.values.astype(float); 
    yr=dt.dt.year.fillna(0).astype(int).values; m=(yr>=2019)&(H.dty.values=="1"); 
    age=np.clip(2025-yr,0,40); base=v/1.02**age; p=np.zeros(len(H)); ok=(H.dty.values=="1")&(yr>=2020)
    for q in(base,v/1.02**np.clip(2024-yr,0,40),v/1.02**(age+1)): k=ok&(p==0)&rnd(q)&(q>120000); p[k]=np.round(q[k]/500)*500
    H["prior"]=np.where((yr>=2000)&(H.dty.values!="3")&(base>60000),base,np.nan); H["priord"]=dt; H["av"]=np.nan
    out("sd",H.drop(columns=["cur","ds","dty"]),pd.DataFrame(dict(id=H.id,date=dt,price=p))[p>0],D("2000-01-01"))
def oc():
    """Orange County. The county lists the deed of the last change of ownership (its number starts with the year) and the assessed
    value, which is that sale price plus at most 2% a year. Home sizes aren't published: building footprint and height stand in."""
    import shapely,gzip,json,glob
    from sales import rnd
    from pyproj import Transformer
    l=L("oc_lot"); l=l[l.LotType=="Lot"].drop_duplicates("AssessmentNo").set_index("AssessmentNo"); a=L("oc_21").drop_duplicates("APN").set_index("APN"); u=L("oc_use").drop_duplicates("AssessmentNo").set_index("AssessmentNo"); p=L("oc_par").sort_values("YEAR_BUILT",ascending=False).drop_duplicates("ASSESSMENT_NO").set_index("ASSESSMENT_NO")
    l["use"]=u.UseDqLanduse.reindex(l.index); l=l[l.use.isin(["163"])&(N(l.ImprovedVal)>5000)]; v=(N(l.LandVal)+N(l.ImprovedVal)).values
    T=Transformer.from_crs(4326,26911,always_xy=True).transform; proj=lambda g:shapely.transform(g,lambda c:np.column_stack(T(c[:,0],c[:,1])))
    ids=[];G=[]; want=set(l.index)
    for f in sorted(glob.glob("raw/oc/0*.gz")):
        for t,g in json.load(gzip.open(f)):
            if g and t["AssessmentNo"] in want: want.discard(t["AssessmentNo"]); r=max(g,key=len); ids.append(t["AssessmentNo"]); G.append(shapely.Polygon(r) if len(r)>3 else shapely.Point(r[0]).buffer(1e-6))
    G=proj(np.array(G)); area=pd.Series(shapely.area(G),index=ids); at={k:i for i,k in enumerate(ids)}
    B=[];h=[];oc=[]
    for f in sorted(glob.glob("raw/b_oc/0*.gz")):
        for t,g in json.load(gzip.open(f)):
            if g and len(max(g,key=len))>3: B.append(shapely.Polygon(max(g,key=len))); h.append(t["HEIGHT"] or np.nan); oc.append(t["PRIM_OCC"] or "")
    B=proj(np.array(B)); A=shapely.area(B); h=np.array(h,float); print("buildings",len(B),"height known",np.isfinite(h).mean().round(2)); q=shapely.STRtree(G).query(shapely.centroid(B),predicate="intersects"); b,i=q; k=A[b]>30; b,i=b[k],i[k]
    ft=np.zeros(len(ids)); np.add.at(ft,i,A[b]); hg=np.zeros(len(ids)); np.maximum.at(hg,i,np.nan_to_num(h[b])); nb=np.bincount(i,minlength=len(ids)); ix=pd.Index(ids); g=lambda x:pd.Series(x,index=ix).reindex(l.index).values
    ft=g(ft); hg=g(hg); nb=g(nb); fl=np.where(hg>5.6,1.75,1.); con=(l.use=="112").values; r=l.DocRefNo.fillna(""); ok=r.str.match(r"^(19|20)\d{10}$").values.copy(); yr=np.where(ok,r.str[:4],"0").astype(int); sq_=np.where(ok,r.str[4:],"0").astype(int); ok=ok&(yr<=2026); mx=pd.Series(sq_[ok]).groupby(yr[ok]).quantile(.999); fr=np.clip(sq_/pd.Series(yr).map(mx).fillna(1e9).values,0,.999); fr=np.where(yr==2026,fr*.9,fr)
    dt=pd.Series(pd.to_datetime(np.where(ok,yr,1990).astype(str),format="%Y")+pd.to_timedelta((fr*364).round(),unit="D"),index=l.index)
    multi=pd.Series(r.values).map(pd.Series(r[ok]).value_counts()).fillna(0).values>1
    pr=np.zeros(len(l)); 
    for s in(0,1,-1):
        k=2025-yr+s; f=1.02**np.clip(k,0,40); f=np.where(yr==2020,f/1.02*1.01036 if False else f,f); q=v/f; m=ok&(yr>=2020)&(k>=0)&(pr==0)&rnd(q)&(q>120000)&~multi; pr[m]=np.round(q[m]/500)*500
    print("recovered by year",pd.Series(yr[pr>0]).value_counts().sort_index().to_dict(),"share of 2021-25 single deeds",(pr[(yr>=2021)&(yr<=2025)&~multi]>0).mean().round(2))
    C={1995:1.0119,1996:1.0111,1999:1.01853,2004:1.01867,2010:.99763,2011:1.00753,2014:1.00454,2015:1.01998,2016:1.01525,2021:1.01036}; cum=np.cumprod([C.get(y,1.02) for y in range(1976,2027)]); fac=cum[2025-1976]/cum[np.clip(yr-1976,0,49)]; old=a.reindex(l.index); av=(N(old.ALV)+N(old.AIV)).values; yb=N(p.YEAR_BUILT.reindex(l.index)).values
    n=l.groupby([l.X.round(5),l.Y.round(5)]).use.transform("size").values
    H=pd.DataFrame(dict(id=l.index,typ=np.select([con],["c"],"h"),lon=l.X.values,lat=l.Y.values,zip=z5(l.SiteZip5).values,sq=np.where(con,np.nan,ft*fl*10.764),lot=np.where(con,np.nan,g(area.values)*10.764),yb=yb,bd=np.where(con,np.nan,N(p.NBR_BEDROOMS.reindex(l.index)).values),av=np.where(av>20000,av,np.nan),avl=np.where(av>20000,N(old.ALV).values,np.nan),x_ft=np.where(ft>0,ft,np.nan),x_h=np.where(hg>0,hg,np.nan),x_nb=nb.astype(float),x_par=g(area.values)))
    H["prior"]=np.where(ok&(yr>=2000)&(v/fac>60000)&~multi&(yr<2026),v/fac,np.nan); H["priord"]=dt.values; H.loc[H.id.isin(l.index[pr>0]),"prior"]=pr[pr>0]
    # condos: no deed date. Changed value since 2021 = sold; the number of 2% increases that leaves a round price gives the year
    ks=np.full(len(l),-1); 
    for k in range(6): m=(ks<0)&(pr>0)&(np.abs(v/1.02**k-pr)<3); ks[m]=k
    when={k:dt[(ks==k)&(yr>=2021)&(yr<2026)].mean() for k in range(5)}; sp={k:round(dt[(ks==k)&(yr>=2021)&(yr<2026)].std().days/30.4,1) for k in range(5)}; print("sale date by number of increases",{k:str(d.date()) for k,d in when.items()},"spread in months",sp)
    c=L("oc_con").drop_duplicates("AssessmentNo").set_index("AssessmentNo"); c=c[c.X.notna()&(N(c.aiv)>5000)]; vc=(c.alv+c.aiv).values; o=a.reindex(c.index); ov=(N(o.ALV)+N(o.AIV)).values; gr=vc/ov; sold=(gr>1.108)|(gr<1.09); P=np.zeros(len(c)); K=np.full(len(c),-1); best=np.zeros(len(c))
    for k in range(5):
        q=vc/1.02**k; t=np.round(q/500)*500; good=sold&rnd(q)&(q>120000); rk=np.select([t%10000==0,t%5000==0,t%1000==0],[4,3,2],1)*good; m=rk>best; P[m]=t[m]; K[m]=k; best[m]=rk[m]
    print("condos",len(c),"sold since 2021",sold.sum(),"priced",(P>0).sum(),pd.Series(K[P>0]).value_counts().sort_index().to_dict())
    nn=c.groupby([c.X.round(4),c.Y.round(4)]).alv.transform("size").values; cd=pd.Series(K).map(when).values
    from scipy.spatial import cKDTree
    ky=np.isfinite(H.yb.values)&(H.typ.values=="h"); 
    H=pd.concat([H,pd.DataFrame(dict(id=c.index,typ="c",lon=c.X.values,lat=c.Y.values,zip=0,av=np.where(ov>20000,ov,np.nan),avl=np.where(ov>20000,N(o.ALV).values,np.nan),x_nb=nn.astype(float),x_cx=N(pd.Series(c.index.str[:3])).values,prior=np.where(P>0,P,np.nan),priord=cd))],ignore_index=True)
    use=(P>0)&(K<=2)&(K>=0); CS=pd.DataFrame(dict(id=c.index,date=cd,price=P))[use]
    out("oc",H,pd.concat([pd.DataFrame(dict(id=l.index,date=dt.values,price=pr))[pr>0],CS]),D("2021-01-01"))
def king():
    R="raw2/king/x/EXTR_"; g=L("kcp").drop_duplicates("PIN").set_index("PIN"); rd=lambda f,c:pd.read_csv(R+f+".csv",usecols=c,dtype=str,encoding="latin1"); b=rd("ResBldg",["Major","Minor","BldgNbr","NbrLivingUnits","Stories","BldgGrade","SqFtTotLiving","SqFtTotBasement","SqFtFinBasement","SqFtGarageAttached","SqFtOpenPorch","SqFtDeck","Bedrooms","BathHalfCount","Bath3qtrCount","BathFullCount","YrBuilt","YrRenovated","Condition"]); pid=lambda q:q.Major.str.zfill(6)+q.Minor.str.zfill(4); b["id"]=pid(b); b=b.sort_values("SqFtTotLiving",key=N,ascending=False); nb=b.groupby("id").id.transform("size"); b["nb"]=nb; b=b.drop_duplicates("id")
    VW=["MtRainier","Olympics","Cascades","Territorial","SeattleSkyline","PugetSound","LakeWashington","LakeSammamish","SmallLakeRiverCreek"]; pa=rd("Parcel",["Major","Minor","Area","SubArea","SqFtLot","WfntLocation","WfntFootage","TrafficNoise",*VW]); pa["id"]=pid(pa); pa=pa.drop_duplicates("id").set_index("id"); G=lambda s,c:N(s.map(pa[c]))
    H1=pd.DataFrame(dict(id=b.id,typ=np.where(N(b.NbrLivingUnits)>1,"m","h"),lon=b.id.map(g.X),lat=b.id.map(g.Y),zip=z5(b.id.map(g.ZIP5)),sq=N(b.SqFtTotLiving),lot=G(b.id,"SqFtLot"),yb=N(b.YrBuilt),bd=N(b.Bedrooms),ba=N(b.BathFullCount)+.75*N(b.Bath3qtrCount)+.5*N(b.BathHalfCount),av=N(b.id.map(g.APPRLNDVAL))+N(b.id.map(g.APPR_IMPR)),avl=N(b.id.map(g.APPRLNDVAL)),un=N(b.NbrLivingUnits),st=N(b.Stories),x_grade=N(b.BldgGrade),x_bs=N(b.SqFtTotBasement),x_gar=N(b.SqFtGarageAttached),x_ren=N(b.YrRenovated),x_cond=N(b.Condition),x_deck=N(b.SqFtDeck),x_wf=G(b.id,"WfntFootage"),x_wl=G(b.id,"WfntLocation"),x_view=sum(G(b.id,c).fillna(0) for c in VW),x_water=G(b.id,"LakeWashington").fillna(0)+G(b.id,"PugetSound").fillna(0),x_noise=G(b.id,"TrafficNoise"),x_area=G(b.id,"Area"),x_nb=b.nb))
    c=rd("CondoUnit2",["Major","Minor","UnitType","UnitQuality","UnitLoc","FloorNbr","Footage","NbrBedrooms","BathFullCount","BathHalfCount","Bath3qtrCount","ViewMountain","ViewLakeRiver","ViewCityTerritorial","ViewPugetSound","ViewLakeWaSamm","PkgBasement","PkgGarage","YrBuilt","Condition","ZipCode"]); c["id"]=pid(c); x=rd("CondoComplex",["Major","NbrStories","NbrUnits","BldgQuality","ConstrClass","YrBuilt","ProjectLocation"]).drop_duplicates("Major").set_index("Major"); c=c[N(c.Footage)>200].drop_duplicates("id"); par=c.Major.str.zfill(6)+"0000"; X=lambda k:N(c.Major.map(x[k]))
    H2=pd.DataFrame(dict(id=c.id,typ="c",lon=par.map(g.X),lat=par.map(g.Y),zip=z5(c.ZipCode),sq=N(c.Footage),yb=N(c.YrBuilt).where(lambda s:s>0,X("YrBuilt")),bd=N(c.NbrBedrooms),ba=N(c.BathFullCount)+.75*N(c.Bath3qtrCount)+.5*N(c.BathHalfCount),un=1,st=X("NbrStories"),x_grade=N(c.UnitQuality),x_cond=N(c.Condition),x_loc=N(c.UnitLoc),x_fl=N(c.FloorNbr),x_bq=X("BldgQuality"),x_pl=X("ProjectLocation"),x_bu=X("NbrUnits"),x_gar=N(c.PkgBasement).fillna(0)+N(c.PkgGarage).fillna(0),x_view=sum(N(c[k]).fillna(0) for k in c.columns if k.startswith("View")))); print("king condo placed",H2.lon.notna().mean())
    s=rd("RPSale",["Major","Minor","DocumentDate","SalePrice","PropertyType","PrincipalUse","SaleInstrument","SaleReason","SaleWarning"]); s=s[s.SaleReason.str.strip().eq("1")&s.SaleWarning.fillna("").str.strip().isin(["","40","41","45"])&s.SaleInstrument.str.strip().isin(["2","3"])]; s["id"]=pid(s)
    out("king",pd.concat([H1,H2]),pd.DataFrame(dict(id=s.id,date=pd.to_datetime(s.DocumentDate,format="%m/%d/%Y",errors="coerce"),price=N(s.SalePrice))),D("2026-01-01"))
def fl():
    k="OBJECTID,CO_NO,PARCEL_ID,DOR_UC,JV,LND_VAL,LND_SQFOOT,IMP_QUAL,EFF_YR_BLT,ACT_YR_BLT,TOT_LVG_AR,NO_RES_UNT,SPEC_FEAT_,QUAL_CD1,VI_CD1,SALE_PRC1,SALE_YR1,SALE_MO1,M_PAR_SAL1,QUAL_CD2,VI_CD2,SALE_PRC2,SALE_YR2,SALE_MO2,M_PAR_SAL2,NBRHD_CD,PHY_ZIPCD".split(",")
    d=L("fla"); d.columns=k; c=L("flc"); c.columns=["co","p","X","Y"]; c["id"]=c.co.astype(str)+"_"+c.p.astype(str); c=c.drop_duplicates("id").set_index("id"); d["id"]=d.CO_NO.astype(str)+"_"+d.PARCEL_ID.astype(str); d["X"]=d.id.map(c.X); d["Y"]=d.id.map(c.Y); print("fl placed",d.X.notna().mean()); d=d[(N(d.TOT_LVG_AR)>250)&(N(d.JV)>15000)]
    REG={16:"mia",23:"mia",60:"mia",39:"tpa",61:"tpa",62:"tpa",58:"orl",59:"orl",69:"orl",26:"jax"}
    for m in("mia","tpa","orl","jax"):
        q=d[d.CO_NO.map(REG)==m].drop_duplicates("id"); un=N(q.NO_RES_UNT); uc=q.DOR_UC; con=uc.isin(["004","005"]); q=q[(uc!="008")|(un<=4)]; un=N(q.NO_RES_UNT); con=q.DOR_UC.isin(["004","005"])
        H=pd.DataFrame(dict(id=q.id,typ=np.select([con,q.DOR_UC=="008"],["c","m"],"h"),lon=q.X,lat=q.Y,zip=z5(q.PHY_ZIPCD.fillna(0).astype(str).str.replace(r"\.0$","",regex=True)),sq=q.TOT_LVG_AR,lot=np.where(con,np.nan,N(q.LND_SQFOOT)),yb=N(q.ACT_YR_BLT),av=q.JV,avl=np.where(con,np.nan,N(q.LND_VAL)),un=un,x_eff=N(q.EFF_YR_BLT),x_q=N(q.IMP_QUAL),x_sf=N(q.SPEC_FEAT_),x_nb=q.NBRHD_CD,x_co=N(q.CO_NO)))
        S=pd.concat([pd.DataFrame(dict(id=q.id,date=pd.to_datetime(dict(year=N(q[f"SALE_YR{i}"]).clip(1900,2030).fillna(1900),month=N(q[f"SALE_MO{i}"]).clip(1,12).fillna(1),day=15),errors="coerce"),price=N(q[f"SALE_PRC{i}"])))[N(q[f"QUAL_CD{i}"]).isin([1,2])&(q[f"VI_CD{i}"]!="V")] for i in(1,2)]); out(m,H,S,D("2026-01-01"))
if __name__=="__main__":
    for n in sys.argv[1:]:
        try: globals()[n]()
        except Exception as e:
            import traceback; traceback.print_exc(); print(n,"FAILED",e,flush=True)
