import base64, html, io, json, re, time
import requests
from PIL import Image
API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "earnings-calendar-bot/0.2 (+https://github.com/pocky777777/earnings-calendar)"}
Q = {"h3": ("H-IIA rocket launch Tanegashima", 3), "starship": ("Starship SpaceX launch pad", 4), "satellite": ("satellite spacecraft clean room", 4), "satorbit": ("artist concept satellite orbiting Earth", 3), "antenna": ("Deep Space Network antenna", 4), "earth": ("city lights at night from International Space Station", 4), "moon": ("lunar surface Apollo", 3), "lander": ("Blue Ghost lunar lander", 3), "iss": ("International Space Station exterior solar arrays", 3), "fighter": ("F-35A in flight", 4), "f15": ("Japan Air Self-Defense Force F-15J", 3), "ship": ("guided-missile destroyer underway", 4), "sub": ("submarine surfaced underway", 3), "missile": ("Patriot missile live fire", 4), "radar": ("radar antenna military", 4), "drone": ("MQ-9 Reaper in flight", 4), "quad": ("quadcopter drone soldier training", 4), "engine": ("jet engine maintenance turbine", 4), "airliner": ("airliner in flight", 3), "pentagon": ("Pentagon aerial view", 3), "tank": ("tank live fire exercise", 3), "control": ("mission control room NASA consoles", 3)}
OK = re.compile(r"public domain|^cc0|^pd", re.I)
strip = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()[:120]
def get(url, **kw):
    for i in range(4):
        r = requests.get(url, headers=UA, timeout=60, **kw); time.sleep(2.5)
        if r.status_code == 200: return r
        time.sleep(15)
    return None
for name, (q, n) in Q.items():
    r = get(API, params={"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 30, "gsrsearch": q + " filetype:bitmap haslicense:unrestricted", "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": 640})
    if not r: print("NG", name, flush=True); continue
    k = 0; seen = set(); pages = r.json().get("query", {}).get("pages", {}); print("HIT", name, len(pages), flush=True)
    for p in sorted(r.json().get("query", {}).get("pages", {}).values(), key=lambda p: p["index"]):
        i = p["imageinfo"][0]; m = i.get("extmetadata", {}); lic = m.get("LicenseShortName", {}).get("value", "")
        if not OK.search(lic) or i["width"] < i["height"] * 1.05: continue
        key = re.sub(r'\\W|\\d', '', p['title'])[:30]
        if key in seen: continue
        seen.add(key)
        g = get(i["thumburl"])
        if not g: continue
        im = Image.open(io.BytesIO(g.content)).convert("RGB"); w, h = im.size
        if w / h > 1.5: x = (w - h * 1.5) / 2; im = im.crop((int(x), 0, int(x + h * 1.5), h))
        else: y = (h - w / 1.5) / 2; im = im.crop((0, int(y), w, int(y + w / 1.5)))
        b = io.BytesIO(); im.resize((288, 192), Image.LANCZOS).save(b, "WEBP", quality=78)
        k += 1
        print("PH " + json.dumps({"n": f"{name}{k}", "title": p["title"][5:].rsplit(".", 1)[0], "author": strip(m.get("Artist", {}).get("value")), "license": lic, "source": i["descriptionurl"], "b": base64.b64encode(b.getvalue()).decode()}, ensure_ascii=False), flush=True)
        if k >= n: break
