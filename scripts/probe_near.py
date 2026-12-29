import re, time, unicodedata
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from scraper import fetch
A={'8217':'https://www.okuwa.net/ir/pdf/ https://www.okuwa.net/ir/','7630':'https://www.ichibanya.co.jp/comp/ir/ https://www.ichibanya.jp/ir/ https://www.ichibanya.jp/ir/library/','3333':'https://corporate.cb-asahi.co.jp/ir/ https://corporate.cb-asahi.co.jp/ https://www.cb-asahi.co.jp/ir/','6905':'https://www.cosel.co.jp/ir/ https://www.cosel.co.jp/company/ir/','2742':'https://www.halows.com/ir/ https://www.halows.com/','9425':'https://www.reyuu-japan.com/ir/ https://www.reyuu-japan.com/','5136':'https://tripla.io/ir/','4936':'https://www.axxzia.co.jp/ir/',
'8203':'https://www.mrmaxhd.co.jp/ir/ir-library/schedule/','3186':'https://ir.nextage.jp/calendar/','4645':'https://ir.ichishin.co.jp/ir/calendar.html https://ir.ichishin.co.jp/','7427':'https://echotd.co.jp/ir-info/ir_calendar/','7673':'https://www.daiko-tsusan.co.jp/ja/ir/event.html','3297':'https://www.toubu.co.jp/ir/calendar.html','4992':'https://www.hokkochem.co.jp/ir/ir-event/ir-calendar','8198':'https://www.mv-tokai.co.jp/ir/calendar/','2157':'https://www.koshidakaholdings.co.jp/ja/ir/calendar.html','3607':'https://www.kuraudia.holdings/ir/calender/','8273':'https://www.izumi.co.jp/ir/','2659':'https://www.san-a.co.jp/ir/','2726':'https://www.palgroup.holdings/ir/ https://www.palgroup.holdings/','8278':'https://www.the-fuji.com/company/ir/library https://www.the-fuji.com/company/ir/','2670':'https://www.abc-mart.co.jp/ir/','2493':'https://www.e-supportlink.com/ir/calendar/','7611':'https://hidakaya.hiday.co.jp/ir/ https://hidakaya.hiday.co.jp/','3050':'https://www.dcm-hldgs.co.jp/ir/ https://www.dcm-hldgs.co.jp/','9974':'https://www.belc.jp/ir/ https://www.belc.jp/','9835':'https://www.juntendo.co.jp/ir/','8181':'https://www.totenko.co.jp/','7520':'https://www.eco-s.co.jp/ir/ https://www.eco-s.co.jp/','5900':'https://www.daiken.ne.jp/ir/','2975':'https://www.starmica-holdings.co.jp/ir/','1997':'https://www.eazima.co.jp/ir/','7487':'https://www.ozu.co.jp/ir/','8125':'https://www.wakita.co.jp/ir/','9765':'https://www.k-ohba.co.jp/ir/','5982':'https://www.maruzen-kitchen.co.jp/ir/','6668':'https://www.adtec-rf.co.jp/ir/'}
D=re.compile(r'2026\s?[年./-]\s?12\s?[月./-]|202612|2027\s?[年./-]\s?0?[1-4]\s?[月./-]|(?<!\d)1\s?月.{0,12}(?:決算|四半期)')
W=re.compile(r'決算|四半期|calendar|schedule|カレンダー|スケジュール|短信',re.I)
for c,us in A.items():
    done=set(); q=us.split(); n=0
    while q and n<6:
        u=q.pop(0)
        if u in done: continue
        done.add(u); n+=1
        try:
            if not fetch._allowed(u): print('@@',c,'robots',u); continue
            time.sleep(1); h=fetch._get_plain(u)
        except Exception as e: print('@@',c,str(e)[:60],u); continue
        s=BeautifulSoup(h,'html.parser')
        T=[unicodedata.normalize('NFKC',re.sub(r'\s+',' ',x.get_text(' '))).strip() for x in s.find_all(['tr','li','dl','p','dd','a','div'])]
        L=list(dict.fromkeys(t for t in T if 4<len(t)<160 and D.search(t)))
        print('@@',c,u,'|',' || '.join(L[:8])[:900],flush=True)
        for a in s.find_all('a',href=True):
            t=a.get_text(' ')+a['href']
            v=urljoin(u,a['href']).split('#')[0]
            if re.search(r'calendar|calender|schedule|カレンダー|スケジュール|短信|/ir/?$|ir/news|IRニュース',t,re.I) and v.split('/')[2].split('.')[-2:]==u.split('/')[2].split('.')[-2:] and not v.lower().endswith('.pdf'): q.append(v)
