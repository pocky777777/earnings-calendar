import json, time
import yfinance as yf
T="PANW CRWD ZS FTNT NET OKTA S RBRK NTSK SAIL CHKP QLYS TENB CSCO FFIV AKAM GEN RPD CVLT OSPN VRSN IBM CACI BAH YUBICO.ST FSECURE.HE NCC.L YSN.DE 053800.KQ 4704.T 4498.T 3692.T 2326.T 4475.T 4258.T 3788.T 4493.T 3040.T 436A.T 5599.T 3774.T 4307.T 5246.T 4398.T 3968.T 3762.T 4441.T 338A.T 153A.T 9735.T 2331.T".split()
out={}
for s in T:
    try:
        h=yf.Ticker(s).history(start='2026-10-01',auto_adjust=False)
        out[s]={str(i.date()):round(float(c),3) for i,c in zip(h.index,h.Close) if c==c}
    except Exception as e: out[s]=str(e)
    time.sleep(.5)
json.dump(out,open('probe/hist.json','w'))
