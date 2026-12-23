import base64, html, io, json, re, time
import requests
from PIL import Image
API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "earnings-calendar-bot/0.2 (+https://github.com/pocky777777/earnings-calendar)"}
Q = {"rocket": ("Falcon 9 launch", 4), "h3": ("H3 launch vehicle Tanegashima", 3), "heavy": ("Falcon Heavy booster landing", 3), "starship": ("Starship launch Starbase", 2), "satellite": ("satellite in orbit rendering NASA", 3), "smallsat": ("CubeSat deployment ISS", 3), "antenna": ("satellite ground station antenna", 4), "earth": ("Earth from orbit night lights ISS", 4), "moon": ("Moon surface lander NASA", 3), "iss": ("International Space Station exterior", 3), "nebula": ("space debris orbit illustration", 2), "fighter": ("F-35 in flight", 4), "f15": ("F-15J JASDF", 2), "ship": ("guided missile destroyer at sea", 4), "sub": ("submarine surfaced US Navy", 2), "missile": ("Patriot missile launch", 3), "radar": ("military radar antenna", 3), "drone": ("military drone MQ-9 flight", 4), "quad": ("small unmanned aircraft quadcopter soldier", 3), "engine": ("jet engine turbofan maintenance", 4), "airliner": ("Boeing 787 in flight", 3), "pentagon": ("Pentagon aerial", 2), "tank": ("tank military vehicle exercise", 2), "control": ("mission control center room", 2)}
OK = re.compile(r"public domain|^cc0|^pd", re.I)
strip = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()[:120]
def get(url, **kw):
    for i in range(4):
        r = requests.get(url, headers=UA, timeout=60, **kw); time.sleep(2.5)
        if r.status_code == 200: return r
        time.sleep(15)
    return None
for name, (q, n) in Q.items():
    r = get(API, params={"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 30, "gsrsearch": q + " filetype:bitmap", "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": 640})
    if not r: print("NG", name, flush=True); continue
    k = 0
    for p in sorted(r.json().get("query", {}).get("pages", {}).values(), key=lambda p: p["index"]):
        i = p["imageinfo"][0]; m = i.get("extmetadata", {}); lic = m.get("LicenseShortName", {}).get("value", "")
        if not OK.search(lic) or i["width"] < i["height"] * 1.05: continue
        g = get(i["thumburl"])
        if not g: continue
        im = Image.open(io.BytesIO(g.content)).convert("RGB"); w, h = im.size
        if w / h > 1.5: x = (w - h * 1.5) / 2; im = im.crop((int(x), 0, int(x + h * 1.5), h))
        else: y = (h - w / 1.5) / 2; im = im.crop((0, int(y), w, int(y + w / 1.5)))
        b = io.BytesIO(); im.resize((288, 192), Image.LANCZOS).save(b, "WEBP", quality=78)
        k += 1
        print("PH " + json.dumps({"n": f"{name}{k}", "title": p["title"][5:].rsplit(".", 1)[0], "author": strip(m.get("Artist", {}).get("value")), "license": lic, "source": i["descriptionurl"], "b": base64.b64encode(b.getvalue()).decode()}, ensure_ascii=False), flush=True)
        if k >= n: break
