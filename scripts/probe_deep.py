"""一時ブランチ用: 日付がまだ確定していない日本の会社のサイトを、動くページ・下の階層・PDF・画像まで読む。robots.txt を守り、断られたら読まない。"""
import asyncio, io, json, re, subprocess, sys, time, unicodedata, tempfile, os
from urllib.parse import urljoin, urlparse
from playwright.async_api import async_playwright
from scraper import fetch, audit
i, n = map(int, sys.argv[1].split("/"))
cs = json.load(open("companies.json"))["companies"]; d = json.load(open("docs/data/earnings.json"))
nx = audit.next_events(d["events"])
mine = [c for c in cs if c["market"] == "JP" and (c["id"] not in nx or nx[c["id"]]["status"] == "estimated" or nx[c["id"]].get("approx"))and c["id"] in set(json.load(open("few.json")))][i-1::n]
CAL = re.compile(r"カレンダー|スケジュール|IR ?予定|年間予定|calend[ae]r|schedule|ir_?event|/events?\b", re.I)
IR = re.compile(r"\bIR\b|投資家|株主|investor|/ir(/|\.|$|_)|/investors?(/|\.|$)", re.I)
NEWS = re.compile(r"IR ?(ニュース|情報|ライブラリ)|ir/?(news|library)|決算|短信|説明会|library|financ", re.I)
FILE = re.compile(r"\.(ics|zip|xlsx?|docx?|pptx?|mp4|jpe?g|png|gif)($|\?)|mailto:|tel:|javascript:|twitter|x\.com|facebook|linkedin|youtube|instagram", re.I)
FEED = re.compile(r"eir-parts|irpocket|xj-storage|pronexus|net-ir|irstreet|ircms|ir-?search|\bir\.", re.I)
PDFOK = re.compile(r"説明|短信|補足|株主|通信|レポート|報告|カレンダー|スケジュール|プレゼン|決算|result|present|tanshin|setsumei", re.I)
D = re.compile(r"(?:2027\s*年?|令和\s*9\s*年|R9|’27|'27)\s*[年/.\-]?\s*0?[1-4]\s*[月/.\-]\s*(?:\d{1,2}|[上中下]旬|末)|(?<![\d/.])0?[1-4]\s*月\s*(?:\d{1,2}\s*日|[上中下]旬)|(?<![\d/.])0?[1-3]\s*/\s*\d{1,2}(?![\d/.])")
DY = re.compile(r"(?:2027\s*年?|令和\s*9\s*年|’27|'27)\s*[年/.\-]?\s*0?[1-4]\s*[月/.\-]\s*(?:\d{1,2}|[上中下]旬|末)")
K = re.compile(r"決算|業績発表|短信|四半期|1Q|2Q|3Q|4Q")
nz = lambda s: unicodedata.normalize("NFKC", s)
def site(u):
    p = urlparse(u).netloc.split(":")[0].split("."); return ".".join(p[-3:] if len(p) > 2 and len(p[-2]) <= 3 else p[-2:])
def snip(txt, rx):
    ls = [x for x in (" ".join(nz(l).split()) for l in txt.split("\n")) if x]; out = []
    for k, x in enumerate(ls):
        for m in rx.finditer(x):
            ctx = x if K.search(x) else " | ".join(ls[max(0, k-1):k+3])
            if not K.search(ctx): continue
            p = max(ctx.find(m[0]), 0); s = ctx[max(0, p-55):p+100]
            if s not in out: out.append(s)
    return out
last = {}
async def turn(u):
    h = urlparse(u).netloc
    while time.monotonic() - last.get(h, 0) < 1.2: await asyncio.sleep(.3)
    last[h] = time.monotonic()
async def allowed(u): return await asyncio.to_thread(fetch._allowed, u)
async def one(ctx, c):
    base = c["ir_url"]; own = {site(base)}; root = "{0.scheme}://{0.netloc}".format(urlparse(base))
    q = [(0, s["url"]) for s in c.get("sources", []) if "yahoo" not in s["url"]] + [(0.5, base), (3, root + "/")]
    seen, err, found, pdf, img = set(), [], [], {}, {}; pages = 0
    pg = await ctx.new_page(); t0 = time.monotonic()
    while q and pages < 16 and time.monotonic() - t0 < 150:
        q.sort(key=lambda t: t[0]); pr, u = q.pop(0)
        if u in seen: continue
        seen.add(u)
        if not await allowed(u): err.append("robots"); continue
        await turn(u); pages += 1
        try:
            r = await pg.goto(u, timeout=25000, wait_until="domcontentloaded")
            st = r.status if r else 0
            if st in (401, 403, 429): err.append(str(st)); break
            if st >= 400: err.append(str(st)); continue
            try: await pg.wait_for_load_state("networkidle", timeout=5000)
            except Exception: pass
            own.add(site(pg.url)); links = []
            for f in pg.frames:
                try:
                    t = await f.evaluate("()=>document.body?document.body.innerText+'\\n'+[...document.querySelectorAll('details,[hidden],.tab,[class*=tab],[class*=acc]')].map(e=>e.textContent).join('\\n'):''")
                    cal = bool(CAL.search(urlparse(f.url).path))
                    for s in snip(t, D if cal or CAL.search(await pg.title()) else DY): found.append([u, s])
                    links += await f.evaluate("()=>[...document.querySelectorAll('a[href]')].map(a=>[a.href,(a.innerText||a.querySelector('img')?.alt||'').slice(0,90)])")
                    if cal or CAL.search(t[:20000]):
                        for s, a, w in await f.evaluate("()=>[...document.images].map(m=>[m.currentSrc||m.src,m.alt,m.naturalWidth])"):
                            if w >= 350 and re.search(r"cal|sche|sced|event|nenkan|カレンダー|スケジュール|予定", s.split('/')[-1] + a + (s if cal else ""), re.I): img[s] = u
                except Exception: pass
        except Exception as e: err.append(str(e)[:25].replace("\n", " ")); continue
        for v, t in links:
            v = v.split("#")[0]
            if not v.startswith("http") or v in seen: continue
            pa = urlparse(v).path
            if ".pdf" in v.lower():
                if PDFOK.search(nz(t)) or CAL.search(v): pdf.setdefault(v, (0 if CAL.search(t+v) else 1 if re.search("説明|補足|present|setsumei", t+v, re.I) else 2, len(pdf)))
                continue
            if FILE.search(v) or (site(v) not in own and not FEED.search(v) and not (IR.search(t) and len(own) < 5)): continue
            if site(v) not in own and not FEED.search(v): own.add(site(v))
            r = 1 if CAL.search(t) or CAL.search(pa) else 1.5 if IR.search(t) and len(pa) < 14 else 1.8 if NEWS.search(t) and IR.search(v) else 2 + min(len(pa), 60)/100 if IR.search(t) or IR.search(pa) else None
            if r and not any(v == x for _, x in q): q.append((r, v))
        if any(DY.search(s) and re.search("発表|公表|開示", s) for _, s in found): break
    await pg.close()
    hit = any(DY.search(s) for _, s in found)
    if not hit and "403" not in err:
        for v, _ in sorted(pdf.items(), key=lambda t: t[1])[:6]:
            if not await allowed(v): continue
            await turn(v)
            try:
                r = await asyncio.to_thread(fetch._http_get, v, headers={"User-Agent": fetch.USER_AGENT}, timeout=30)
                if r.status_code != 200 or len(r.content) > 25_000_000: continue
                with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
                    f.write(r.content); f.flush()
                    t = (await asyncio.to_thread(subprocess.run, ["pdftotext", "-layout", f.name, "-"], capture_output=True, text=True, timeout=60)).stdout
                S = [s for s in snip(t, DY) if re.search("発表|公表|予定|開示|スケジュール|カレンダー", s)]
                for s in S[:4]: found.append([v, "PDF " + s])
            except Exception as e: err.append("P" + str(e)[:15])
        for v, u in list(img.items())[:4]:
            if not v.startswith("http") or not await allowed(v): continue
            await turn(v)
            try:
                from PIL import Image
                r = await asyncio.to_thread(fetch._http_get, v, headers={"User-Agent": fetch.USER_AGENT}, timeout=30)
                im = Image.open(io.BytesIO(r.content)).convert("RGB"); f = min(3, 2600/im.width); im = im.resize((int(im.width*f), int(im.height*f)))
                with tempfile.NamedTemporaryFile(suffix=".png") as fp:
                    im.save(fp.name)
                    t = (await asyncio.to_thread(subprocess.run, ["tesseract", fp.name, "-", "-l", "jpn+eng", "--psm", "11"], capture_output=True, text=True, timeout=90, env={**os.environ, "OMP_THREAD_LIMIT": "1"})).stdout
                t = re.sub(r"(?<=[^\x00-\x7f]) (?=[^\x00-\x7f])", "", nz(re.sub(r"\s+", " ", t)))
                found.append([v, "IMG " + t[:500]])
            except Exception as e: err.append("I" + str(e)[:15])
    print("@@" + json.dumps([c["id"], found[:14], sorted(set(err))[:4], pages, len(pdf), len(img)], ensure_ascii=False), flush=True)
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); q = asyncio.Queue(); [q.put_nowait(c) for c in mine]
        async def w():
            while not q.empty():
                c = q.get_nowait(); ctx = await b.new_context(user_agent=fetch.USER_AGENT, locale="ja-JP", viewport={"width": 1280, "height": 900})
                try: await asyncio.wait_for(one(ctx, c), 330)
                except BaseException as e: print("@@" + json.dumps([c["id"], [], ["T" + str(e)[:30]], 0, 0, 0]), flush=True)
                try: await ctx.close()
                except Exception: pass
        await asyncio.gather(*[w() for _ in range(6)])
        await b.close()
print("社数", len(mine)); asyncio.run(main())
