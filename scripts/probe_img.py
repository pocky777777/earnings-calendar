import io, json, re, sys, time, subprocess, unicodedata
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from PIL import Image
from scraper import fetch
i, n = map(int, sys.argv[1].split("/"))
T = list(json.load(open("targets.json")).items())[i-1::n]
SKIP = re.compile(r"logo|icon|btn|button|banner|bnr|arrow|header|footer|sns|\.svg|data:", re.I)
def one(it):
    try: return _one(it)
    except Exception as e: return it[0], []
def _one(it):
    cid, urls = it; out = []
    for u in urls:
        try:
            if not fetch._allowed(u): continue
            h = fetch._get_plain(u)
        except Exception as e: continue
        k = 0
        for g in BeautifulSoup(h, "html.parser").find_all("img"):
            v = g.get("data-src") or g.get("src") or ""
            if not v or SKIP.search(v): continue
            v = urljoin(u, v)
            try:
                if not fetch._allowed(v): continue
                time.sleep(1); r = fetch._http_get(v, headers={"User-Agent": fetch.USER_AGENT}, timeout=30)
                if r.status_code != 200 or len(r.content) < 8000: continue
                im = Image.open(io.BytesIO(r.content)).convert("RGB")
            except Exception: continue
            if im.width < 380 or im.height < 120: continue
            k += 1
            if k > 4: break
            f = min(3, 2600/im.width); im = im.resize((int(im.width*f), int(im.height*f)))
            p = f"/tmp/{cid}_{k}.png"; im.save(p)
            t = subprocess.run(["tesseract", p, "-", "-l", "jpn+eng", "--psm", "11"], capture_output=True, text=True, timeout=60, env={**__import__("os").environ,"OMP_THREAD_LIMIT":"1"}).stdout
            t = unicodedata.normalize("NFKC", t); t = re.sub(r"(?<=[^\x00-\x7f]) (?=[^\x00-\x7f])", "", re.sub(r"\s+", " ", t))
            if re.search(r"決算|四半期", t) and re.search(r"月", t): out.append([v, t[:900]])
        if out: break
    return cid, out
with ThreadPoolExecutor(4) as p:
    for cid, o in p.map(one, T):
        if o: print("@@" + json.dumps([cid, o], ensure_ascii=False), flush=True)
