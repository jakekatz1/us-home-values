from get2 import req,save
import os,json
from lk import *
d=req("https://phl.carto.com/api/v2/sql",{"q":"select document_type,count(*) n,percentile_cont(.5) within group (order by total_consideration) p from rtt_summary where document_date>='2020-01-01' group by 1 order by 2 desc limit 20"},400)["rows"]; print(d)
os.makedirs("raw2/rtt",exist_ok=True); a=0;i=0
while True:
    r=req("https://phl.carto.com/api/v2/sql",{"q":f"select cartodb_id,opa_account_num,document_type,total_consideration,cash_consideration,adjusted_total_consideration,document_date,receipt_date,property_count from rtt_summary where cartodb_id>{a} and document_date>='2016-01-01' and document_type like 'DEED%' and total_consideration>30000 order by cartodb_id limit 50000"},400)["rows"]
    if not r: break
    a=r[-1]["cartodb_id"]; save(f"raw2/rtt/{i:05d}.json.gz",r); i+=1
q=L("rtt"); print(len(q),q.document_type.value_counts().to_dict(),q.property_count.value_counts().head(4).to_dict(),q.document_date.max())
