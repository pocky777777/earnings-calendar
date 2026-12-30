import re
from urllib.parse import urljoin
from scraper import bio_ir, fetch
from scraper.extract import html_to_lines
from datetime import date
bio_ir.collect(date(2026,12,30))
print(open("bio_ir.json").read())
for u in ("https://www.nxera.life/jp/","https://cuorips.co.jp/irrelation/","https://cuorips.co.jp/"):
    h=fetch.get(u,render=True)
    print("##",u); print("\n".join(x[:120] for x in html_to_lines(h)[:90]))
    print(list(dict.fromkeys(urljoin(u,x) for x in re.findall(r'href="([^"]+)"',h) if re.search("news|release|disclos|ir|press",x)))[:60])
fetch.close()
