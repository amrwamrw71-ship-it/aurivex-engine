import re, urllib.request, urllib.parse, http.cookiejar, io, zipfile, sys
cj=http.cookiejar.CookieJar(); op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
op.addheaders=[("User-Agent","Mozilla/5.0")]
def get(pair, year, month=None):
    path=f"/ascii/1-minute-bar-quotes/{pair}/{year}" + (f"/{month}" if month else "")
    url="https://www.histdata.com/download-free-forex-historical-data/?"+path
    html=op.open(url,timeout=60).read().decode("utf8","ignore")
    form=dict(re.findall(r'<input type="hidden" name="(\w+)" id="\w+" value="([^"]*)"',html))
    req=urllib.request.Request("https://www.histdata.com/get.php",data=urllib.parse.urlencode(form).encode(),headers={"Referer":url})
    raw=op.open(req,timeout=120).read()
    z=zipfile.ZipFile(io.BytesIO(raw)); n=[x for x in z.namelist() if x.endswith(".csv")][0]
    return z.read(n).decode()
for pair,y,m in [("xauusd",2024,None),("eurusd",2026,11)]:
    t=get(pair,y,m); print(pair,y,m,len(t.splitlines()),t.splitlines()[:2])
