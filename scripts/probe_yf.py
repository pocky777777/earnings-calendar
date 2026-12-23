import json,time,yfinance as yf
S="""AGLT ISRG SYK ROK HON EMR ZBRA CGNX SYM SERV DE NOVT ALNT TKR RRX MP LSCC SYNA PRCT RR CAT KSCP PDYN PATH MOG-A OII AVAV PH ETN GXO
ABBN.SW ABB SIE.DE SHA0.DE KGX.DE AUTO.OL HEXA-B.ST DSY.PA OCDO.L KRN.DE 9880.HK 688836.SS 2432.HK 277810.KQ 454910.KS 2590.HK 300024.SZ 002747.SZ 002050.SZ 2050.HK 601689.SS 688017.SS 003021.SZ 300124.SZ 2049.TW 4576.TW 2395.TW 1597.TW 108490.KQ 056080.KQ 066570.KS 058610.KQ 300660.SZ 603728.SS 002472.SZ 002896.SZ 6100.HK 1021.HK 2715.HK 9880.HK 02498.HK
6954.T 6506.T 7012.T 6645.T 6861.T 6324.T 6268.T 6481.T 6479.T 6594.T 6471.T 6472.T 6273.T 6383.T 6134.T 6104.T 6770.T 6407.T 6592.T 4425.T 7779.T 3741.T 6702.T 6622.T 6258.T 6516.T 6652.T 7272.T 5574.T 278A.T 6951.T 7011.T 6103.T 6141.T 6465.T 6592.T 5991.T 6305.T 9107.T 6235.T 6588.T""".split()
o={}
for s in S:
    t=yf.Ticker(s); r={}
    try:
        i=t.info; r={k:i.get(k) for k in ('longName','shortName','marketCap','currency','website','irWebsite','sector','fullExchangeName','regularMarketPrice')}
    except Exception as e: r['err']=str(e)[:80]
    try:
        d=t.get_earnings_dates(limit=12)
        r['dates']=[[x.strftime('%Y-%m-%d %H:%M %z'),None if a!=a else a,None if f!=f else f] for x,a,f in zip(d.index,d['EPS Estimate'],d['Reported EPS'])]
    except Exception as e: r['derr']=str(e)[:80]
    o[s]=r; print(s,r.get('longName'),len(r.get('dates',[])),flush=True); json.dump(o,open('probe_out/yf.json','w'),ensure_ascii=False); time.sleep(.6)
