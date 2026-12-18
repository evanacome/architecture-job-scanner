// GitHub Pages can display jobs without a server. Only the local Windows helper
// can dispatch a full run. It accepts an empty POST and never returns credentials.
const siteURL='https://evanacome.github.io/architecture-job-scanner/'
const ownerSite=location.origin===new URL(siteURL).origin&&location.pathname.startsWith('/architecture-job-scanner/')
const localURL='http://127.0.0.1:49176/'
const localSite=location.origin===new URL(localURL).origin
const runKey='architecture-scan-pending-v1'
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
let scanning=false,reading=false
const showScan=(msg,type='')=>{
 const panel=$('scanState')
 panel.dataset.type=type
 panel.textContent=msg
}
function scanButton(active){
 const b=$('refresh')
 scanning=active
 b.disabled=active
 b.setAttribute('aria-busy',String(active))
 b.innerHTML=icon('refresh',15)+(active?'Scanning…':'Refresh')
}
async function getJSON(url,ms=15000,options={}){
 const c=new AbortController(),timer=setTimeout(()=>c.abort(),ms)
 try{
  const resp=await fetch(url,{cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',signal:c.signal,...options})
  if(!resp.ok)throw new Error('HTTP '+resp.status)
  return await resp.json()
 }finally{clearTimeout(timer)}
}
function rememberRun(run){
 try{if(run)sessionStorage.setItem(runKey,JSON.stringify(run));else sessionStorage.removeItem(runKey)}catch(e){}
}
function previousRun(){
 try{
  const r=JSON.parse(sessionStorage.getItem(runKey))
  if(r&&/^\d{1,20}$/.test(r.run)&&Number.isFinite(r.time)&&Date.now()-r.time<12*60000&&Date.now()>=r.time)return r
 }catch(e){}
 return null
}
function loadResults(next){
 if(location.protocol==='file:'){
   const personal=new Map(rows.map(j=>[j.id,j.fit]))
   for(const j of next.jobs)j.fit=personal.get(j.id)||j.fit
 }
 const old=DATA
 try{
  DATA=next;updateData();render(false)
  if(!pick)document.body.classList.remove('showDetail')
 }catch(e){DATA=old;updateData();render(false);throw e}
}
async function published(){
 const url=new URL('jobs.json',ownerSite?location.href:siteURL)
 url.searchParams.set('scan',Date.now())
 const next=await getJSON(url.href)
 if(next.schema!==2||!Array.isArray(next.jobs)||!Array.isArray(next.sources)||!Number.isFinite(Date.parse(next.timestamp))||
   !next.jobs.every(j=>typeof j.id==='string'&&/^https:\/\//i.test(j.url)&&j.pay&&Array.isArray(j.skills)))throw new Error('Invalid jobs response')
 return next
}
async function syncResults(){
 if(scanning||reading||document.hidden||document.activeElement?.matches('input,select,textarea')||$('modal').open)return
 reading=true
 try{
  const next=await published()
  if(scanning)return
  if(Date.parse(next.timestamp)>Date.parse(DATA.timestamp)){
   loadResults(next);showScan('Latest full scan loaded · '+stamp+' · '+live.filter(isFT).length+' full-time leads.')
  }else if(day!==easternDate()){updateData();render(false)}
 }catch(e){/* The page already contains the latest successful snapshot. */}
 finally{reading=false}
}
async function followRun(run){
 rememberRun(run)
 const started=run.time
 let phase='Scan requested',nextStatus=0,failures=0
 while(Date.now()-started<12*60000){
  if(run.run!=='0'&&Date.now()>=nextStatus){
   nextStatus=Date.now()+30000
   let status
   try{status=await getJSON('https://api.github.com/repos/evanacome/architecture-job-scanner/actions/runs/'+run.run,7000)}catch(e){}
   if(status?.status==='completed'){
    if(status.conclusion!=='success'){
     rememberRun(null)
     showScan('The full scan did not finish. Previous results are still visible. Try Refresh again in a few minutes.','error')
     return
    }
    phase='Scan finished. Waiting for the updated site'
   }else if(status?.status==='in_progress')phase='Checking employer boards and publishing results'
   else if(status)phase='Queued for a full scan'
  }
  showScan(phase+' · '+Math.max(0,Math.round((Date.now()-started)/1000))+'s · Current listings remain available.','busy')
  try{
    const next=await published()
    failures=0
    const sameRun=run.run!=='0'&&String(next.runId)===run.run
    if(sameRun||((run.run==='0'||(next.runId&&Number(next.runId)>Number(run.run)))&&Date.parse(next.timestamp)>Date.parse(run.previous))){
      loadResults(next)
      const gaps=next.sources.filter(s=>s.problems.length).length
      const matches=live.filter(isFT)
      showScan('Full scan complete · '+stamp+' · '+matches.length+' full-time leads · '+matches.filter(recent).length+' recent.'+(gaps?' '+gaps+' incomplete checks. See Sources.':' All '+next.sources.length+' sources responded.'),gaps?'error':'done')
      rememberRun(null)
      return
    }
  }catch(e){failures++}
  if(failures>=4){showScan('Scan started. Connection interrupted. Reload this page to reconnect.','error');return}
  await wait(7500)
 }
 rememberRun(null)
 showScan('The scan is taking longer than expected. Current results are still available. This page checks again automatically.','error')
}
async function startScan(resume=null){
 if(scanning)return
 scanButton(true)
 try{
  if(resume){await followRun(resume);return}
  const time=Date.now(),previous=DATA.timestamp
  if(localSite||(ownerSite&&/Win/i.test(navigator.platform||navigator.userAgent))){
   showScan(localSite?'Requesting a full scan…':'Requesting a full scan. Allow local network access on this PC if prompted.','busy')
   let started
   try{
    started=await getJSON(localURL+'scan',localSite?54000:18000,{method:'POST',headers:{'X-Architecture-Scan':'1'},redirect:'error',referrerPolicy:'strict-origin',...(localSite?{mode:'same-origin'}:{})})
   }catch(e){/* Restricted browsers can still scan the public boards directly. */}
   if(started?.accepted&&/^\d{1,20}$/.test(started.run)){
    await followRun({run:String(started.run),time,previous})
    return
   }
  }
  await browserScan()
  if(ownerSite&&/Win/i.test(navigator.platform||navigator.userAgent)){
    const link=document.createElement('a')
    link.href=localURL;link.target='_blank';link.rel='noopener noreferrer';link.textContent='Open full scanner on this PC ↗'
    $('scanState').append(link)
  }
 }catch(e){showScan('The scan could not finish. Kept your results from '+when(DATA.date,true)+' at '+stamp+'.','error')}
 finally{scanButton(false)}
}
$('refresh').title='Start a new job scan'
$('refresh').onclick=()=>startScan()
if(ownerSite||localSite){
 const resume=previousRun()
 if(resume)startScan(resume)
 else syncResults()
 setInterval(syncResults,15*60*1000)
 document.addEventListener('visibilitychange',syncResults)
}
const browserAreas={"China + Hong Kong": "Shanghai|Hong Kong|Beijing|Shenzhen|Guangzhou|Chengdu|Hangzhou|Wuhan|Chongqing|Nanjing|Tianjin|Zhuhai|Suzhou|Xiamen|China|Kowloon|Macau", "Seoul": "Seoul", "Japan": "Tokyo|Osaka|Kyoto|Japan|Yokohama|Fukuoka|Nagoya|Sapporo|Kobe|Hiroshima|Takamatsu", "United States": "New York|Brooklyn|Manhattan|Chicago|San Francisco|Los Angeles|Washington(?: D\\.?C\\.?)?|Boston|Cambridge, MA|Seattle|Atlanta|Austin|Houston|Dallas|San Diego|Miami|Philadelphia|Charlotte|Denver|Minneapolis|Detroit|Portland|Phoenix|Newark|Arlington|Baltimore|San Jose|St\\. Louis|Orlando|Raleigh|Nashville|San Antonio|Richmond|Oakland|Salt Lake City|Kansas City|Pittsburgh|Columbus|Las Vegas|Cleveland|Fort Worth|Tampa|Honolulu|Sacramento|Irvine|Santa Monica|Indianapolis|Pasadena|New Orleans|Cincinnati|Milwaukee|San Mateo|Bellevue|DC, USA|Queens|White Plains|King of Prussia"}
// Direct, read-only feed scan for devices without the Windows helper. Only
// the full Python scan may classify a new lead as meeting the salary floor.
const browserBoards={CannonDesign:'cannondesign',Woolpert:'woolpert','DLR Group':'dlrgroup',LS3P:'ls3p',OneFourTwo:'onefourtwo'}
async function greenhouse(slug){
 const response=await getJSON('https://boards-api.greenhouse.io/v1/boards/'+slug+'/jobs?content=true')
 if(!Array.isArray(response.jobs)||!response.jobs.length)throw Error('Board unavailable')
 return response.jobs.map(row=>({
  title:row.title,city:row.location.name.split(';').map(c=>c.trim().split(',')[0]).join(' / '),
  url:row.absolute_url.replace(/^http:/,'https:'),posted:row.first_published,deadline:row.application_deadline,
  edited:row.updated_at,description:row.content
 }))
}
async function unstudio(){
 const data=await getJSON('https://unstudio.recruitee.com/api/offers/')
 if(!data.offers?.length)throw Error('Board unavailable')
 return data.offers.map(row=>({title:row.title,city:row.city,url:row.careers_url,posted:row.created_at,description:(row.description||'')+' '+(row.requirements||'')}))
}
async function smart(company,queries){
 const root='https://api.smartrecruiters.com/v1/companies/'+company+'/postings'
 const data=await Promise.all(queries.map(q=>getJSON(root+'?'+q+'limit=100')))
 const found=data.flatMap(d=>d.content)
 if(!found.length||data.some(d=>d.totalFound>100))throw Error('Partial response')
 return found.map(r=>({title:r.name,city:r.location.country==='hk'?'Hong Kong':r.location.city,
  url:'https://jobs.smartrecruiters.com/'+company+'/'+r.id,posted:r.releasedDate}))
}
function canonical(url){return url.replace(/(jobs\.smartrecruiters\.com\/[^/]+\/\d+)-.*$/i,'$1')}
async function tentative(firm,source,r,today){
 const title=(r.title||'').trim(),city=(r.city||'').trim()
 if(!city||!/^https:\/\//i.test(r.url)||!/^20\d\d-\d\d-\d\d/.test(r.posted||'')||r.posted.slice(0,10)>today)return
 if(!/\b(architectural (designer|assistant|BIM technician)|junior (designer|architect)|assistant architect|computational design(er)?|design professional i|design technologist|digital practice|graduate architect|architectural staff|emerging professional)\b/i.test(title))return
 if(/\b(interns?|internship|co-op|senior|sr|lead|principal|director|manager|engineer|licensed|trainee|experienced|interior|landscape|associate|project architect|intermediate|II|III|IV|part.time|volunteer|talent pool|expression of interest|student|korean.speaking)\b/i.test(title))return
 const description=(r.description||'').replace(/&lt;.*?&gt;|<[^>]*>/g,' ').replace(/\s+/g,' ')
 if(/(?:[4-9]|1\d)\+? years? of (?:relevant |professional )?experience|unpaid|future opportunities only|no immediate need|(?:chinese|mandarin|japanese|korean) (?:is )?required|not currently hiring/i.test(description))return
 const market=Object.entries(browserAreas).find(([area,names])=>new RegExp('\\b(?:'+names+')\\b','i').test(city))
 if(!market)return
 const area=market[0],deadline=(r.deadline||'').slice(0,10)
 if(deadline&&deadline<today)return
 const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(r.url))
 const id=Array.from(new Uint8Array(digest)).slice(0,8).map(n=>n.toString(16).padStart(2,'0')).join('')
 const skills=['Grasshopper','Dynamo','Rhino','Revit','Python','BIM'].filter(n=>new RegExp('\\b'+n+'\\b','i').test(description))
 return {id,firm,source,area,title,city,url:r.url,posted:r.posted.slice(0,10),deadline,
  track:/computational|design technolog|digital practice/i.test(title)?'Computation':skills.some(n=>/Grasshopper|Dynamo|Python/.test(n))?'Uses computation':'Architecture',
  skills,kind:'Check contract',group:'verify',rank:25,term:'Confirm start after graduation',seen:today,
  check:'Discovered in a browser scan. Check the employer listing for full-time terms, pay and eligibility.',
  fit:'Prepare a portfolio example that addresses the employer’s stated design requirements.',
  issue:area==='United States'?'base pay and contract':'base pay, contract, working language and sponsorship',
  visa:area==='United States'?'US · confirm eligibility':'Sponsorship unconfirmed',lang:'Confirm working language',pay:{label:'Pay unverified'}}
}
async function browserScan(){
 const tasks=Object.entries(browserBoards).map(([firm,slug])=>[firm,firm,()=>greenhouse(slug)])
 tasks.push(['UNStudio','UNStudio',unstudio],['Hassell','Hassell',()=>smart('HassellServices',[''])],
  ['AECOM','AECOM · East Asia + Charlotte',()=>smart('AECOM2',['country=cn&','country=hk&','country=kr&','country=jp&','city=Charlotte&'])])
 let finished=0
 const reason=ownerSite?'Windows helper unavailable. ':'Open the hosted site for full scans. '
 showScan(reason+'Checking public job boards…','busy')
 const read=published().catch(()=>null)
 const reports=await Promise.all(tasks.map(async ([firm,source,request])=>{
  try{return {firm,source,items:await request()}}catch(e){return null}
  finally{showScan(reason+'Checking public boards · '+(++finished)+' of '+tasks.length,'busy')}
 }))
 const full=await read
 const base=full&&Date.parse(full.timestamp)>=Date.parse(DATA.timestamp)?full:DATA
 const today=easternDate()
 let list=[...base.jobs],added=0,checked=0
 const completed=reports.filter(Boolean)
 for(const {firm,source,items} of completed){
  const known=new Set(list.map(j=>canonical(j.url)))
  const urls=new Set(items.filter(j=>j.url).map(j=>canonical(j.url)))
  checked+=items.length
  // Disappearances from complete live feeds are hidden in this tab only.
  list=list.filter(j=>j.source!==source||j.group==='excluded'||urls.has(canonical(j.url)))
  for(const r of items){
   if(!r.url||known.has(canonical(r.url)))continue
   const j=await tentative(firm,source,r,today)
   if(!j)continue
   known.add(canonical(j.url));list.push(j);added++
  }
 }
 if(!completed.length){
  if(full&&Date.parse(full.timestamp)>Date.parse(DATA.timestamp))loadResults(full)
  showScan(reason+'Live checks failed. Showing the last published results.','error')
  return
 }
 loadResults({...base,jobs:list})
 showScan(reason+'Browser scan · '+completed.length+'/'+tasks.length+' boards · '+checked+' postings checked · '+added+' new leads to verify. Other sources use the last full scan.'+(ownerSite?' Allow local network access for a full scan on this PC.':''),'partial')
}
