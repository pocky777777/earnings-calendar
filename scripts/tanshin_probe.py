import json, sys
from collections import Counter
from datetime import date
from scraper import fetch as F, matome as m
F.TIMEOUT = 12
shard=int(sys.argv[1]); data=json.load(open("docs/data/earnings.json")); conf=json.load(open("companies.json")); conf=conf if isinstance(conf,list) else conf["companies"]; C={c["id"]:c for c in conf}
on=sorted({e["company"] for e in data["events"] if (e.get("jst") or e["date"]).startswith("2027-02-12") and C[e["company"]]["market"]=="JP" and not C[e["company"]].get("manual")})
for i in on[shard::8]:
    days=sorted(e["date"] for e in data["events"] if e["company"]==i and e["status"]=="done")
    r=[i,C[i]["name"],days[-1] if days else None]
    try:
        u=m.find_pdf(C[i])
        if not u: r.append("短信なし")
        else:
            t=m.pdf_text(u); d=m.parse(t,date.fromisoformat(days[-1]))
            r+= [m.sentence(d)] if d else ["読めず", u, " ".join(t.split())[:90]]
    except Exception as e: r.append("エラー "+str(e)[:90])
    print("PROBE "+json.dumps(r,ensure_ascii=False),flush=True)
F.close()
