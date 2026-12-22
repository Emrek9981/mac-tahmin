"""GitHub Actions: football data only. API keys are read from environment, never published."""
import csv, datetime as dt, io, json, os, pathlib, re, time, unicodedata, urllib.request, urllib.parse
ROOT = pathlib.Path(__file__).resolve().parent
UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
STAMP = NOW.isoformat()
TODAY = NOW.date()
SEASON = TODAY.year if TODAY.month >= 7 else TODAY.year - 1
LIGLER = {
 "E0": ("İngiltere Premier Lig","England","Premier League",39), "E1": ("İngiltere Championship","England","Championship",40), "E2": ("İngiltere League One","England","League One",41), "E3": ("İngiltere League Two","England","League Two",42),
 "SC0": ("İskoçya Premiership","Scotland","Premiership",179), "D1": ("Almanya Bundesliga","Germany","Bundesliga",78), "D2": ("Almanya 2. Bundesliga","Germany","2. Bundesliga",79), "I1": ("İtalya Serie A","Italy","Serie A",135), "I2": ("İtalya Serie B","Italy","Serie B",136),
 "SP1": ("İspanya La Liga","Spain","La Liga",140), "SP2": ("İspanya Segunda","Spain","Segunda División",141), "F1": ("Fransa Ligue 1","France","Ligue 1",61), "F2": ("Fransa Ligue 2","France","Ligue 2",62),
 "N1": ("Hollanda Eredivisie","Netherlands","Eredivisie",88), "B1": ("Belçika Pro League","Belgium","Pro League",144), "P1": ("Portekiz Primeira Liga","Portugal","Liga NOS",94), "T1": ("Türkiye Süper Lig","Turkey","Süper Lig",203), "G1": ("Yunanistan Süper Lig","Greece","Super League",197),
}
def norm(s):
    return re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKD',str(s)).encode('ascii','ignore').decode().lower())
def get(url, params=None, headers=None):
    if params: url += '?' + urllib.parse.urlencode(params)
    request=urllib.request.Request(url, headers={'User-Agent':'Mozilla/5.0 FootballAnalysis/2.0', **(headers or {})})
    # Avoid including request URLs in errors: some URLs carry API secrets.
    try:
        with urllib.request.urlopen(request, timeout=30) as response: return response.read()
    except Exception as e: raise RuntimeError(type(e).__name__) from None
def read_json(path):
    try: return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError): return {}
def write_json(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf-8')
    tmp.replace(path)
def number(v,limit=50,integer=False):
    try:
        n=float(v)
        if not 0<=n<=limit or (integer and not n.is_integer()): return None
        return int(n) if integer else n
    except (TypeError,ValueError,OverflowError): return None
def parse_date(v):
    for f in ('%d/%m/%Y','%d/%m/%y'):
        try:return dt.datetime.strptime(v,f).date()
        except (ValueError,TypeError):pass
    return None
def legacy_clean(entry):
    return {**entry,'m':[list(r[:7])+[None]*max(0,7-len(r)) for r in entry.get('m',[]) if isinstance(r,list) and len(r)>=5]}
def download_base():
    old=read_json(ROOT/'data.json'); leagues={}
    for code,(name,*_) in LIGLER.items():
        old_l=legacy_clean(old.get('leagues',{}).get(code,{}))
        rows={}; details={}; successes=0; current_ok=False
        for year in (SEASON-2,SEASON-1,SEASON):
            season=f'{year%100:02d}{(year+1)%100:02d}'
            try:
                raw=get(f'https://www.football-data.co.uk/mmz4281/{season}/{code}.csv').decode('utf-8-sig','replace')
                reader=csv.DictReader(io.StringIO(raw))
                if not {'Date','HomeTeam','AwayTeam','FTHG','FTAG'}<=set(reader.fieldnames or []): raise ValueError('schema')
                parsed=0
                for r in reader:
                    day=parse_date(r.get('Date')); h=(r.get('HomeTeam') or '').strip(); a=(r.get('AwayTeam') or '').strip()
                    hg=number(r.get('FTHG'),30,True); ag=number(r.get('FTAG'),30,True)
                    if day is None or day>TODAY or not h or not a or h==a or hg is None or ag is None: continue
                    k=(day.isoformat(),h,a); rows[k]=[*k,hg,ag,number(r.get('HST'),50,True),number(r.get('AST'),50,True)]
                    ht,at=number(r.get('HTHG'),30,True),number(r.get('HTAG'),30,True)
                    if ht is not None and at is not None and ht<=hg and at<=ag: details[k]=[*k,hg,ag,ht,at]
                    parsed+=1
                successes+=1
                if year==SEASON: current_ok=parsed>0
            except Exception as e: print(code,season,'güncelleme başarısız:',type(e).__name__)
        # Retain historical records when a season request fails, but never declare a failed current season fresh.
        if current_ok:
            base={tuple(r[:3]):r for r in old_l.get('m',[])}
            base.update(rows)
            hist={tuple(r[:3]):r for r in old_l.get('details',[])}
            hist.update(details)
            # Guard against feed regression.
            newest=max(r[0] for r in rows.values())
            if old_l.get('m') and newest < max(r[0] for r in old_l['m']): current_ok=False
            else:
                leagues[code]={'name':name,'updated':STAMP,'status':'ok','m':sorted(base.values()),'details':sorted(hist.values())}
        if not current_ok and old_l.get('m'):
            leagues[code]={**old_l,'name':name,'updated':old_l.get('updated',old.get('updated')),'status':'stale'}
        print(code,'maç:',len(leagues.get(code,{}).get('m',[])))
    if not leagues: raise RuntimeError('Hiç geçerli lig bulunamadı; eski dosyaya dokunulmadı.')
    write_json(ROOT/'data.json',{'updated':STAMP,'source':'Football-Data.co.uk','leagues':leagues})
def fs_request(endpoint,key,**params):
    j=json.loads(get('https://api.football-data-api.com/'+endpoint,{'key':key,**params}))
    if j.get('success') is not True or not isinstance(j.get('data'),list): raise ValueError('FootyStats response')
    return j['data']
def year_start(s):
    k=re.findall(r'20\d{2}',str(s))
    return int(k[0]) if k else None
def choose_fs_league(catalog,country,league):
    country_alias={'turkey':{'turkey','turkiye'},'scotland':{'scotland'},'greece':{'greece'}}
    league_alias={'liganos':{'liganos','primeiraliga','ligaportugal','ligaportugalbetclic'},'proleague':{'proleague','firstdivisiona','jupilerproleague'},'segundadivision':{'segundadivision','segundadivisionlaliga2','laliga2','laligasmartbank','laligahypermotion'},'superleague':{'superleague','superleague1'},'premiership':{'premiership','scottishpremiership'}}
    cn=country_alias.get(norm(country),{norm(country)}); ln=league_alias.get(norm(league),{norm(league)})
    candidates=[x for x in catalog if norm(x.get('country')) in cn and (norm(x.get('league_name')) in ln or norm(x.get('name')) in {c+l for c in cn for l in ln})]
    return candidates[0] if len(candidates)==1 else None
def get_fs_matches(key,sid):
    result=[]; seen=set()
    for page in range(1,8):
        records=fs_request('league-matches',key,season_id=sid,max_per_page=1000,page=page)
        if not records:break
        for r in records:
            mid=r.get('id')
            if mid is None or mid in seen: continue
            seen.add(mid);result.append(r)
        if len(records)<1000:break
    return result
def fs_data(key):
    catalog=fs_request('league-list',key,chosen_leagues_only='true')
    out={}
    for code,(_,country,league,_) in LIGLER.items():
        try:
            entry=choose_fs_league(catalog,country,league)
            if not entry: continue
            seasons=[s for s in entry.get('season',[]) if year_start(s.get('year')) in (SEASON-1,SEASON)]
            if not any(year_start(s.get('year'))==SEASON for s in seasons):continue
            matches=[]; fixtures=[]; seen=set()
            for season in seasons:
                for r in get_fs_matches(key,season['id']):
                    mid=r.get('id'); h=r.get('home_name'); a=r.get('away_name')
                    if mid in seen or not h or not a or h==a or r.get('no_home_away')==1:continue
                    seen.add(mid)
                    try: date=dt.datetime.fromtimestamp(int(r['date_unix']),UTC)
                    except (KeyError,ValueError,TypeError,OverflowError):continue
                    d=date.isoformat()
                    if r.get('status')=='incomplete' and NOW<date<NOW+dt.timedelta(days=30):fixtures.append({'date':d,'home':h,'away':a,'id':mid,'source':'FootyStats'})
                    if r.get('status')!='complete' or date>=NOW:continue
                    hg,ag=number(r.get('homeGoalCount'),30,True),number(r.get('awayGoalCount'),30,True)
                    if hg is None or ag is None:continue
                    record={'date':d,'home':h,'away':a,'hg':hg,'ag':ag,'id':mid,'home_id':r.get('homeID'),'away_id':r.get('awayID')}
                    for k,v,limit in [('sh','team_a_shotsOnTarget',50),('sa','team_b_shotsOnTarget',50),('xh','team_a_xg',20),('xa','team_b_xg',20),('hth','ht_goals_team_a',30),('hta','ht_goals_team_b',30),('ph','team_a_possession',100),('pa','team_b_possession',100)]:record[k]=number(r.get(v),limit)
                    # Two zero xG values are ambiguous; refuse rather than fill in.
                    if record['xh']==0 and record['xa']==0:record['xh']=record['xa']=None
                    if record['ph']==0 and record['pa']==0:record['ph']=record['pa']=None
                    matches.append(record)
            if len(matches)>=100:out[code]={'source':'FootyStats','updated':STAMP,'matches':matches,'fixtures':fixtures}
            print('FootyStats',code,len(matches),'maç')
        except Exception as e:print('FootyStats',code,'alınamadı',type(e).__name__)
    return out
def af_request(endpoint,key,**params):
    j=json.loads(get('https://v3.football.api-sports.io/'+endpoint,params,{'x-apisports-key':key}))
    if j.get('errors') or not isinstance(j.get('response'),list):raise ValueError('API-Football response')
    return j['response']
def af_data(key):
    out=[]
    for code,(_,_,_,league_id) in LIGLER.items():
        try:
            fixtures=af_request('fixtures',key,league=league_id,season=SEASON,**{'from':str(TODAY),'to':str(TODAY+dt.timedelta(days=2))})
        except Exception as e:
            print('API-Football',code,'fikstür alınamadı',type(e).__name__);continue
        for r in fixtures:
            try:
                f=r['fixture']; fid=f['id']; status=f['status']['short']; kickoff=dt.datetime.fromisoformat(f['date'])
                if status!='NS' or not NOW<kickoff:continue
                m={'league':code,'date':kickoff.isoformat(),'home':r['teams']['home']['name'],'away':r['teams']['away']['name'],'id':fid,'source':'API-Football','injuries_state':'sakatlık kapsamı doğrulanmadı'}
                try:
                    rows=af_request('injuries',key,fixture=fid)
                    m['injuries']=[{'team':x['team']['name'],'player':x['player']['name'],'reason':str(x['player'].get('type',''))+' / '+str(x['player'].get('reason',''))} for x in rows if x.get('team',{}).get('id') in (r['teams']['home']['id'],r['teams']['away']['id'])]
                    m['injuries_state']='Kayıt mevcut' if m['injuries'] else 'Sakatlık kaydı dönmedi (eksik yok anlamına gelmez)'
                except Exception:pass
                if kickoff-NOW<dt.timedelta(minutes=100):
                    try:
                        m['lineups']=[{'team':x['team']['name'],'formation':x.get('formation'),'players':[p['player']['name'] for p in x.get('startXI',[])]} for x in af_request('fixtures/lineups',key,fixture=fid) if len(x.get('startXI',[]))==11 and x.get('team',{}).get('id') in (r['teams']['home']['id'],r['teams']['away']['id'])]
                    except Exception:pass
                out.append(m)
            except (KeyError,ValueError,TypeError):continue
    return out
def update_advanced():
    result={'updated':STAMP,'leagues':{},'fixtures':[],'status':{'footystats':'API anahtarı yok','api_football':'API anahtarı yok'}}
    key=os.environ.get('FOOTYSTATS_KEY','').strip()
    if key:
        try:
            result['leagues']=fs_data(key)
            result['status']['footystats']=f'{len(result["leagues"])} lig verisi alındı; kapsam değişebilir'
        except Exception as e:result['status']['footystats']='Bağlantı başarısız: '+type(e).__name__
    key=os.environ.get('APIFOOTBALL_KEY','').strip()
    if key:
        try:
            result['fixtures']=af_data(key);result['fixtures_updated']=STAMP
            result['status']['api_football']=f'{len(result["fixtures"])} gelecek fikstür kaydı alındı; kapsam değişebilir'
        except Exception as e:result['status']['api_football']='Bağlantı başarısız: '+type(e).__name__
    write_json(ROOT/'advanced.json',result)
if __name__=='__main__':
    download_base()
    update_advanced()
