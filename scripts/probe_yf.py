import json,time,yfinance as yf
S="""LLY PFE MRK JNJ ABBV AMGN BMY GILD VRTX REGN BIIB NVO ROG.SW NOVN.SW NVS AZN GSK SNY BAYN.DE MRNA BNTX ALNY INCY ARGX BMRN NTLA CRSP BEAM VKTX INSM EXEL BBIO SRPT PRAX LEGN ONC UTHR NBIX IONS AXSM MDGL CYTK RVMD SMMT ARWR RXRX SDGR TEM DYN AGIO IBRX QURE TMO DHR A WST CRL IQV ICLR RGEN LONN.SW 207940.KS 068270.KS 2269.HK 2359.HK 603259.SS 1801.HK 1177.HK 600276.SS 9926.HK TECH ILMN CGEM BLTE TAK ISRG 4502.T 4568.T 4519.T 4503.T 4523.T 4507.T 4578.T 4151.T 4528.T 4506.T 4536.T 4516.T 4521.T 4527.T 4569.T 4548.T 4552.T 4540.T 4887.T 4553.T 2914.T 4588.T 219A.T 4587.T 4592.T 4565.T 4599.T 7776.T 4974.T 4593.T 4883.T 4884.T 4563.T 4571.T 4594.T 4583.T 4572.T 4575.T 4582.T 4576.T 4598.T 4597.T 4596.T 4885.T 4891.T 4892.T 4893.T 4894.T 190A.T 206A.T 130A.T 2160.T 4579.T 4564.T 4586.T 7096.T 4584.T 4591.T 4595.T 4888.T 4889.T 4890.T 4570.T 4978.T 372A.T 504A.T 402A.T 4901.T 5201.T 2395.T 2183.T 6869.T 7747.T 4204.T 4205.T 6376.T 8086.T 2413.T 7751.T 7701.T 2150.T 4554.T 4549.T""".split()
o={}
for s in S:
    t=yf.Ticker(s); r={}
    try:
        i=t.info; r={k:i.get(k) for k in ('longName','shortName','marketCap','currency','website','irWebsite','sector','fullExchangeName','regularMarketPrice','longBusinessSummary')}
    except Exception as e: r['err']=str(e)[:80]
    try:
        d=t.get_earnings_dates(limit=16)
        r['dates']=[[x.strftime('%Y-%m-%d %H:%M %z'),None if a!=a else a,None if f!=f else f] for x,a,f in zip(d.index,d['EPS Estimate'],d['Reported EPS'])]
    except Exception as e: r['derr']=str(e)[:80]
    o[s]=r; print(s,r.get('longName'),len(r.get('dates',[])),flush=True); json.dump(o,open('probe_out/yf.json','w'),ensure_ascii=False); time.sleep(.6)
