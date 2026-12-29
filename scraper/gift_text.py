"""一時的な確かめ直し用。優待の出典のページの文を読み、圧縮してログに出す（mainには入れない）。"""
import base64, json, re, sys, time, unicodedata, zlib
from concurrent.futures import ThreadPoolExecutor
from . import fetch
from .extract import html_to_lines
from .gift_watch import read_pdf, matches, gift_lines, YUTAI
from .update import CONFIG
KEY = re.compile(r"優待|贈呈|進呈|基準日|継続|保有|株以上|円分|円相当|QUO|クオ|ポイント|割引|株主名簿")
n, of = map(int, sys.argv[1].split("/"))
co = {c["id"]: c for c in json.loads(CONFIG.read_text())["companies"]}
gifts = json.loads(YUTAI.read_text())["companies"]
done = set(json.loads(open('scraper/gift_done.json').read()))
mine = [x for x in sorted(gifts) if x not in done][n - 1::of]
def pick(lines):
    lines = [re.sub(r"\s+", " ", unicodedata.normalize("NFKC", x)).strip() for x in lines]
    lines = [x for x in lines if x]
    keep = set()
    for i, x in enumerate(lines):
        if KEY.search(x): keep.update(range(max(0, i - 3), min(len(lines), i + 9)))
    out = []; total = 0
    for i in sorted(keep):
        x = lines[i][:500]
        if x in out[-6:]: continue
        total += len(x)
        if total > 9000: break
        out.append(x)
    return out
def one(cid):
    url = gifts[cid]["source"]
    if co.get(cid, {}).get("tls_legacy"): fetch._legacy_hosts.add(fetch.urlparse(url).netloc)
    try:
        if ".pdf" in url.lower(): raw = read_pdf(url)
        elif fetch._allowed(url): raw = html_to_lines(fetch._get_plain(url))
        else: return cid, {"e": "robots"}
        return cid, {"t": pick(raw), "m": bool(gift_lines(raw)) and matches(gifts[cid], raw)}
    except Exception as e: return cid, {"e": str(e)[:80]}
with ThreadPoolExecutor(8) as p: got = dict(p.map(one, mine))
end = time.monotonic() + 40 * 60
for cid, r in got.items():
    url = gifts[cid]["source"]
    if r.get("m") or r.get("e") or ".pdf" in url.lower() or time.monotonic() > end: continue
    try:
        raw = html_to_lines(fetch._get_rendered(url))
        if len("".join(pick(raw))) > len("".join(r["t"])): got[cid] = {"t": pick(raw), "m": bool(gift_lines(raw)) and matches(gifts[cid], raw), "r": 1}
    except Exception as e: r["re"] = str(e)[:60]
fetch.close()
b = base64.b64encode(zlib.compress(json.dumps(got, ensure_ascii=False).encode(), 9)).decode()
for i in range(0, len(b), 4000): print(f"@@{i//4000:04d} {b[i:i+4000]}")
print("@@END", len(b), len(got))
