"""Reconstruct period score-equivalent ratings (Python 3, requests, beautifulsoup4).

Reads the CSV on repeat runs. --refresh rebuilds it from the Dutch association
and OlimpBase. No game engine, adjustment to project scale, or imputation.
"""
import csv
from concurrent.futures import ThreadPoolExecutor
from math import log, sqrt
from pathlib import Path
import re
import sys

OUT = Path(__file__).with_name('period-games.csv')
T = 'https://www.csvn.nl/index.php/historie/mens-computer/{}-aegon-{}'
E = 'https://www.olimpbase.org/Elo/Elo{}01e.html'
# Standings number -> opponent's FIDE ID. Deliberately include only identified
# names. Dirk van Geet is listed inactive. Nico Kuijf is not Rini (Marinus).
ids = {
    1996: {1:2000032,2:1000020,3:13300016,4:400033,6:1000454,7:1000420,
           8:1002635,9:1000179,10:2000059,16:2800080,18:4101359,32:1000233,
           47:1004743,48:1001019,57:700231,59:1000411,60:1002155,61:1003321,
           67:1000098,76:1004786,78:201138,81:4603257,88:1001710},
    1997: {1:2800080,2:2000032,3:1000128,6:8600015,7:1000020,8:4500024,
           10:1000233,16:14901536,17:1000063,18:1000454,20:400033,21:1000110,
           24:2000059,25:4101359,28:1002635,30:700231,32:1004786,38:1000411,
           42:1000179,47:1000098,48:1002155,50:4603257,53:1000420,68:1000624,
           71:1001019,75:1005456}
}
# SS 64 pp 10-11, second (player) column; OCR transcription. Includes non-FIDE
# ratings. Never replace missing FIDE ratings with these in the FIDE subset.
event96 = {
    1:2630,2:2535,3:2615,4:2625,6:2410,7:2295,8:2490,9:2450,10:2580,
    16:2580,18:2455,20:2261,32:2421,33:2195,38:2130,45:1850,46:1982,47:2187,
    48:2233,49:2233,57:2495,58:2185,59:2355,60:2240,61:2150,62:2025,
    64:1934,65:2110,67:2440,73:2010,74:1990,75:2048,76:2410,77:2027,
    78:1974,79:2225,80:1960,81:2415,82:1929,83:2116,88:2130,89:1936,
    90:1919,91:2020,94:2007,95:1797,96:1863,97:2000,99:1810,100:2016
}
# Reported in SS 58 pp 4-9 (ordered by round), SS 70 pp 9-17 and SS 71/72.
series = [
    (1995,'Bad Godesberg','Fritz 3',2357,'DLLWDDDDWDD',
     [11600039,4617347,4601459,4101731,4602854,4612396,4600215,4100484,
      4601289,4610717,12800040]),
    (1997,'Ottawa','HIARCS 6',2544,'WDWDLW',[2600102]*6),
    (1997,'Efimov','MChess Pro 6',2517,'LDDDWW',[806404]*6),
    (1996,'Philadelphia','Deep Blue',None,'WLDDLL',[4100018]*6)
]


def refresh():
    import requests
    from bs4 import BeautifulSoup
    def get(url):
        req = requests.get(url, timeout=35)
        req.raise_for_status()
        return req.content
    urls = [E.format(y) for y in (1995,1996,1997)] + [T.format(y-1874,y) for y in ids]
    with ThreadPoolExecutor(max_workers=5) as pool:
        pages = dict(zip(urls,pool.map(get,urls)))
    fide = {}
    for y in (1995,1996,1997):
        for line in pages[E.format(y)].decode('latin-1').splitlines():
            text = ' '.join(re.sub('<[^>]+>', '',line).split())
            m = re.match(r'\S+ (\d+) (.+?) [A-Z]{3} (\d{4})\b', text)
            if m:
                i,name,elo = m.groups()
                fide[y,int(i)] = (name,int(elo))
    rows = []
    def add(y,event,rank,engine,rd,color,outcome,opp,name,fid,event_rating):
        fn,elo = fide[y,fid] if fid else ('','')
        rows.append([y,event,rank,engine,rd,color,outcome,opp,name,fid,fn,elo,event_rating])
    for y,e,n,_,results,players in series:
        assert len(results)==len(players)
        for rd,(s,fid) in enumerate(zip(results,players),1):
            add(y,e,'',n,rd,'',s,'','',fid,'')
    for y in ids:
        cells = {}
        for tr in BeautifulSoup(pages[T.format(y-1874,y)],'html.parser').select('tr')[1:101]:
            parts = tr.get_text(' ',strip=True).split()
            cells[int(parts[0])] = (' '.join(parts[1:-10]),parts[-10:-4])
        assert len(cells)==100
        humans = set(event96) if y==1996 else {i for i,(n,_) in cells.items() if not n.isupper()}
        assert len(humans)==50 and ids[y].keys() <= humans
        for rank,(n,games) in cells.items():
            if rank in humans:
                continue
            for rd,g in enumerate(games,1):
                who,c,s = re.fullmatch(r'(\d+)([bw])([10=])',g).groups()
                who = int(who)
                assert who in humans
                opp,reverse = cells[who]
                assert reverse[rd-1] == f'{rank}' + ('b' if c=='w' else 'w') + {'1':'0','0':'1','=':'='}[s]
                add(y,'AEGON',rank,n,rd,c,{'1':'W','0':'L','=':'D'}[s],who,
                    opp, ids[y].get(who,''), event96[who] if y==1996 else '')
    with OUT.open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow('year event rank machine round machine_color result opponent_rank event_name fide_id list_name january_fide ss64_event_elo'.split())
        w.writerows(rows)


def estimate(rows,field='january_fide',offsets=None):
    data=[(int(g[field])-(offsets[g['machine']] if offsets else 0),g['result']) for g in rows if g[field]]
    if not data:
        return '-'
    opp,res=zip(*data)
    n=len(res)
    score=res.count('W')+res.count('D')/2
    if score in (0,n):
        return f'{score}/{n} (unbounded)'
    lo,hi=-5000,5000
    for _ in range(60):
        perf=(lo+hi)/2
        p=[1/(1+10**((o-perf)/400)) for o in opp]
        if sum(p)<score:
            lo=perf
        else:
            hi=perf
    se=400/log(10)/sqrt(sum(a*(1-a) for a in p))
    return ('-'.join(str(res.count(s)) for s in 'WDL')+
            f' {score}/{n}, mean {sum(opp)/n:.1f}, fit {perf:.1f}, SE {se:.1f}')


if __name__=='__main__':
    if '--refresh' in sys.argv:
        refresh()
    with OUT.open() as f:
        data=list(csv.DictReader(f))
    ssdf={n:v for _,_,n,v,_,_ in series if v}
    for _,e,n,_,_,_ in series:
        sub=[g for g in data if g['event']==e]
        print(n,estimate(sub),[g['january_fide'] for g in sub])
    for count in [2,3]:
        print('Illustrative common offset',count,estimate([g for g in data if g['machine'] in list(ssdf)[:count]],offsets=ssdf))
    for y,ranks in [(1996,[5,12,13,15,17,19,21,23,24,25,26,28,29,52,71]),
                    (1997,[4,5,9,12,19,26,31,34,35,44,52,58,72])]:
        games=[g for g in data if g['event']=='AEGON' and int(g['year'])==y]
        assert len(games)==300
        for rank in [0]+ranks:
            sub=[g for g in games if not rank or int(g['rank'])==rank]
            print(y,rank,sub[0]['machine'] if rank else 'ALL', ''.join(g['result'] for g in sub) if rank else sum({'W':1,'D':0.5,'L':0}[g['result']] for g in sub),
                  estimate(sub,'ss64_event_elo'),estimate(sub))
        # Predefined label-based sensitivity: commercial named PC builds only;
        # machines differed from Swedish hardware, no clock or speed correction.
        anchors=({13:2411,26:2394,28:2416} if y==1996 else
                 {9:2387,12:2379,26:2544,31:2517,35:2336,44:2501})
        sel=[g for g in games if int(g['rank']) in anchors]
        print('PC group:',estimate(sel),estimate(sel,'ss64_event_elo'))
        print('Uncorrected offset:',estimate(sel,offsets={g['machine']:anchors[int(g['rank'])] for g in sel}))
