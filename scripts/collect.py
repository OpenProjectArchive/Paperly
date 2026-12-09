"""Collect public paper metadata. Failure never removes an existing source's papers."""
from __future__ import annotations
import gzip, hashlib, json, os, re, time, unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc)
STAMP = NOW.isoformat(timespec='seconds')
YEAR = NOW.year
BATCH = int(os.environ.get('PAPERLY_BATCH', '150'))
UA = 'Paperly/1.0 (+https://github.com/OpenProjectArchive/Paperly; public metadata reader)'
TOPICS = {
 'LLM': r'\b(llm|llms|language model|language models|reasoning|retrieval.augmented|agentic|chatbot|instruction.tun|chain.of.thought)\b',
 'Vision': r'\b(vision|visual|image|images|video|videos|segmentation|object detection|3d|diffusion|rendering)\b',
 'Multimodal': r'\b(multimodal|multi.modal|vision.language|audio.visual|cross.modal)\b',
 'Learning': r'\b(reinforcement learning|representation learning|self.supervised|optimization|generalization|continual learning|fine.tuning|alignment)\b',
 'Robotics': r'\b(robot|robotics|robotic|embodied|manipulation|navigation|locomotion)\b',
 'NeuroAI': r'\b(eeg|fmri|meg|ecg|brain|neural decoding|biosignal|electroencephal|neuroimaging|neuroscience)\b',
}

def get(url):
    r = requests.get(url, headers={'User-Agent': UA}, timeout=(10, 35))
    r.raise_for_status()
    if re.search(r'Access Denied|Protected by.*Anubis|Making sure you.re not a bot', r.text[:12000], re.I):
        raise RuntimeError('공식 출처의 자동 접근 제한')
    r.encoding = 'utf-8'
    return r.text

def clean(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip()

def plain(node):
    return clean(''.join(node.itertext())) if node is not None else ''

def title_key(title):
    title = unicodedata.normalize('NFKC', title).casefold()
    return re.sub(r'[^\w]', '', title)

def paper(title, url, source, venue, year, authors=None, abstract='', date='', pdf='', precision='day', **extra):
    if not title or len(title) < 5:
        return None
    if date and not re.match(r'^\d{4}-\d{2}-\d{2}',date):
        date = ''
    return dict(title=clean(title), url=url, source=source, venues=[venue], year=int(year),
                authors=authors or [], abstract=clean(abstract), published=date[:10],
                date_precision=precision if date else 'year', pdf=pdf,
                first_seen=STAMP, last_seen=STAMP, **extra)

def rss():
    result=[]
    for category in ['cs.AI','cs.CL','cs.CV','cs.LG','cs.RO','q-bio.NC']:
        root=ET.fromstring(get('https://rss.arxiv.org/rss/'+category))
        # The RSS date is the announcement date, not the original submission date.
        for item in root.findall('./channel/item'):
            title=plain(item.find('title'))
            description=plain(item.find('description'))
            url=plain(item.find('link'))
            if not re.search(r'arxiv.org/abs/',url):
                continue
            pid=re.search(r'/abs/([^?#]+)',url).group(1)
            pid=re.sub(r'v\d+$','',pid)
            rawdate=plain(item.find('pubDate')) or plain(root.find('./channel/pubDate'))
            date=parsedate_to_datetime(rawdate).astimezone(timezone.utc).date().isoformat() if rawdate else ''
            authors=plain(item.find('{http://purl.org/dc/elements/1.1/}creator'))
            typ=re.search(r'Announce Type:\s*(replace-cross|replace|cross|new)',description)
            abstract=description.split('Abstract:',1)[-1]
            abstract=BeautifulSoup(abstract,'html.parser').get_text(' ',strip=True)
            p=paper(title,'https://arxiv.org/abs/'+pid,'arXiv','arXiv',YEAR,[authors] if authors else [],abstract,date,'https://arxiv.org/pdf/'+pid,
                    arxiv_id=pid, change='revision' if typ and 'replace' in typ.group(1).lower() else 'new', categories=[category], date_label='공개 알림일')
            if p: result.append(p)
        time.sleep(3)
    return result, {'scope':'cs.AI · cs.CL · cs.CV · cs.LG · cs.RO · q-bio.NC의 공개 RSS. 휴일에는 새 알림이 없을 수 있습니다.'}

def proceedings(host, venue, existing):
    home=BeautifulSoup(get(host),'html.parser')
    choices=[]
    for a in home.select('a[href]'):
        href=a['href']
        match=re.search(r'/paper_files/paper/(20\d{2})(?:/[^?#]+)?/?$',href)
        label=a.get_text(' ',strip=True).casefold()
        if match and 'creative ai' not in label:
            choices.append((int(match.group(1)),int('main conference' in label),urljoin(host,href)))
    if not choices: raise RuntimeError('공식 연도별 논문 목록을 찾지 못했습니다')
    year,_,url=max(choices)
    soup=BeautifulSoup(get(url),'html.parser')
    links=[a for a in soup.select('a[href]') if re.search(r'Abstract[^/]*\.html',a['href'],re.I)]
    found=[]
    for a in links:
        href=urljoin(url+'/',a['href'])
        par=a.find_parent('li') or a.parent
        authors=par.find('i') if par else None
        found.append(paper(a.get_text(' ',strip=True),href,venue,venue,year,
                           [authors.get_text(' ',strip=True)] if authors else [],precision='year'))
    found=[p for p in found if p]
    # Retrieve abstracts for a small rotating batch; index all titles immediately.
    pending=[p for p in found if not existing.get(title_key(p['title']),{}).get('abstract')][:min(BATCH,35)]
    def enrich(p):
        try:
            s=BeautifulSoup(get(p['url']),'html.parser')
            abstract=s.select_one('#abstract') or s.select_one('.abstract')
            if abstract: p['abstract']=abstract.get_text(' ',strip=True)
            else:
                heading=s.find(['h4','h3'],string=re.compile('^Abstract$',re.I))
                if heading:
                    paragraph=heading.find_next_sibling('p')
                    if paragraph: p['abstract']=paragraph.get_text(' ',strip=True)
            a=s.find('a',href=re.compile(r'\.pdf(?:\?|$)'))
            if a: p['pdf']=urljoin(p['url'],a['href'])
        except (requests.RequestException,RuntimeError): pass
        return p
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(enrich,pending))
    return found, {'scope':f'{year}년 공식 Proceedings 제목 목록. 초록은 실행마다 순차 보강합니다. 개별 공개일이 없으면 연도만 표시합니다.'}

def pmlr():
    home='https://proceedings.mlr.press/'
    soup=BeautifulSoup(get(home),'html.parser')
    links=[a for a in soup.select('li a[href]') if re.search(r'Proceedings of ICML\s+20\d{2}',a.find_parent('li').get_text(' ',strip=True))]
    if not links: raise RuntimeError('ICML Proceedings 링크를 찾지 못했습니다')
    a=links[0];year=int(re.search(r'ICML\s+(20\d{2})',a.find_parent('li').get_text(' ',strip=True)).group(1))
    url=urljoin(home,a['href']);soup=BeautifulSoup(get(url),'html.parser');found=[]
    for item in soup.select('.paper'):
        title=item.select_one('.title');authors=item.select_one('.authors')
        a=item.select_one('.links a[href$=".html"]')
        pdf=item.find('a',href=re.compile(r'\.pdf(?:\?|$)'))
        if a and title:
            found.append(paper(title.get_text(' ',strip=True),urljoin(url,a['href']),'PMLR','ICML',year,
                         [authors.get_text(' ',strip=True)] if authors else [],pdf=pdf['href'] if pdf else '',precision='year'))
    return found, {'scope':f'ICML {year} 공식 PMLR 제목·저자·원문 목록. 공개일이 없으면 연도로 표시합니다.'}

def acl(venue):
    root=None;year=YEAR
    for candidate in [YEAR,YEAR-1]:
        url=f'https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/{candidate}.{venue.lower()}.xml'
        try:
            root=ET.fromstring(get(url));year=candidate;break
        except requests.HTTPError as e:
            if e.response.status_code!=404: raise
    if root is None: raise RuntimeError('최근 2년의 공식 메타데이터가 아직 없습니다')
    found=[]
    for volume in root.findall('volume'):
        vid=volume.get('id');meta=volume.find('meta');book=plain(meta.find('booktitle')) if meta is not None else ''
        track='Findings' if 'findings' in book.lower() else ('Workshop' if 'workshop' in book.lower() else 'Conference')
        for p in volume.findall('paper'):
            pid=f'{year}.{venue.lower()}-{vid}.{p.get("id")}'
            title=plain(p.find('title'));authors=[plain(a) for a in p.findall('author')]
            # Anthology author first/last names are distinct XML elements.
            authors=[' '.join(filter(None,[plain(a.find('first')),plain(a.find('last'))])) for a in p.findall('author')]
            abstract=plain(p.find('abstract'))
            url='https://aclanthology.org/'+pid+'/'
            found.append(paper(title,url,venue,venue,year,authors,abstract,pdf=url[:-1]+'.pdf',precision='year',track=track,doi=plain(p.find('doi'))))
    return [p for p in found if p], {'scope':f'{year}년 ACL Anthology 공식 XML. 발행 연도로 표시하며 초록이 없는 항목은 원문에서 확인할 수 있습니다.'}

def cvf(venue):
    host='https://openaccess.thecvf.com/'
    soup=BeautifulSoup(get(host+'menu'),'html.parser');choices=[]
    for a in soup.select('a[href]'):
        href=a['href'].strip('/')
        if re.fullmatch(venue+r'20\d{2}',href): choices.append((int(href[-4:]),urljoin(host,href+'?day=all')))
    if not choices: raise RuntimeError('공식 학회 목록이 아직 없습니다')
    year,url=max(choices);soup=BeautifulSoup(get(url),'html.parser');found=[]
    for a in soup.select('.ptitle a[href]'):
        found.append(paper(a.get_text(' ',strip=True),urljoin(url,a['href']),venue,venue,year,precision='year'))
    return [p for p in found if p], {'scope':f'{year}년 CVF Open Access 본 학회 제목 목록. 워크숍과 Findings는 포함하지 않습니다.'}

def ecva():
    url='https://www.ecva.net/papers.php';soup=BeautifulSoup(get(url),'html.parser');found=[]
    for a in soup.select('a[href]'):
        match=re.search(r'eccv_(20\d{2})/.*/html/',a['href'],re.I)
        if match:
            found.append(paper(a.get_text(' ',strip=True),urljoin(url,a['href']),'ECCV','ECCV',int(match.group(1)),precision='year'))
    if not found: raise RuntimeError('ECVA 논문 목록을 찾지 못했습니다')
    latest=max(p['year'] for p in found)
    return [p for p in found if p['year']==latest], {'scope':f'ECVA에서 공개한 최신 {latest}년 ECCV 제목 목록. 새 연도가 공개되면 자동으로 전환합니다.'}

def aaai():
    url='https://ojs.aaai.org/index.php/AAAI/gateway/plugin/WebFeedGatewayPlugin/rss2'
    root=ET.fromstring(get(url));found=[]
    for item in root.findall('./channel/item'):
        raw=plain(item.find('pubDate'));date=parsedate_to_datetime(raw).date().isoformat() if raw else ''
        found.append(paper(plain(item.find('title')),plain(item.find('link')),'AAAI','AAAI',int(date[:4]) if date else YEAR,
                          abstract=BeautifulSoup(plain(item.find('description')),'html.parser').get_text(' ',strip=True),date=date))
    return [p for p in found if p], {'scope':'AAAI 공식 공개 RSS. 출처가 자동 접근을 제한하면 기존 수집분을 유지하고 오류를 표시합니다.'}

SOURCES=[('arXiv','https://arxiv.org/',rss),
 ('NeurIPS','https://proceedings.neurips.cc/',None),('ICLR','https://proceedings.iclr.cc/',None),
 ('PMLR','https://proceedings.mlr.press/',pmlr),('CVPR','https://openaccess.thecvf.com/',lambda:cvf('CVPR')),
 ('ICCV','https://openaccess.thecvf.com/',lambda:cvf('ICCV')),('ECCV','https://www.ecva.net/papers.php',ecva),
 ('ACL','https://aclanthology.org/',lambda:acl('ACL')),('EMNLP','https://aclanthology.org/',lambda:acl('EMNLP')),
 ('NAACL','https://aclanthology.org/',lambda:acl('NAACL')),('AAAI','https://ojs.aaai.org/index.php/AAAI',aaai)]

def merge_paper(old,new):
    result=dict(old)
    if new.get('abstract') and new.get('abstract')!=old.get('abstract'): result['abstract']=new['abstract']
    if new.get('pdf'): result['pdf']=new['pdf']
    for key in ['authors','arxiv_id','doi','categories','track']:
        if new.get(key): result[key]=new[key]
    result['venues']=sorted(set(old['venues']+new['venues']))
    result['sources']=sorted(set(old.get('sources',[old['source']])+[new['source']]))
    result['last_seen']=STAMP
    if new.get('published') and new['published']>=old.get('published',''):
        for k in ['published','date_precision','date_label','change']: 
            if k in new: result[k]=new[k]
    if new['source']!='arXiv' and old['source']=='arXiv':
        result['conference_url']=new['url']
    result['year']=max(old['year'],new['year'])
    if new.get('arxiv_id') and old.get('arxiv_id')==new['arxiv_id']:
        result['title']=new['title']
    return result

def main():
    path=ROOT/'data'/'feed.json';path.parent.mkdir(exist_ok=True)
    previous={'papers':[],'sources':[]}
    if path.exists(): previous=json.loads(path.read_text(encoding='utf-8'))
    else:
        # Previous successful Pages deployment is the durable snapshot.
        # No repository commits or large Git history are needed for daily data.
        try:
            r=requests.get('https://openprojectarchive.github.io/Paperly/data/state.json.gz',headers={'User-Agent':UA},timeout=35)
            r.raise_for_status();previous=json.loads(gzip.decompress(r.content))
        except (requests.RequestException,ValueError,OSError): pass
    papers={title_key(p['title']):p for p in previous['papers']}
    by_arxiv={p['arxiv_id']:key for key,p in papers.items() if p.get('arxiv_id')}
    by_url={p['url']:key for key,p in papers.items()}
    prior_sources={s['name']:s for s in previous['sources']}
    statuses=[];new_count=0
    def collect(source):
        name,url,fn=source
        try:
            if name in ['NeurIPS','ICLR']: rows,info=proceedings(url,name,papers)
            else: rows,info=fn()
            if not rows: raise RuntimeError('공개 목록에서 논문을 읽지 못했습니다')
            return source,rows,info,None
        except Exception as e:
            message=str(e)
            if '403' in message or '429' in message or '접근 제한' in message: message='공식 출처가 자동 접근을 제한했습니다. 다음 실행에서 재시도합니다.'
            return source,[],{},message[:240]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for f in as_completed([pool.submit(collect,s) for s in SOURCES]):
            source,rows,info,error=f.result();name,url,_=source
            status={**prior_sources.get(name,{}),'name':name,'url':url,'checked_at':STAMP}
            if error:
                status.update(status='error',error=error)
            else:
                status.update(status='ok',error='',last_success=STAMP,indexed=len(rows),**info)
                for row in rows:
                    key=by_arxiv.get(row.get('arxiv_id')) or by_url.get(row['url']) or title_key(row['title'])
                    if key in papers: papers[key]=merge_paper(papers[key],row)
                    else:
                        row['id']=hashlib.sha256(key.encode()).hexdigest()[:18]
                        row['sources']=[row['source']];papers[key]=row;new_count+=1
                    if row.get('arxiv_id'): by_arxiv[row['arxiv_id']]=key
                    by_url[row['url']]=key
            statuses.append(status)
            print(f'{name}: {len(rows)} papers' if not error else f'{name}: {error}',flush=True)
    # Retain conference records. RSS-only preprints are kept for 120 days.
    cutoff=(NOW-timedelta(days=120)).date().isoformat()
    rows=[]
    for p in papers.values():
        if p['venues']==['arXiv'] and p.get('published','')<cutoff: continue
        text=p['title']+' '+p.get('abstract','')
        p['topics']=[topic for topic,pattern in TOPICS.items() if re.search(pattern,text,re.I)] or ['Other']
        rows.append(p)
    if not rows: raise RuntimeError('No paper data available; refusing to publish an empty feed')
    rows.sort(key=lambda p:(p.get('published') or str(p['year'])+'-01-01',p['title']),reverse=True)
    result={'updated_at':STAMP,'papers':rows,'sources':sorted(statuses,key=lambda s:next(i for i,v in enumerate(SOURCES) if v[0]==s['name'])),
            'new_this_run':new_count,'topic_method':'제목·초록 키워드 기반 자동 분류. 중요도나 논문 품질 평가가 아닙니다.'}
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf-8');tmp.replace(path)
    print(f'Total: {len(rows)} papers; new: {new_count}',flush=True)

if __name__=='__main__': main()
