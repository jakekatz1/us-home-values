// web/rec.bin -> v/hv/11_x_y.wasm bundles of z14 vector tiles (format: js/tiles.js). args: rec.bin outdir
#include <cstdio>
#include <vector>
#include <map>
#include <string>
#include <algorithm>
#include <cstring>
#include <cstdint>
#include <zlib.h>
using namespace std; typedef int64_t i64; typedef string S;
static void vi(S&o,uint64_t v){while(v>127){o+=(char)((v&127)|128);v>>=7;}o+=(char)v;} static uint64_t zz(i64 v){return((uint64_t)v<<1)^(v>>63);}
static void fld(S&o,int n,const S&p){vi(o,(n<<3)|2);vi(o,p.size());o+=p;}
static i64 fd(i64 a){return a>=0?a/4096:-((-a+4095)/4096);}
int main(int c,char**v){FILE*f=fopen(v[1],"rb");map<pair<int,int>,vector<pair<i64,S>>>T;i64 n;
while(fread(&n,8,1,f)==1){vector<i64>id(n);vector<int>ln(n);if(fread(id.data(),8,n,f)!=(size_t)n||fread(ln.data(),4,n,f)!=(size_t)n)return 1;
 for(i64 i=0;i<n;i++){vector<int>r(2*ln[i]);if(fread(r.data(),4,r.size(),f)!=r.size())return 1;vector<pair<i64,i64>>p;for(int j=0;j<ln[i];j++){pair<i64,i64>q(r[2*j],r[2*j+1]);if(p.empty()||p.back()!=q)p.push_back(q);}
  while(p.size()>1&&p.front()==p.back())p.pop_back(); if(p.size()<3)continue; i64 a=0;for(size_t j=0;j<p.size();j++){auto&A=p[j],&B=p[(j+1)%p.size()];a+=(A.first-p[0].first)*(B.second-p[0].second)-(B.first-p[0].first)*(A.second-p[0].second);} if(!a)continue; if(a<0)reverse(p.begin(),p.end());
  i64 x0=1e18,x1=-1,y0=1e18,y1=-1;for(auto&q:p){x0=min(x0,q.first);x1=max(x1,q.first);y0=min(y0,q.second);y1=max(y1,q.second);}
  for(i64 tx=fd(x0);tx<=fd(x1);tx++)for(i64 ty=fd(y0);ty<=fd(y1);ty++){S g;i64 X=tx*4096,Y=ty*4096;vi(g,9);vi(g,zz(p[0].first-X));vi(g,zz(p[0].second-Y));vi(g,2|((p.size()-1)<<3));for(size_t j=1;j<p.size();j++){vi(g,zz(p[j].first-p[j-1].first));vi(g,zz(p[j].second-p[j-1].second));}vi(g,15);
   S b;vi(b,8);vi(b,id[i]);b+="\x18\x03";fld(b,4,g);T[{(int)tx,(int)ty}].push_back({(ty<<40)|((p[0].second-Y)<<20)|(p[0].first-X),b});}}}
map<pair<int,int>,vector<pair<pair<int,int>,S>>>B;size_t tot=0,mx=0;
for(auto&k:T){S l;vi(l,0x78);vi(l,2);fld(l,1,"a");for(auto&b:k.second)fld(l,2,b.second);vi(l,0x28);vi(l,4096);S t;fld(t,3,l);z_stream z;memset(&z,0,sizeof z);deflateInit2(&z,9,8,31,9,0);S o(deflateBound(&z,t.size())+64,0);z.next_in=(Bytef*)t.data();z.avail_in=t.size();z.next_out=(Bytef*)&o[0];z.avail_out=o.size();deflate(&z,Z_FINISH);o.resize(z.total_out);deflateEnd(&z);B[{k.first.first/8,k.first.second/8}].push_back({k.first,o});}
for(auto&b:B){vector<uint32_t>h{(uint32_t)b.second.size()};uint32_t off=0;S d;for(auto&t:b.second){h.insert(h.end(),{14u,(uint32_t)t.first.first,(uint32_t)t.first.second,off});off+=t.second.size();d+=t.second;}h.push_back(off);
 S nm=S(v[2])+"/11_"+to_string(b.first.first)+"_"+to_string(b.first.second);FILE*o=fopen((nm+".wasm").c_str(),"wb");fwrite(h.data(),4,h.size(),o);fwrite(d.data(),1,d.size(),o);fclose(o);tot+=d.size();mx=max(mx,d.size());printf("11_%d_%d\n",b.first.first,b.first.second);}
fprintf(stderr,"%zu tiles %zu bundles %.1f MB largest %.1f MB\n",T.size(),B.size(),tot/1e6,mx/1e6);}
