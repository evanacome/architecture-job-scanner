"""Architecture board scanner. Run with Python 3.10+ on Windows. No accounts or API keys."""
import argparse, concurrent.futures, datetime as dt, hashlib, html, json, math, os
import pathlib, re, sys, time, threading, urllib.error, urllib.parse, urllib.request
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent
WORK = OUT.parent / "work" / "scanner-state"
BOARD = OUT / "Architecture Job Scanner.html"
FLOOR, TARGET = 50000, 60000
TODAY = dt.date.today().isoformat()
DAY = dt.datetime.now().astimezone().isoformat(timespec="seconds")
FX_URL = 'https://api.frankfurter.dev/v1/latest?base=USD&symbols=JPY,KRW,CNY,HKD'
US = 'United States'
CN = 'China + Hong Kong'
LOCATIONS = {
    CN: 'Shanghai|Hong Kong|Beijing|Shenzhen|Guangzhou|Chengdu|Hangzhou|Wuhan|Chongqing|Nanjing|Tianjin|Zhuhai|Suzhou|Xiamen|China|Kowloon|Macau',
    'Seoul': 'Seoul',
    'Japan': 'Tokyo|Osaka|Kyoto|Japan|Yokohama|Fukuoka|Nagoya|Sapporo|Kobe|Hiroshima|Takamatsu',
    US: r'New York|Brooklyn|Manhattan|Chicago|San Francisco|Los Angeles|Washington(?: D\.?C\.?)?|Boston|Cambridge, MA|Seattle|Atlanta|Austin|Houston|Dallas|San Diego|Miami|Philadelphia|Charlotte|Denver|Minneapolis|Detroit|Portland|Phoenix|Newark|Arlington|Baltimore|San Jose|St\. Louis|Orlando|Raleigh|Nashville|San Antonio|Richmond|Oakland|Salt Lake City|Kansas City|Pittsburgh|Columbus|Las Vegas|Cleveland|Fort Worth|Tampa|Honolulu|Sacramento|Irvine|Santa Monica|Indianapolis|Pasadena|New Orleans|Cincinnati|Milwaukee|San Mateo|Bellevue|DC, USA|Queens|White Plains|King of Prussia'
}
def region(city):
    for market,names in LOCATIONS.items():
        if re.search(r'\b(?:'+names+r')\b',city,re.I): return market
    return ''

def clean(t):
    t = re.sub(r'(?is)<!--.*?-->|<(style|script|svg|noscript)\b.*?</\1>',' ', t or '')
    return ' '.join(html.unescape(re.sub(r'<[^>]*>', ' ', t)).split())
def textfile(path):
    return path.read_text(encoding="utf-8-sig")
def jread(path, default=None):
    if not path.exists(): return default
    return json.loads(textfile(path))
def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name+'.tmp')
    tmp.write_text(value if isinstance(value,str) else json.dumps(value,ensure_ascii=False,indent=2), encoding='utf-8')
    os.replace(tmp,path)
def digest(raw):
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]
# Multiple employers share a Workday host cluster. Space out their requests,
# including retries, so one board's internship list cannot exhaust the shared limit.
_wd_lock=threading.Lock()
_wd_next={}
def pace_workday(url,detail):
    match=re.match(r'https://[^./]+\.(wd\d+)\.myworkdayjobs\.com/',url)
    if not match:return
    cluster=match[1]
    with _wd_lock:
        now=time.monotonic()
        start=max(now,_wd_next.get(cluster,now))
        _wd_next[cluster]=start+(6.3 if detail else 1.1)
    time.sleep(start-now)

def get(url, body=None, detail=False):
    """Public HTTPS job pages only. Keep job descriptions locally for a few hours."""
    if not url.startswith('https://'): raise ValueError('HTTPS link required')
    key = digest(url + (json.dumps(body,sort_keys=True) if body else ''))
    cache = WORK/'cache'/(key+'.txt')
    if cache.exists() and (OFFLINE or (not FRESH and time.time()-cache.stat().st_mtime < (4*3600 if detail else 600))):
        return textfile(cache)
    if OFFLINE: raise ValueError("No cached copy")
    heads = {'User-Agent':'Mozilla/5.0 (compatible; ArchitectureJobReader/1.0; public vacancies)','Accept-Language':'en-US,en;q=0.8'}
    if body:
        host='/'.join(url.split('/')[:3])
        heads.update({'Content-Type':'application/json','Accept':'application/json','Origin':host,'Referer':host+'/'})
    request=urllib.request.Request(url,data=json.dumps(body).encode() if body else None,headers=heads)
    for attempt in range(3):
        pace_workday(url,detail)
        try:
            with urllib.request.urlopen(request,timeout=18) as resp:
                content=resp.read(14000000).decode('utf-8',errors='replace')
            if not content.strip(): raise ValueError('No content')
            write(cache,content)
            return content
        except urllib.error.HTTPError as e:
            if e.code not in (429,500,502,503,504) or attempt>=2: raise
            retry=e.headers.get('Retry-After','')
            if retry and not retry.isdigit():raise
            wait=int(retry or '0')
            if wait > 60: raise
            time.sleep(max(10*(attempt+1),wait))
        except (TimeoutError,urllib.error.URLError):
            if attempt: raise
            time.sleep(2)
def getjs(url,body=None,detail=False):
    return json.loads(get(url,body,detail))
def fx():
    try:
        data=getjs(FX_URL)
        assert data['base']=='USD' and all(float(data['rates'][s])>0 for s in ('HKD','JPY','CNY','KRW'))
        assert 0 <= (dt.date.today()-dt.date.fromisoformat(data['date'])).days <= 7
        return data
    except Exception:
        return {'date':'unavailable','rates':{}}

def tags(s):
    return [a for a,b in [('Grasshopper',r'Grasshopper'),('Rhino',r'\brhino(?:ceros)?\b'),('Revit',r'\brevit\b'),
        ('Dynamo',r'\bdynamo\b'),('Python',r'\bpython\b'),('C#',r'\bc#'),('GIS',r'\bq?gis\b|geospatial'),
        ('AI',r'artificial intelligence|\bAI\b|LLM'),('BIM',r'\bBIM\b'),('Parametric',r'parametric'),('D5',r'\bD5\b'),
        ('Adobe',r'Adobe|InDesign|Illustrator|Photoshop'),('AutoCAD','AutoCAD'),('Physical models','physical model'),
        ('Simulation','simulation|ClimateStudio|Ladybug')] if re.search(b,s,re.I)]
def focus(title,s):
    if re.search(r'computational|computation\b|design technolo|parametric design|digital practice|digital twin|design automation',title,re.I):return 'Computation'
    if re.search(r'grasshopper|dynamo|parametric|computational design|\bpython\b',s,re.I):return 'Uses computation'
    if re.search(r'\bBIM\b|building information model',title,re.I):return 'BIM'
    return 'Architecture'
def datein(t):
    try: return dt.datetime.strptime(t,'%B %d, %Y').date().isoformat()
    except ValueError: return ''
def cutoff(s,last=''):
    m=re.search(r'(?i)(?:application deadline(?: is)?|apply by|deadline)\s*[:\-]?\s*([A-Za-z]+ \d{1,2}, 20\d\d)',s)
    dates=[x for x in [datein(m[1]) if m else '',(last or '')[:10]] if x]
    return min(dates) if dates else ''
def usd(n):
    return '$'+format(n,',.0f' if float(n).is_integer() else ',.2f')
def estimate(a,b):
    return usd(a)+(('–'+usd(b)) if b!=a else '')
def payfrom(s,intern,area):
    """Recognize posted US ranges. Never infer a salary from benefits or a single maximum."""
    if intern and re.search(r'\bunpaid\b|without remuneration|no stipend|not a paid internship',s,re.I):
        return {'unpaid':True,'label':'Unpaid'}
    if area==US:
        patterns=[
          r'[$]([\d,]+(?:\.\d+)?)([kK]?)(?:/?per hour|\s*/hr)?\s*(?:to|[-–—])\s*[$]?([\d,]+(?:\.\d+)?)([kK]?)',
          r'[$]([\d,]+(?:\.\d+)?)([kK]?)\s*(?:per hour|hourly|/hr|annually|per year)']
        for pat in patterns:
            for m in re.finditer(pat,s,re.I):
                before=s[max(0,m.start()-105):m.start()]
                window=s[max(0,m.start()-40):m.end()+55]
                if re.search(r'(?:tuition|medical|reimburse|sabbatical|bonus of|travel|up to|maximum of)\s*$',before,re.I):continue
                a=float(m[1].replace(',',''))
                b=float(m[3].replace(',','')) if len(m.groups())>=4 else a
                if m[2] or (len(m.groups())>=4 and m[4]):a,b=a*1000,b*1000
                if a>b: continue
                if intern and 0<a<300 and re.search(r'hour|/hr',window,re.I):
                    return {'lo':a,'hi':b,'label':estimate(a,b)+'/hr','unit':'hour','paid':True}
                if not (10000<=a<=b<=350000):continue
                if not re.search('salary|pay range|compensation|rate for|hiring range|pay for|ranges from|annually|annual|per year|yearly|base pay',before+' '+window,re.I):continue
                if intern: return {'label':estimate(a,b)+' posted range','paid':True,'unit':'unspecified'}
                if re.search(r'per month|/month|monthly|total compensation',before[-42:]+window,re.I):continue
                return {'lo':a,'hi':b,'label':estimate(a,b)+'/yr','unit':'year','currency':'USD','base':a}
    if intern and re.search(r'\bpaid (?:position|internship|placement|intern)|competitive hourly rate|internship allowance|stipend of',s,re.I):
        return {'label':'Paid · rate undisclosed','paid':True}
    return {'label':'Pay undisclosed'}
def localpay(currency,amount,unit,high=None):
    label=f'{currency} {amount:,.0f}'+(f'–{high:,.0f}' if high else '')+'/'+unit
    factor=FX['rates'].get(currency,1 if currency=='USD' else None)
    yearly=amount*{'mo':12,'yr':1}.get(unit,0)
    out={'label':label,'currency':currency,'unit':unit,'lo':amount,'hi':high or amount,'paid':amount>0}
    if yearly and factor:
        out['base']=yearly/factor
        out['usd']=f"≈ {usd(round(out['base']))}/yr at {FX['date']} rates"
    return out
PLACEMENT = re.compile(r'\b(?:interns?|internships?|trainee|co[- ]?op|student placement|apprenticeship)\b',re.I)

def conversion(s):
    """Require prospective offer or conversion language tied to this internship."""
    for sentence in re.split(r'(?<=[.!?])\s+|[\r\n]+',s):
        if not re.search(r'\bintern(?:s|ship|ships)?\b',sentence,re.I):continue
        if re.search(r'\b(?:no|not|never|past|former|previous|previously|historically|cannot|without|doesn.t|alumni|received|accepted|converted|have been|unpaid)\b',sentence,re.I):continue
        if re.search(r'\b(?:interns? (?:may|will|can|are eligible to|are invited to) (?:be (?:considered|evaluated) for |receive |earn |be offered |secure |be eligible for |be extended |be invited to interview for )|internship (?:can|may|will|is designed to) (?:lead to|convert to|result in) |(?:upon|after) (?:successful )?completion of (?:the |this )?internship.{0,50}(?:offer(?:ed)?|receive|be considered for) )(?:(?:an?|permanent|post[- ]graduation|regular|paid|return|conditional|future) ){0,4}full[- ]time (?:job|position|offer|employment|role|return offer)(?! (?:intern|during|over))\b',sentence,re.I):
            if re.search(r'full[- ]time (?:job|position|offer|employment|role) (?:as an? intern|for (?:the )?summer|during|throughout)',sentence,re.I):continue
            return 'Employer describes a possible full-time offer or formal consideration. Check the posting for conditions. Conversion is not guaranteed.'
    return ''

def age_days(posted,day=TODAY):
    try:
        age=(dt.date.fromisoformat(day)-dt.date.fromisoformat(posted)).days
        return age if age>=0 else None
    except (ValueError,TypeError):return None

def recent(j):
    age=age_days(j.get('posted'))
    return j['group'] in ('full','verify') and age is not None and age<=30

def hiring_evidence(title,s):
    """Treat an explicit request for speculative résumés differently from a vacancy."""
    if (re.search(r'\b(?:talent (?:pool|network|community)|expression of interest|general application|future opportunities|speculative application|evergreen|resume bank)\b',title,re.I)
        or re.search(r'\b(?:no (?:current|immediate) (?:need|openings?|vacanc(?:y|ies))|not (?:an? )?(?:active|current|immediate) (?:opening|vacancy|position)|not (?:currently|actively) (?:hiring|recruiting|interviewing)|solely for future (?:needs|openings))\b',s,re.I)):
        return {'exclusion':'Talent pool or no current hiring need stated'}
    if re.search(r'\b(?:we are|we.re|team is|office is) (?:actively |currently |now )?interviewing (?:applicants|candidates|for this (?:role|position))\b',s,re.I):
        return {'signal':'The posting says interviews are underway.'}
    if re.search(r'\b(?:we are|we.re|team is|office is) (?:actively |currently |now )?reviewing applications\b|\bapplications are (?:currently |now )?being reviewed\b',s,re.I):
        return {'signal':'The posting says application review is underway.'}
    if re.search(r'\b(?:we are|we.re|team is|office is) hiring immediately\b|\b(?:have|has) an immediate opening for\b',s,re.I):
        return {'signal':'The employer describes an immediate opening. Check the start date.'}
    return {}

def assess(item):
    p=item['pay']
    if item['kind']=='Internship':
        if (not item.get('conversion') or not item['summer'] or not p.get('paid')
            or item.get('timingIssue') or p.get('unpaid') or item.get('exclusion')):
            return 'filtered'
    if item.get('exclusion'): return 'excluded'
    if item['deadline'] and item['deadline']<TODAY: return 'expired'
    if item.get('stale'):return 'stale'
    if p.get('unpaid'):
        item['exclusion']='Unpaid placement'
        return 'excluded'
    low=p.get('base')
    if item['kind']=='Full time' and low is not None and low<FLOOR:
        if p.get('hi',0)>p.get('lo',0) and p['hi']/p['lo']*low>=FLOOR:return 'verify'
        item['exclusion']='Published base below $50,000'
        return 'excluded'
    if item['kind']=='Internship':return 'conversion'
    if item['area']!=US and (item['visa']!='Visa support stated' or not item['lang'].startswith('English required')):return 'verify'
    if item.get('review'):return 'verify'
    return 'full' if low is not None and low>=FLOOR and item.get('fulltime',True) else 'verify'
def make(firm,city,title,url,s,**kw):
    area=kw.get('area') or region(city)
    intern=kw.get('kind')=='Internship' or bool(PLACEMENT.search(title))
    comp=focus(title,s)
    chosen=kw.get('track',comp)
    summer=bool(re.search('summer (?:of )?2027|June [0-9]+, 2027 until|July [0-9]+, 2027 until',title+' '+s,re.I))
    date='Summer 2027' if summer else ('Confirm summer dates' if intern else 'Confirm start after graduation')
    span=re.search(r'run from (\w+ \d+, 2027) until (\w+ \d+, 2027)',s)
    if span: date=span[1].split(',')[0]+' – '+span[2]
    base = dict(firm=firm,city=city,title=title,url=url,kind='Internship' if intern else 'Full time',
        area=area,track=chosen,skills=tags(title+' '+s),pay=payfrom(s,intern,area),term=date,summer=summer,
        visa='US · confirm eligibility' if area==US else 'Sponsorship unconfirmed',
        lang='US posting' if area==US else 'Confirm English is sufficient',deadline=cutoff(s),
        posted='',rank=45,check='',fit='',id=digest(url),issue='',source=firm,seen=TODAY)
    base.update(kw)
    base.update(hiring_evidence(title,s))
    if intern:
        base['kind']='Internship'
        base['conversion']=conversion(s)
    elif re.search(r'\b(?:part[- ]time|freelanc(?:er|e)|volunteer)\b',title,re.I):
        base['exclusion']='Outside full-time search'
    elif re.search(r'\b(?:3|three)(?:\+| or more)? years? (?:of )?(?:job-related |related |relevant |professional |architectural )?experience',re.sub(r'(\d+)\s*(?:to|–|—|-)\s*\d+\+?\s+years',r'\1 years',s,flags=re.I),re.I):
        base['review']=True
        if not base.get('issue'):base['issue']='3+ years of experience'+(' and base pay' if not base['pay'].get('base') else '')
    if not intern and base.get('fulltime') is False:base['kind']='Check contract'
    if not intern and re.search(r'\b(?:unpaid position|unpaid role|unpaid work)\b',s,re.I):
        base['exclusion']='Unpaid position'
    if not base.get('fit'):
        if chosen=='Computation':
            base['fit']='Show a design question, the inputs you controlled and the result. Use a sightline study and identify your own contribution.'
        elif 'City Design' in title or 'Urban' in title:
            base['fit']='Use a transit design study to explain how paths, transfers and public space fit together at the concourse and street.'
        elif 'Revit' in base['skills'] or chosen=='BIM':
            base['fit']='Pair a Revit sheet with a station plan. Explain what you documented and how you coordinated changes.'
        else:
            base['fit']='Show a massing comparison and a plan paired with an eye-level view from a project walkthrough. Credit collaborators.'
    if not base.get('check'):
        base['check']='Check the start date, required experience and application materials on the posting.'
    if not base.get('exclusion'):
        exp=re.sub(r'(\d+)\s*(?:to|–|—|-)\s*\d+\s+years',r'\1 years',s,flags=re.I)
        if not intern and re.search(r'(?i)\b(?:[4-9]|1[0-9])\+? years? (?:of )?(?:progressively responsible |relevant |professional |architectural |related |job-related )?experience|(?:minimum|at least|typically) (?:of )?[4-9]\+? years|[4-9] years or above of experience',exp):
            base['exclusion']='At least four years of experience requested'
        if area!=US:
            if re.search(r'currently hold the right to work|must have a valid work visa|only applicants currently holding|must already (?:have|be)|(?:cannot|unable to|will not) (?:offer|provide|arrange|sponsor) (?:visa|employment sponsorship|work permit)|without (?:any )?(?:visa )?sponsorship',s,re.I):
                base['exclusion']='Existing work permission required or sponsorship unavailable'
            if re.search(r'fluent in (?:both )?(?:written and spoken )?(?:mandarin|chinese|english and (?:cantonese|mandarin|chinese)|japanese|korean)|putonghua and english|(?:korean|mandarin|japanese|cantonese) (?:is )?(?:a must|required)|JLPT N[12] required',s,re.I):
                base['exclusion']='Requires a professional language beyond English'
    base['group']=assess(base)
    if not base.get('issue'):
        issues=[]
        if base['area']!=US and base['visa']!='Visa support stated':issues.append('sponsorship')
        if base['area']!=US and ('unconfirmed' in base['lang'] or base['lang'].startswith('Confirm')):issues.append('working language')
        if base['kind']=='Internship' and not base['pay'].get('paid'):issues.append('paid status')
        if base['kind']!='Internship' and (base['pay'].get('base') or 0)<FLOOR:issues.append('base salary')
        if base.get('fulltime') is False:issues.append('contract type')
        if base.get('timingIssue'):issues.append('term length')
        if not base['summer'] and intern:issues.append('dates')
        base['issue']=', '.join(issues)
    if not base['url'].startswith('https://') or not area:raise ValueError('Missing target city or safe link')
    return base

WORKDAY = {
    'SOM': ('som','5','External',''),
    'KPF': ('kpf','5','KPF_Careers',''),
    'HKS': ('hksinc','501','HKSCareers',''),
    'STV': ('stvinc','5','stv','architecture'),
    'Thornton Tomasetti': ('tt','503','ThorntonTomasetti','architectural designer'),
}
def relevant(title):
    if re.search(r'\b(?:engineers?|roadway|plumbing|traffic|marketing|utilities|drainage|brand|graphic)\b',title,re.I):return False
    if re.search(r'\b(?:senior|sr|director|supervisor|associate principal|principal|manager|lead|captain|specialist iii|III|IV|chief|regional|intermediate|licensed|coordinator II|industrial|mechanical|bridge|engineer|plumbing|structural|construction administrator|account|residential interiors|interiors?|landscape|graphic|finance|electrical|communications|marketing|winter|spring|fall 2026|summer 2026|data center|enclosure engineer|project architect|designer II|project designer)\b',title,re.I):return False
    return bool(re.search(r'\b(?:emerging professional|architect(?:ure|ural|s)?|design(?:er|ers)?|computation(?:al)?|environmental performance|parametric|BIM|digital practice|digital fabrication|enclosures?|facade|façade)\b',title,re.I))
def report(name,url,mode='Board'):
    return {'name':name,'url':url,'type':mode,'count':0,'problems':[],'jobs':[]}
def problem(result,err):
    result['problems'].append(str(err)[:115])
def insight(firm,city,title,s,code):
    info={}
    if firm=='SOM':
        if 'Intern' in title:
            info.update(rank=84 if city in ('Chicago','New York') else 79,
                check='Include work samples. Fall 2027 enrollment is required.')
            if 'Architecture' in title:
                info.update(rank=94 if city=='Chicago' else 92 if city=='New York' else 80,
                    fit='Pair a plan with an eye-level view. Follow with a transit design study to show how Rhino geometry becomes legible drawings and circulation decisions.')
            if 'City Design' in title:
                info.update(track='Urban design',rank=82 if city in ('New York','Chicago') else 74,
                    fit='Use a transit design study to explain one transfer from street to platform. Trace alternate paths and connect them to the public spaces along the route.')
            if 'Hong Kong' in city:
                info.update(rank=100 if 'Architecture' in title else 95,
                    check='Fall enrollment and work samples are required. Ask about pay, English as the working language and employer support for the internship visa before preparing a full application.')
            if 'Computational' in title:
                info.update(rank=110,fit='Open with a Grasshopper definition you can explain. Pair it with a parametric sightline study and a strip of frames from a project walkthrough. Show what changed in the design and credit collaborators.',
                    check='Grasshopper knowledge and interest in AI matter here. Scripting is a plus. Work samples and fall 2027 enrollment are required. Submit before the written deadline.')
            if 'Enclosures' in title:
                info.update(rank=87,check='Confirm it can start in summer 2027. The listing asks for enclosure systems knowledge and work samples. Its board end date may arrive before a summer cohort is chosen.',
                    fit='Use a façade detail or model study to explain how a change in geometry affects light, material or assembly.')
        else:
            info.update(rank=99 if city in ('Chicago','Shanghai') else 81,
                check='A completed professional degree is required. Confirm the start date. SOM asks for a single 10–20 page PDF of work samples under 5 MB.' if '10-20' in s else 'Check the professional degree requirement, work samples and an acceptable start date.',
                fit='Use a transit design study to connect complex geometry to plan legibility, then a technical detail to show design development and Revit documentation.')
    if firm=='KPF':
        if code=='JR202600112':
            info.update(rank=98,fit='Use a station catchment or route map. Show a real GIS operation, its source data and a resulting design decision. A rendered plan alone will not demonstrate GIS.',
                check='GIS vector operations and data visualization are required. Python and Git are bonuses. Five days a week in the NYC office. Confirm summer availability.')
        if 'Environmental Performance Intern' in title:
            info['term']='Part time · confirm dates'
            info['check']='Check summer availability. This role calls for an environmental design or building science focus, plus a résumé, portfolio and cover letter.'
            if '8-16 hours' in s:info['term']='8–16 hr/week · 4+ in NYC'
            if 'Computation' in title:
                info.update(rank=99,fit='Connect a Python prototype to a working example you can demonstrate. Include a performance test with inputs, code and results.',
                    check='A stretch unless you can show Rhino and Grasshopper scripting, energy or daylight simulation, Python or C# and hands-on AI workflows. Verify summer dates.')
            elif 'Project Design' in title:
                info.update(rank=80,fit='Show a shading or daylight comparison from your design work if you can supply the underlying simulation. This team asks for Grasshopper and environmental analysis tools.')
            else:info.update(track='Building performance',rank=55,fit='The emphasis is embodied carbon and life-cycle assessment. Include only if you can show material analysis and experience with tools such as One Click LCA.')
        if code=='JR202500005':
            info.update(rank=110,check='Bachelor’s or master’s degree in architecture and 0–2 years of design experience. Five days a week in the New York office. Ask when the team needs a start.',
                fit='Pair your Revit documentation experience with a project walkthrough and a transit design study. Show a move from a Rhino or Grasshopper model to a presentation drawing, with your own role credited.')
        elif 'BIM Production' in title:info.update(rank=52,track='BIM',check='A stretch at 2–4 years. Check whether your Revit production experience meets the requirement and confirm the start date.')
        elif code=='JR202500006':info['exclusion']='Experienced designer track. Prioritize the separate 0–2 year posting.'
    if firm=='HKS' and 'Design Professional I' in title:
        info.update(rank=96,check='This track typically asks for 0–3 years, a professional degree, and skills in Revit, Rhino and Grasshopper. Confirm the start date and the local pay band.')
        if 'Health' in title: info.update(rank=91,fit='Lead with a healthcare design example. Connect visitor movement and sightlines to the plan, then show Revit documentation experience.')
    if firm=='Thornton Tomasetti' and 'security clearance' in s.lower():
        info.update(rank=54,review=True,issue='clearance eligibility and local pay',fit='This is a security design role. Use a transit design study to explain how public circulation, visibility and access interact at thresholds.',
            check='Ability to obtain a US security clearance is required. Confirm eligibility and interest in protective design. Timing is unspecified.')
    if firm=='STV' and 'Intern' in title:
        info.update(rank=76,check='The listing gives a compensation range without a reliable internship pay period. Confirm hourly pay, term and dates. Full-time availability for at least three months is preferred.',
            fit='Build a transportation-focused sample around a transit design study. Follow the path of a passenger and show how the floor plans resolve changes in level.')
    return info

def reuse_check(stamp,token):
    """Spread low-priority rechecks across the week instead of one large burst."""
    age=age_days(stamp)
    if age is None or age>=7:return False
    return age==0 or (dt.date.fromisoformat(TODAY).toordinal()+int(token[:6],16))%7!=0

def wdscan(name,settings,previous=None):
    previous=previous or {}
    prior={j['id']:j for j in previous.get('jobs',[]) if j['firm']==name and j['group']!='stale'}
    screened=next((r.get('screened',{}) for r in previous.get('sources',[]) if r['key']==name),{})
    firm,wd,board,query=settings
    home=f'https://{firm}.wd{wd}.myworkdayjobs.com'
    api=home+'/wday/cxs/'+firm+'/'+board
    r=report(name,home+'/'+board)
    r.update(screened={},reused=0)
    posts={}
    for off in range(0,400,20):
        try:
            page=getjs(api+'/jobs',{'appliedFacets':{},'limit':20,'offset':off,'searchText':query})
            if off==0: total=page['total']
            for p in page['jobPostings']: posts[p['externalPath']]=p
            if not page['jobPostings'] or off+20>=total:break
            if not OFFLINE:time.sleep(.60)
        except Exception as e:
            problem(r,'Page '+str(off//20+1)+' '+str(e))
            break
    if locals().get('total',0)>len(posts):problem(r,f'{len(posts)} of {total} returned')
    if not posts:problem(r,'No board results')
    r['count']=len(posts)
    # Fetch full-time details first. Limit a slow board before it delays other results.
    started=time.monotonic()
    blocked=0
    priority=lambda pair:(bool(PLACEMENT.search(pair[1]['title'])), '30+' in pair[1].get('postedOn',''))
    for path,p in sorted(posts.items(),key=priority):
        if not relevant(p['title']):continue
        if not (region(p['locationsText']) or region(path.replace('-',' ')) or 'locations' in p['locationsText'].lower()):continue
        if name=='STV' and not re.search(r'Intern|Computational|Architectural Designer\b|design technology',p['title'],re.I):continue
        if name=='Thornton Tomasetti' and not re.search('architectural designer|computational design|BIM|façade design',p['title'],re.I):continue
        if name=='SOM' and re.search(r'^(?:Technical Architect|Specifications Specialist|Architect\b|Designer [-, ])',p['title'],re.I):continue
        if name=='HKS' and not re.search('Design Professional I\\b|Intern|digital|technology|computational|architectural designer',p['title'],re.I):continue
        # Always require the role on today's live board. A recent full-time
        # lead must also pass a fresh detail check. Older matches keep their
        # original detail verification date until their turn for a recheck.
        token=digest(path+'|'+p['title']+'|'+p['locationsText'])
        old=prior.get(firm+'-'+path.rsplit('_',1)[-1])
        if (old and old.get('listingToken')==token and '30+' in p.get('postedOn','')
            and (age_days(old.get('posted')) or 0)>30 and reuse_check(old['seen'],token)):
            r['jobs'].append({**old,'boardSeen':TODAY})
            r['reused']+=1
            continue
        if PLACEMENT.search(p['title']) and reuse_check(screened.get(token),token):
            r['screened'][token]=screened[token]
            r['reused']+=1
            continue
        if blocked>=2 or time.monotonic()-started>330:
            problem(r,'Partial check. The source is rate-limited or responding slowly.')
            break
        try:
            j=getjs(api+path,detail=True)['jobPostingInfo']
            blocked=0
            if not j.get('canApply',False): continue
            title=j['title'].strip()
            if not relevant(title):continue
            city=j['location'].split(',')[0]
            if name=='STV':
                city=next((c for c in ['Los Angeles','San Francisco','Chicago','New York','Boston','Philadelphia','Washington DC','Seattle'] if c in j['location']),city)
            if not region(city):continue
            code=j['jobReqId']
            s=clean(j['jobDescription'])
            entry=insight(name,city,title,s,code)
            if j.get('timeType') not in ['Full time','Full Time'] and not re.search('intern',title,re.I):entry['fulltime']=False
            if name=='HKS' and 'location' in s.lower() and 'Base Salary Range' in s and city not in s.split('Base Salary Range')[-1].split('The estimate')[0]:
                entry['pay']={'label':'Local pay unconfirmed'}
            if name=='Thornton Tomasetti' and '$800,000' in s:entry['pay']={'label':'Inconsistent pay range'}
            item=make(name,city,title,j['externalUrl'],s,posted=j['startDate'],deadline=cutoff(s,j.get('endDate')),id=firm+'-'+code,ref=code,applicationOpen=True,listingToken=token,boardSeen=TODAY,**entry)
            if item['group']=='filtered':r['screened'][token]=TODAY
            r['jobs'].append(item)
        except Exception as e:
            if isinstance(e,(TimeoutError,urllib.error.URLError)):blocked+=1
            problem(r,path.split('_')[-1]+' '+str(e))
    return r
def uns():
    r=report('UNStudio','https://unstudio.recruitee.com/')
    p=getjs('https://unstudio.recruitee.com/api/offers/')['offers']
    r['count']=len(p)
    for j in p:
        city=j.get('city') or ''
        if not region(city) or not relevant(j['title']): continue
        s=clean(j.get('description'))+' '+clean(j.get('requirements'))
        note={}
        if 'Trainee' in j['title']:
            note.update(term='6 months minimum',timingIssue=True,rank=77,lang='English required' if 'English required' in s else 'Confirm English is sufficient',
                check='Confirm the six-month minimum, work permit support and pay. The duration may conflict with fall courses.',
                fit='Pair physical models with Rhino process drawings and a scripted variation. Grasshopper or scripting can strengthen the application.')
        if 'Korean-Speaking' in j['title']:note['exclusion']='Korean required'
        if '3-5 years' in s:note['exclusion']='Three to five years at a leading international office requested'
        r['jobs'].append(make('UNStudio',city,j['title'],j['careers_url'],s,posted=j['created_at'][:10],**note))
    return r
GREENHOUSE={'CannonDesign':'cannondesign','Woolpert':'woolpert','DLR Group':'dlrgroup','LS3P':'ls3p','OneFourTwo':'onefourtwo'}
def green(firm,slug):
    r=report(firm,'https://job-boards.greenhouse.io/'+slug)
    listings=getjs('https://boards-api.greenhouse.io/v1/boards/'+slug+'/jobs?content=true')['jobs']
    r['count']=len(listings)
    for x in listings:
        t=x['title'].strip()
        cities=[v.strip().split(',')[0] for v in x['location']['name'].split(';') if region(v)]
        city=' / '.join(dict.fromkeys(cities))
        if not relevant(t) or not region(city):continue
        s=clean(html.unescape(x['content']))
        if not re.search(r'architecture|architectural design|design technology',s,re.I):continue
        url=x['absolute_url'].replace('http://','https://')
        if not re.search(r'Student|Intern|Entry[- ]Level|Designer I[A-B]?\b|Computational|Design Technolog|Architectural Designer|Digital Practice|Emerging Professional|Architectural BIM|Designer, Justice|Junior Designer',t,re.I):continue
        notes={}
        if x['id']==4265140009:
            notes.update(check='Requires at least three years of related experience and an architecture degree. Licensure is preferred. Check whether the team is still interviewing.')
        if x['id']==4546557009:
            notes.update(rank=93,check='Requires 2+ years of design experience and Revit. Confirm the hiring timeline and whether past placements qualify.')
        r['jobs'].append(make(firm,city,t,url,s,posted=(x.get('first_published') or '')[:10],edited=(x.get('updated_at') or '')[:10],deadline=cutoff(s,x.get('application_deadline')),**notes))
    return r
def hassell():
    r=report('Hassell','https://www.hassellstudio.com/join')
    root='https://api.smartrecruiters.com/v1/companies/HassellServices/postings'
    ls=getjs(root+'?limit=100')
    r['count']=len(ls['content'])
    for j in ls['content']:
        city=j['location']['city']
        if not region(city) or not relevant(j['name']):continue
        try:
            d=getjs(root+'/'+j['id'],detail=True)
            s=' '.join(clean(x.get('text','')) for x in d['jobAd']['sections'].values())
            url=d.get('postingUrl') or 'https://jobs.smartrecruiters.com/HassellServices/'+j['id']
            r['jobs'].append(make('Hassell',city,j['name'],url,s,posted=j['releasedDate'][:10]))
        except Exception as e:problem(r,e)
    return r
def big():
    r=report('BIG','https://big.dk/careers')
    links=re.findall(r'<a href="(https://bjarkeingelsgroup.careers.hibob.com/[^"]+)"[^>]*>(.*?)</a>',get(r['url']),re.S)
    r['count']=len(links)
    if not links:problem(r,'Careers layout changed or no vacancies')
    for url,card in links:
        m=re.search(r'Title (.*?) Department (.*?) Location (.*)',clean(card))
        if not m: continue
        title,department,city=m.groups()
        if not region(city) or not relevant(title) or 'Senior' in title or not re.search(r'Architects|Design Technology',department):continue
        r['jobs'].append(make('BIG',city,title,url.removesuffix('/apply'),'',fulltime=False,kind='Check contract',
            rank=68,check='Confirmed on BIG’s vacancies list. Check contract type, exact dates, working language, pay and work permit support on the job page.'))
    return r
def aedas():
    r=report('Aedas','https://www.aedas.com/en/join-us/')
    links=list(dict.fromkeys(re.findall(r'href="(https://www.aedas.com/en/job-position/[^"]+)"',get(r['url']))))
    r['count']=len(links)
    if not links:problem(r,'Board unavailable or no openings')
    for url in links:
        if not re.search('architectural-designer|intern|assistant-architect|computational|digital-design|architectural-assistant|bim',url):continue
        try:
            s=clean(get(url,detail=True))
            city=next((c for c in ('Beijing','Shanghai','Hong Kong','Guangzhou','Shenzhen','Seoul','Tokyo') if c.lower() in s.lower()),'')
            if not city:continue
            title=s.split(' - Aedas')[0][:75]
            r['jobs'].append(make('Aedas',city,title,url,s))
        except Exception as e:problem(r,e)
    return r

def aecom():
    root='https://api.smartrecruiters.com/v1/companies/AECOM2/postings'
    r=report('AECOM · East Asia + Charlotte','https://aecom.jobs/')
    for country,market in [('cn',CN),('hk',CN),('kr','Seoul'),('jp','Japan'),('us',US)]:
        try:
            ls=getjs(root+('?city=Charlotte' if country=='us' else '?country='+country)+'&limit=100')
            r['count']+=len(ls['content'])
            if ls.get('totalFound',0)>100:problem(r,'Only first 100 posts in '+country)
            for b in ls['content']:
                title=b['name'].strip()
                if not relevant(title) or re.search('Associate|Project BIM',title,re.I):continue
                city=b['location']['city'].split('-')[0]
                if country=='kr' and 'Seoul' not in city:continue
                if country=='us' and 'Charlotte' not in city:continue
                if country=='hk':city='Hong Kong'
                d=getjs(root+'/'+b['id'],detail=True)
                content=d['jobAd']['sections']
                s=' '.join(clean(i.get('text','')) for i in content.values())
                q=clean(content.get('qualifications',{}).get('text',''))
                if re.search('degree in civil engineering|土木工程专科',q,re.I) and 'architecture' not in q.lower(): continue
                r['jobs'].append(make('AECOM',city,title,d['postingUrl'],s,posted=b['releasedDate'][:10],area=market))
        except Exception as e:problem(r,country+' '+str(e))
    return r

def single(src):
    data=dict(src)
    name,city,title,url=[data.pop(k) for k in ('firm','city','title','url')]
    r=report(name,url,'Posting')
    try:
        raw=get(url,detail=True)
        if data.pop('mode','')=='shl':
            o=json.JSONDecoder().raw_decode(raw.split('new US.Opportunity.CandidateOpportunityDetail(')[1])[0]
            if o['OpportunityIsClosed']:return r
            data['applicationOpen']=True
            data['posted']=o['PostedDate'][:10]
            if o.get('FullTime') is False:data['fulltime']=False
            data['ref']=o['RequisitionNumber']
            s=clean(o['Description'])
        else:s=clean(raw)
        if re.search(r'this job (?:has expired|is no longer|has been filled)|this position has been (?:closed|filled)|no longer accepting applications|this (?:vacancy|posting) (?:has closed|is no longer)|this job posting is closed',s,re.I):
            return r
        for g in data.pop('guards'):
            if g.lower() not in s.lower():raise ValueError('Recheck listing, missing '+g)
        for k,idx in [('clipStart',1),('clipEnd',0)]:
            if k in data:
                token=data.pop(k)
                if token not in s:raise ValueError('Job section changed')
                s=s.split(token,1)[idx]
        if 'local' in data: data['pay']=localpay(*data.pop('local'))
        if 'pay' not in data and name=='Superimpose Architecture':
            data['pay']={'paid':True,'label':'Allowance · amount undisclosed'}
        if 'pay' not in data and name=='Schmidt Hammer Lassen':
            data['pay']={'paid':True,'label':'Paid · rate undisclosed'}
        r['count']=1
        r['jobs']=[make(name,city,title,url,s,id=digest(url+city+title),**data)]
    except urllib.error.HTTPError as e:
        if e.code not in [410,404]:problem(r,e)
    except Exception as e:problem(r,e)
    return r

def compare(now,prev):
    if not prev:return 'New'
    relevant_fields=['title','city','pay','term','deadline','visa','lang','group','check','skills','signal']
    if any(now.get(k)!=prev.get(k) for k in relevant_fields):return 'Updated'
    if prev.get('eventDay')==TODAY:return prev.get('change','')
    return ''
def render_dashboard(data):
    # Leave real links in the HTML if a viewer blocks scripts or the UI cannot start.
    shown=[j for j in data['jobs'] if j['group'] in ('full','verify','conversion') and j['url'].startswith('https://')]
    parts=['<p class="basicnote">Listings from '+html.escape(data['date'])+'. Open a posting to confirm availability.</p>']
    for j in shown:
        label={'full':'Pay match','verify':'Verify first','conversion':'Paid conversion path'}[j['group']]
        parts.append('<a class="basicjob" target="_blank" rel="noopener noreferrer" href="'+html.escape(j['url'])+'"><strong>'+
            html.escape(j['firm']+' · '+j['city'])+'</strong><span>'+html.escape(j['title'])+'</span><small>'+
            html.escape(' · '.join([j['pay']['label'],label,j.get('posted') or 'Date unknown']))+'</small></a>')
    if not shown:parts.append('<p class="basicnote">No confirmed listings in this scan. Check Sources for coverage.</p>')
    js=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    template=textfile(HERE/'dashboard.html').replace('/*__REFRESH__*/',textfile(HERE/'refresh.js'))
    return template.replace('/*__RESULTS__*/',js).replace('<!--BASIC_JOBS-->',''.join(parts),1)

def run():
    global FRESH,OFFLINE,FX
    parser=argparse.ArgumentParser(description='Refresh the architecture jobs dashboard.')
    parser.add_argument('--fresh',action='store_true',help='Skip local response cache')
    parser.add_argument('--offline',action='store_true',help='Rebuild from local cache for testing')
    parser.add_argument('--daily',action='store_true',help='Check live boards and rotate unchanged older Workday details and screened placements weekly')
    args=parser.parse_args()
    FRESH=args.fresh
    OFFLINE=args.offline
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(errors='replace')
    WORK.mkdir(parents=True,exist_ok=True)
    state=WORK/'latest.json'
    prev=jread(state,{})
    FX=fx()
    from functools import partial
    targeted=jread(HERE/'sources.json',[])
    tasks=[(name,partial(wdscan,name,params,prev if args.daily else None)) for name,params in WORKDAY.items()]
    tasks.extend([('UNStudio',uns),('Hassell',hassell),('BIG',big),('Aedas',aedas),('AECOM · East Asia + Charlotte',aecom)])
    tasks.extend((firm,partial(green,firm,slug)) for firm,slug in GREENHOUSE.items())
    tasks.extend([(j['firm']+' · '+j['city']+' · '+j['title'],partial(single,j)) for j in targeted])
    reports=[]
    old={j['id']:j for j in prev.get('jobs',[]) if j['group'] not in ('summer','dates') and ('intern' not in j['kind'].lower() or j.get('conversion'))}
    # Remember first publication dates across short disappearances and relistings.
    original={k:v for k,v in prev.get('original',{}).items() if (age_days(v['seen']) or 0)<=180}
    for k,v in old.items():
        if v.get('posted') and not v.get('stale'):
            original[k]={'posted':v['posted'],'seen':v['seen']}
    jobs={}
    print('Checking public career boards and individual positions...',flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
        futures={pool.submit(cb):key for key,cb in tasks}
        for future in concurrent.futures.as_completed(futures):
            key=futures[future]
            try:r=future.result()
            except Exception as e:
                r=report(key,'')
                problem(r,e)
            r['key']=key
            added=r.pop('jobs')
            for j in added:
                if j['group'] in ('filtered','expired'):continue
                j['source']=key
                last=old.get(j['id'])
                j['first']=(last or {}).get('first',TODAY)
                # A changed timestamp on a known requisition cannot reset its age.
                first_date=original.get(j['id'],{}).get('posted')
                if first_date and (not j['posted'] or first_date<j['posted']):
                    j['edited']=j['posted'] or j.get('edited','')
                    j['posted']=first_date
                j['age']=age_days(j.get('posted'))
                if j['age'] is not None:
                    original[j['id']]={'posted':j['posted'],'seen':TODAY}
                j['change']=compare(j,last) if old else ''
                j['eventDay']=TODAY if j['change'] else (last or {}).get('eventDay','')
                jobs[j['id']]=j
            r['open']=sum(j['group'] not in ('excluded','expired','filtered') for j in added)
            if r['problems']:
                for k,j in old.items():
                    if j['source']==key and k not in jobs and j['group']!='excluded' and (not j['deadline'] or j['deadline']>=TODAY):
                        jobs[k]={**j,'group':'stale','stale':True,'change':''}
            print(key, ' | ',r['count'],'checked  ',r['open'],'leads  ',', '.join(r['problems']),flush=True)
            reports.append(r)
    reports.sort(key=lambda r:(r['type'],r['key']))
    total=sum(r['count'] for r in reports)
    if total==0:
        raise RuntimeError('No sources returned data. Kept the last dashboard intact.')
    order=['full','verify','conversion','stale','excluded']
    rows=sorted(jobs.values(),key=lambda x:(not recent(x),order.index(x['group']),-x['rank'],x['firm'],x['city'],x['title']))
    counts=Counter(x['group'] for x in rows)
    gone=[{'id':j['id'],'title':j['title'],'city':j['city'],'firm':j['firm'],'url':j['url']} for k,j in old.items() if k not in jobs and j['group'] not in ['excluded','stale']]
    if prev.get('date')==TODAY:
        gone=list({j['id']:j for j in prev.get('gone',[])+gone if j['id'] not in jobs and not PLACEMENT.search(j['title'])}.values())
    data={'schema':2,'date':TODAY,'timestamp':DAY,'jobs':rows,'original':dict(sorted(original.items())),'sources':reports,'counts':dict(counts),'fx':FX,'fxUrl':FX_URL,
          'floor':FLOOR,'target':TARGET,'gone':gone,'total':total,'offline':OFFLINE}
    if os.environ.get('GITHUB_RUN_ID','').isdigit():
        data['runId']=os.environ['GITHUB_RUN_ID']
    dashboard=render_dashboard(data)
    if OFFLINE:
        write(WORK/'offline.html',dashboard)
        write(WORK/'offline.json',data)
    else:
        write(BOARD,dashboard)
        write(state,data)
        write(WORK/'history'/(TODAY+'.json'),data)
    print('Result:',dict(counts),'Recent full-time and verification leads:',sum(map(recent,rows)),flush=True)
    print('Dashboard:',BOARD if not OFFLINE else WORK/'offline.html')
    if any(x['problems'] for x in reports):print('Some checks were incomplete. See the Sources panel.')
if __name__=='__main__':
    run()
