"""予定表のページから決算の日付を読む（companies.json の sources に "style": "calendar" と書いた会社）。

extract.py は国内と米国の書き方に合わせてある。欧州やアジアの会社の予定表は
「23 Feb 2027 18:00 CET Quarterly results」「09.03.2027 Annual Media Conference」のように日が先に来て、
項目の名前もまちまちなので、こちらで読む。年が書かれた日付だけを使い、推測はしない。

- 1行に日付と項目名があれば、その組を使う。
- 日付だけの行は、隣の行（date_line が before なら次、after なら前）の項目名と組にする。
- 決算の言葉があり、総会・配当・展示会などの言葉がない項目だけを拾う。
"""
from __future__ import annotations

import re
from datetime import date

from .extract import MONTHS, Candidate, find_label

_M = r"(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\b\.?"
DATES = [
    ("dmy", re.compile(rf"(?<![\d.])(\d{{1,2}})(?:st|nd|rd|th)?[\s\-/.]*{_M}[\s\-/,.]*(20\d\d)(?!\d)", re.I)),
    ("mdy", re.compile(rf"\b{_M}\s*(\d{{1,2}})(?:st|nd|rd|th)?\s*,?\s*(20\d\d)(?!\d)", re.I)),
    ("ymd", re.compile(r"(?<!\d)(20\d\d)\s*[./\-年]\s*(\d{1,2})\s*[./\-月]\s*(\d{1,2})(?!\d)")),
    ("num", re.compile(r"(?<![\d.])(\d{1,2})\s*[.\-]\s*(\d{1,2})\s*[.\-]\s*(20\d\d)(?!\d)")),   # 09.03.2027（欧州式。/ は米国式と見分けられないので読まない）
]
RESULT = re.compile(
    r"\bresults?\b|earnings|(?:quarterly|interim|half[- ]year(?:ly)?|annual|financial) (?:report|statement|financial report|revenue|sales)|"
    r"\b(?:q[1-4]|[1-4]q|first|second|third|1st|2nd|3rd|full)[- ](?:quarter |year )?(?:20\d\d )?(?:sales|revenues?|report|statement|trading update)|"
    r"quarter(?:ly)? (?:sales|revenue|statement)|sales and revenue|決算|業績", re.I)
OTHER = re.compile(
    r"general meeting|shareholders?['’]? meeting|\bAGM\b|dividend|quiet period|closed period|silent period|\bforum\b|roadshow|"
    r"capital markets? day|investor day|summit|trade fair|sustainability report|remuneration|consensus|pre-close|"
    r"(?:technology|healthcare|industrials?|growth|global|annual|investor|tmt|tech) conference(?! call)|to (?:announce|report|release)\b|"
    r"株主総会|配当|権利|基準日|月次|説明会資料|訂正", re.I)
# 会社が「目安」と断っている日付（"Estimated Earnings Dates" など）は、確定として扱わない
TENTATIVE = re.compile(r"\bestimated\b|\btentative|date preliminary|planned earnings|target earnings|approximate", re.I)
NOISE = re.compile(r"\b(?:mon|tue|tues|wed|wednes|thu|thur|thurs|fri|sat|satur|sun)(?:day)?\b|\b(?:[ECMPB]?[SDE]?[SDE]T|GMT|UTC|HKT|KST|JST|AM|PM|at|on|date|time)\b|"
                   r"[•|:：\-–,.()（）/\s日月火水木金土年\d]", re.I)


def find(line: str) -> list[tuple[int, int, date]]:
    out: list[tuple[int, int, date]] = []
    for kind, rx in DATES:
        for m in rx.finditer(line):
            if any(s < m.end() and m.start() < e for s, e, _ in out):
                continue
            a, b, c = m.groups()
            try:
                d = {"dmy": lambda: date(int(c), MONTHS[b[:3].lower()], int(a)),
                     "mdy": lambda: date(int(c), MONTHS[a[:3].lower()], int(b)),
                     "ymd": lambda: date(int(a), int(b), int(c)),
                     "num": lambda: date(int(c), int(b), int(a))}[kind]()
            except ValueError:
                continue
            out.append((m.start(), m.end(), d))
    return sorted(out)


def extract_schedule(lines: list[str], today: date, date_line: str = "before",
                     window_days: tuple[int, int] = (-400, 200)) -> list[Candidate]:
    parsed = [(line, find(line)) for line in lines]
    out: dict[date, Candidate] = {}

    def add(d: date, text: str) -> None:
        if not RESULT.search(text) or OTHER.search(text) or TENTATIVE.search(text) or not window_days[0] <= (d - today).days <= window_days[1]:
            return
        out.setdefault(d, Candidate(date=d, label=find_label(text, "en"), context=text[:200], primary=True))

    for i, (line, dates) in enumerate(parsed):
        if not dates or len(line) > 400 or any(TENTATIVE.search(l) for l in lines[max(0, i - 2): i + 2]):
            continue
        rest = line
        for s, e, _ in reversed(dates):
            rest = rest[:s] + " " + rest[e:]
        if len(dates) == 1 and len(NOISE.sub("", rest)) <= 3:
            for step in (1, 2):   # 日付と項目名のあいだに時刻だけの行が入ることがある
                j = i + step if date_line == "before" else i - step
                if not 0 <= j < len(parsed) or parsed[j][1]:
                    break
                if len(NOISE.sub("", parsed[j][0])) > 3:
                    add(dates[0][2], parsed[j][0])
                    break
            continue
        if len(dates) == 1:
            add(dates[0][2], rest)
            continue
        if NOISE.sub("", line[: dates[0][0]]):   # 項目名が先、日付が後の並び
            starts = [0] + [e for _, e, _ in dates[:-1]]
            for (s, _, d), st in zip(dates, starts):
                add(d, line[st:s])
        else:
            ends = [s for s, _, _ in dates[1:]] + [len(line)]
            for (_, e, d), en in zip(dates, ends):
                add(d, line[e:en])
    return sorted(out.values(), key=lambda c: c.date)
