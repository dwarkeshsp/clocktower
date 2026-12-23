// Loading patterns.
#pragma once
#include <vector>
#include <string>
#include <cstdio>
#include <cstdlib>
#include <algorithm>
using std::vector;using std::string;
struct Cells{vector<std::pair<int,int>> c;int w=0,h=0;};
inline Cells parseRLE(const string&s){Cells r;size_t i=0;int x=0,y=0,n=0;bool body=false;while(i<s.size()){if(!body){size_t e=s.find('\n',i);if(e==string::npos)e=s.size();if(s[i]=='#'||s[i]=='x'||s[i]=='\n'||s[i]=='\r'){i=e+1;continue;}body=true;}
  char c=s[i++];if(c>='0'&&c<='9')n=n*10+c-'0';else if(c=='b'||c=='.'){x+=n?n:1;n=0;}else if(c=='o'||c=='A'){for(int k=0;k<(n?n:1);k++)r.c.push_back({x++,y});n=0;}else if(c=='$'){y+=n?n:1;x=0;n=0;}else if(c=='!')break;}
  for(auto&p:r.c){r.w=std::max(r.w,p.first+1);r.h=std::max(r.h,p.second+1);}return r;}
inline string slurp(const string&f){string cmd=(f.size()>3&&f.substr(f.size()-3)==".gz"?"zcat '":"cat '")+f+"'",r;FILE*p=popen(cmd.c_str(),"r");char b[65536];size_t n;while((n=fread(b,1,65536,p))>0)r.append(b,n);pclose(p);return r;}
