"""Build the static GitHub Pages bundle. The scanner never needs a GitHub token."""
import sys
import json
from pathlib import Path
from scanner import scan

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'site'
STATE = ROOT / '.state'
SNAPSHOT = ROOT / 'snapshot.json'

def validate(data):
    assert data['schema']==2 and not data['offline']
    assert data['total'] > 0 and any(s['type']=='Board' and s['count'] for s in data['sources'])
    assert len({j['id'] for j in data['jobs']}) == len(data['jobs'])
    for j in data['jobs']:
        assert j['url'].startswith('https://')
        if j['group']=='full':
            assert j['kind']=='Full time' and j['pay']['base']>=50000
        if j['kind']=='Internship':
            assert j.get('conversion') and j['pay'].get('paid') and j.get('summer')
        assert not {'note','status','saved','draft'} & set(j)

def build():
    seed=scan.jread(SNAPSHOT)
    validate(seed)
    scan.BOARD=OUT/'index.html'
    scan.WORK=STATE
    if '--snapshot' in sys.argv:
        js=json.dumps(seed,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
        scan.write(scan.BOARD,scan.textfile(scan.HERE/'dashboard.html').replace('/*__RESULTS__*/',js))
        data=seed
    else:
        scan.write(STATE/'latest.json',seed)
        scan.run()
        data=scan.jread(STATE/'latest.json')
        validate(data)
        scan.write(SNAPSHOT,json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    scan.write(OUT/'jobs.json',data)
    assert '/*__RESULTS__*/' not in scan.textfile(scan.BOARD)
    assert {p.name for p in OUT.iterdir()}=={'index.html','jobs.json'}
    print(f"Recent leads: {sum(scan.recent(j) for j in data['jobs'])}")
    for source in data['sources']:
        if source['problems']:
            print('Incomplete check:',source['key'])
if __name__=='__main__':build()
