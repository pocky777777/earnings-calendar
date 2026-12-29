"""決算以外の予定。創薬は承認申請・審査の期限・承認・治験の結果・学会・国の審議会、宇宙・防衛はロケットの打ち上げと、国会・予算・政策など、
エンタメはゲームの発売・映画の公開・催し・裁判など。

元のデータは milestones.json に、会社や当局の発表を見て手で書く（まとめサイトは古い日付が残っていることが
あるので、出典にしない）。毎晩の更新（scraper/pages.py）が、日付を日本時間に直して docs/data/milestones.json に書き出す。

使い方:
    python -m scraper.milestones --check   # 書き方の点検
    python -m scraper.milestones --todo    # 日付が過ぎたのに結果を書いていないもの・長く確かめていないものを並べる
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "milestones.json"
JST = ZoneInfo("Asia/Tokyo")

KINDS = {   # 種類: (表示名, いつもの現地の時刻)。審査の期限は現地のその日いっぱいなので、米国なら日本では翌日になる
    "filing": ("承認申請", "12:00"),
    "review": ("審査の期限", "17:00"),
    "panel": ("国の審議会", "18:00"),
    "approval": ("承認", "12:00"),
    "data": ("治験の結果", "12:00"),
    "meeting": ("学会・イベント", "08:00"),
    "launch": ("打ち上げ", "12:00"),
    "step": ("開発の節目", "12:00"),   # 量子・レアアースの試験や新しい機械の稼働、事業化の判断
    "landing": ("着陸・到着", "12:00"),
    "policy": ("予算・政策", "12:00"),
    "restart": ("発電所の稼働", "12:00"),
    "ruling": ("審査・認可", "12:00"),
    "council": ("会合", "12:00"),
    "auction": ("電力の入札", "12:00"),
    "release": ("発売・公開", "00:00"),   # 米国だけの公開日が、日本の翌日にずれないように0時にする
    "event": ("催し・見本市", "08:00"),
    "deal": ("買収・裁判", "12:00"),
    "central": ("金融政策の会合", "12:00"),
    "fare": ("運賃・料金", "12:00"),   # 鉄道の運賃の改定、航空の燃油サーチャージ
    "price": ("値段の改定", "12:00"),   # 鉄鋼の会社の、鋼材の値上げ
    "stats": ("経済の統計", "08:30"),
    "merger": ("統合・合併", "12:00"),
    "plan": ("会社の予定", "12:00"),      # 商社・海運の、株式分割や航路の変更
    "monthly": ("月の売上", "15:30"),   # monthly.json の、毎月の売上の発表（scraper/highlights.py）
    "output": ("生産量の発表", "08:30"),   # 鉱山の会社
}
NO_COMPANY = ("meeting", "event", "panel", "policy", "council", "auction", "central", "stats")   # 会社を書かなくてよい種類

# 業種ごとの言葉（画面の docs/app.js の MS_WORDS と合わせる）。業種を足すときはここに1つ足す
WORDS = {
    "chem": {"what": "再編・統計", "list": "設備の集約・買収・統計・展示会など", "ask": "に関わる再編・統計などの予定", "title": False},
    "bio": {"what": "治験・承認", "list": "申請・承認・治験など", "ask": "の治験・承認はいつ？", "title": True},
    # title: 会社ページの題名に what を入れるか。会社名と決算日で探す人が多い業種では入れない
    "space": {"what": "打ち上げや国の政策", "list": "打ち上げ・国会など", "ask": "に関わる打ち上げ・国の予定", "title": False},
    "ent": {"what": "発売・公開", "list": "新作の発売・公開、催し、裁判など", "ask": "の新作や催しなどの予定", "title": False},
    "cyber": {"what": "法律・催し", "list": "法律・制度・展示会など", "ask": "に関わる法律・制度・催しの予定", "title": False},
    "quantum": {"what": "輸出規制・試験", "list": "輸出規制・採鉱試験・会議など", "ask": "に関わる輸出規制・試験・会議の予定", "title": False},
    "energy": {"what": "原発・制度", "list": "原発・規制・産油国の会合など", "ask": "に関わる原発・制度の予定", "title": False},
    "bank": {"what": "日銀・統計", "list": "日銀とFRBの会合・経済の統計・銀行の統合など", "ask": "に関わる金利・統計・統合の予定", "title": False},
    "retail": {"what": "消費税・統計", "list": "消費税・売上の統計・買収など", "ask": "に関わる消費税・統計などの予定", "title": False},
    "trade": {"what": "運河・関税", "list": "運河・関税・国際会議・買収など", "ask": "に関わる運河・関税などの予定", "title": False},
    "realestate": {"what": "税制・統計", "list": "税制・住宅の統計・買収など", "ask": "に関わる税制・住宅の統計などの予定", "title": False},
    "food": {"what": "値上げ・税金", "list": "税金・小麦の値段・物価の統計など", "ask": "に関わる税金・値上げなどの予定", "title": False},
    "rail": {"what": "運賃・訪日客", "list": "運賃の改定・訪日客の統計・ダイヤ改正など", "ask": "に関わる運賃・訪日客などの予定", "title": False},
    "software": {"what": "発表会・買収", "list": "新製品の発表会・買収・裁判・AIの規制など", "ask": "に関わる発表会・買収などの予定", "title": False},
    "steel": {"what": "関税・値上げ", "list": "関税・鋼材の値上げ・生産量の統計など", "ask": "に関わる関税・値上げなどの予定", "title": False},
    "medical": {"what": "介護報酬・買収", "list": "介護報酬・米国の医療保険・買収など", "ask": "に関わる介護報酬・買収などの予定", "title": False},
    "water": {"what": "法律・合併", "list": "上下水道の法律と補助・水道会社の合併・国際会議など", "ask": "に関わる法律・合併などの予定", "title": False},
    "machine": {"what": "統計・関税", "list": "機械受注の統計・米国の関税・見本市など", "ask": "に関わる統計・関税などの予定", "title": False},
    "service": {"what": "雇用統計・法律", "list": "雇用の統計・新しい法律・入試など", "ask": "に関わる雇用の統計・法律などの予定", "title": False},
    "telecom": {"what": "電波・見本市", "list": "電波のオークション・見本市・買収など", "ask": "に関わる電波・見本市などの予定", "title": False},
    "auto": {"what": "自動車ショー・統計", "list": "自動車ショー・販売の統計・税金と規制など", "ask": "に関わる自動車ショー・統計などの予定", "title": False},
}
STALE = 30   # この日数より長く出典を見直していない予定は --todo に出す


def load(path: Path = SOURCE) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["items"] if path.exists() else []


def to_jst(d: str, tz: str, time: str) -> date:
    return datetime.fromisoformat(f"{d}T{time}").replace(tzinfo=ZoneInfo(tz)).astimezone(JST).date()


def prepare(items: list[dict], today: date) -> list[dict]:
    """画面とページで使う形にする。
    day: カレンダーに置く日本の日付（日付が出ているものだけ）。until: 何日も続くときの最後の日。
    start / end: 並べ替えと、月ごとの一覧に入れるための期間（時期だけのものは from〜to）。
    state: plan（これから）・check（日付が過ぎて結果を確認中）・done（終わった）。"""
    out = []
    for i in items:
        x = dict(i, kind_name=KINDS[i["kind"]][0])
        if i.get("date"):
            tz, t = i.get("tz", "Asia/Tokyo"), i.get("time") or KINDS[i["kind"]][1]
            x["day"] = x["start"] = to_jst(i["date"], tz, t).isoformat()
            x["until"] = x["end"] = to_jst(i.get("date_end") or i["date"], tz, t).isoformat()
        else:
            x["start"], x["end"] = i["from"], i["to"]
        x["state"] = "done" if i.get("result") else "check" if date.fromisoformat(x["end"]) < today else "plan"
        if x["state"] == "check" and i["kind"] in ("meeting", "event", "release") and i.get("date"):
            x["state"] = "done"   # 学会や発売日は過ぎただけで、書く結果はない（時期だけの発売は、出たかどうかを確かめる）
        out.append(x)
    return sorted(out, key=lambda x: (x["start"], x["end"], x["id"]))


def when(x: dict) -> str:
    """「2月5日（金）」「2027年1〜3月」のような、日本の日付での表示。"""
    if not x.get("day"):
        return x["approx"]
    a, b = date.fromisoformat(x["day"]), date.fromisoformat(x["until"])
    s = f"{a.year}年{a.month}月{a.day}日（{'月火水木金土日'[a.weekday()]}）"
    return s if a == b else s + f"〜{'' if a.month == b.month else f'{b.month}月'}{b.day}日"


def local(x: dict) -> str:
    """日本と現地で日付が違うときだけ、現地の日付を返す。"""
    if not x.get("day") or x["day"] == x["date"]:
        return ""
    d = date.fromisoformat(x["date"])
    e = date.fromisoformat(x.get("date_end") or x["date"])
    return f"現地 {d.month}月{d.day}日" + ("" if d == e else f"〜{e.day}日" if d.month == e.month else f"〜{e.month}月{e.day}日")


def problems(items: list[dict], ids: set[str], industries: set[str]) -> list[str]:
    out, seen = [], set()
    for i in items:
        k = i.get("id", "?")
        if k in seen:
            out.append(f"{k}: id が重なっています")
        seen.add(k)
        if i.get("kind") not in KINDS:
            out.append(f"{k}: kind は {'・'.join(KINDS)} のどれか")
            continue
        if bad := [c for c in i.get("companies", []) if c not in ids]:
            out.append(f"{k}: companies.json に無い会社 {bad}")
        if not i.get("companies") and i["kind"] not in NO_COMPANY:
            out.append(f"{k}: 会社がありません")
        if i.get("industry") not in industries:
            out.append(f"{k}: industry がありません")
        if not i.get("title") or len(i["title"]) > 50 or not i.get("note"):
            out.append(f"{k}: title（50字まで）と note が要ります")
        if not re.match(r"https?://", i.get("source", "")) or not i.get("source_name"):
            out.append(f"{k}: 出典の名前とURLが要ります")
        try:
            date.fromisoformat(i["checked"])
            if i.get("date"):
                ZoneInfo(i.get("tz", "Asia/Tokyo"))
                if date.fromisoformat(i["date"]) > date.fromisoformat(i.get("date_end") or i["date"]):
                    out.append(f"{k}: date_end が date より前です")
            elif not i.get("approx") or date.fromisoformat(i["from"]) > date.fromisoformat(i["to"]):
                out.append(f"{k}: 日付が無いときは approx（表示する時期）と from・to が要ります")
        except (KeyError, ValueError) as e:
            out.append(f"{k}: 日付の書き方がちがいます（{e}）")
    return out


def main(argv: list[str]) -> int:
    items = load()
    cfg = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))
    if bad := problems(items, {c["id"] for c in cfg["companies"]}, {i["id"] for i in cfg["industries"]}):
        print("\n".join(bad))
        return 1
    if "--todo" in argv:
        today = datetime.now(JST).date()
        for x in prepare(items, today):
            if x["state"] == "check":
                print(f"結果を書く: {x['id']} {when(x)} {x['title']} {x['source']}")
            elif x["state"] == "plan" and x["kind"] not in ("meeting", "event") and today - date.fromisoformat(x["checked"]) > timedelta(days=STALE):
                print(f"出典を見直す: {x['id']} {when(x)} {x['title']} {x['source']}")
            elif x["state"] == "plan" and date.fromisoformat(x["start"]) - today <= timedelta(days=7) and x["kind"] not in ("meeting", "event"):
                print(f"もうすぐ（早まることがある）: {x['id']} {when(x)} {x['title']} {x['source']}")
        from scraper import highlights, ipo   # highlights.py もこのファイルを使うので、ここで読む
        print("\n".join(highlights.todo(today) + ipo.todo(today)))
        return 0
    print(f"OK: {len(items)}件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
