from pathlib import Path
import urllib.request,concurrent.futures,re,json,datetime
ROOT=Path(__file__).resolve().parents[1]
months={'正':1,'一':1,'二':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9,'十':10,'十一':11,'十二':12}
digits='一二三四五六七八九'
days={'初'+d:i+1 for i,d in enumerate(digits)}
days.update({'初十':10,'十':10,'二十':20,'廿':20,'三十':30})
days.update({'十'+d:11+i for i,d in enumerate(digits)})
days.update({'廿'+d:21+i for i,d in enumerate(digits)})

def fetch(year):
    url=f'https://www.hko.gov.hk/tc/gts/time/calendar/text/files/T{year}c.txt'
    data=urllib.request.urlopen(url,timeout=20).read().decode('utf-8-sig')
    facts=[];month=None;leap=0
    for y,m,d,label in re.findall(r'(\d{4})年(\d{1,2})月(\d{1,2})日\s+(\S+)',data):
        if label.endswith('月'):
            leap=int(label.startswith('閏') or label.startswith('闰'));month=months[label.replace('閏','').replace('闰','')[:-1]];day=1
        else:day=days[label]
        if month is not None:facts.append([f'{int(y):04}-{int(m):02}-{int(d):02}',month,day,leap])
    assert len(facts)>320,(year,len(facts))
    return {'url':url,'dates':facts}

with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:references=list(pool.map(fetch,[2025,2026,2028,2033]))
(ROOT/'upstream/calendar/hko-reference-dates.json').write_text(json.dumps({'source':'Hong Kong Observatory Gregorian-Lunar calendar conversion tables; date facts only','columns':['gregorianDate','lunarMonth','lunarDay','isLeapMonth'],'references':references},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('HKO independent date facts',sum(len(r['dates']) for r in references))
