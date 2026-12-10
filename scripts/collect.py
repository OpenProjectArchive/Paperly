"""Collect public paper metadata. Failure never removes an existing source's papers."""
from __future__ import annotations
import gzip, hashlib, json, os, re, time, unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET
import threading
from contextlib import nullcontext
from functools import lru_cache
from urllib.parse import urlencode
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc)
STAMP = NOW.isoformat(timespec='seconds')
YEAR = NOW.year
BATCH = int(os.environ.get('PAPERLY_BATCH', '150'))
ARCHIVE_START = int(os.environ.get('PAPERLY_ARCHIVE_START', '2020'))
ARCHIVE_BATCH = int(os.environ.get('PAPERLY_ARCHIVE_BATCH', '8'))
COLLECTOR_VERSION = 9
CROSSREF_LOCK = threading.Lock()
UA = 'Paperly/1.0 (+https://github.com/OpenProjectArchive/Paperly; public metadata reader)'
TOPICS = {
 'LLM': r'\b(llms?|language models?|reasoning|retrieval.augmented|agentic|chatbot|instruction.tun|chain.of.thought)\b',
 'VLM': r'\b(vlms?|vision.language|visual.language|image.text|text.image|visual question answering|image captioning|video.language|visual grounding)\b',
 'Audio': r'\b(speech|audio|acoustic|asr|text.to.speech|speaker|spoken language|music generation|sound event|speech recognition|speech synthesis)\b',
 'Multimodal': r'\b(multimodal|multi.modal|vision.language|audio.visual|cross.modal)\b',
 'Learning': r'\b(reinforcement learning|representation learning|self.supervised|optimization|generalization|continual learning|fine.tuning|alignment)\b',
 'Robotics': r'\b(robot|robotics|robotic|embodied|manipulation|navigation|locomotion)\b',
 'AI4Science': r'\b(ai for science|scientific discovery|scientific machine learning|molecul\w*|protein\w*|drug discovery|materials? discovery|materials? design|quantum|climate|weather forecast\w*|fluid dynamics|partial differential equations?|physics.informed|chemical|chemistry|genomic\w*)\b',
 'NeuroAI': r'\b(eeg|fmri|meg|brain|neural decoding|brain.computer|electroencephal\w*|neuroimaging|neuroscience|spiking neural|neural population|cortical|connectom\w*)\b',
}

def classify_topics(title, abstract=''):
    text=title+' '+abstract
    return [topic for topic,pattern in TOPICS.items() if re.search(pattern,text,re.I)] or ['Other']


@lru_cache(maxsize=160)
def get(url):
    for attempt in range(3):
        with CROSSREF_LOCK if 'api.crossref.org/' in url else nullcontext():
            r = requests.get(url, headers={'User-Agent': UA}, timeout=(10, 35))
            if 'api.crossref.org/' in url: time.sleep(1)
        if r.status_code not in (429,500,502,503,504) or attempt==2: break
        retry=r.headers.get('Retry-After','')
        time.sleep(min(30,int(retry)) if retry.isdigit() else 3*(attempt+1))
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

def same_authorship(a,b):
    def names(p):
        return {title_key(name) for group in p.get('authors',[]) for name in group.split(',') if len(title_key(name))>=6}
    left,right=names(a),names(b)
    return bool(left and right and len(left&right)>=min(2,len(left),len(right)))

def status_for(records,arxiv_id=None):
    if any(r.get('evidence') in ['official-proceedings','publisher-metadata'] for r in records):return 'proceedings'
    if any(r.get('evidence')=='official-program' for r in records):return 'accepted'
    return 'preprint' if arxiv_id else 'unverified'


def paper(title, url, source, venue, year, authors=None, abstract='', date='', pdf='', precision='day', track='Main', collection_url='', **extra):
    if not title or len(title) < 5:
        return None
    if date and not re.match(r'^\d{4}-\d{2}-\d{2}',date):
        date = ''
    record = dict(title=clean(title), url=url, source=source, venues=[venue], year=int(year),
                authors=authors or [], abstract=clean(abstract), published=date[:10],
                date_precision=precision if date else 'year', pdf=pdf,
                first_seen=STAMP, last_seen=STAMP, **extra)
    record['publications'] = [] if source == 'arXiv' else [{
        'venue':venue, 'year':int(year), 'track':track, 'url':url,
        'collection_url':collection_url or url, 'evidence':'official-proceedings',
    }]
    record['publication_status']='proceedings' if record['publications'] else 'preprint'
    return record

def rss():
    result=[]
    for category in ['cs.AI','cs.CL','cs.CV','cs.LG','cs.RO','cs.SD','eess.AS','q-bio.NC']:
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
    return result, {'scope':'cs.AI · cs.CL · cs.CV · cs.LG · cs.RO · cs.SD · eess.AS · q-bio.NC의 공개 RSS. 휴일에는 새 알림이 없을 수 있습니다.'}

def iclr_archive(year):
    found=[]
    if year==2020:
        url='https://iclr.cc/virtual_2020/papers.json'
        notes=json.loads(get(url))
        for note in notes:
            content=note.get('content',{})
            title=content.get('title','')
            authorlist=content.get('authors',[])
            if isinstance(authorlist,str): authorlist=[authorlist]
            forum=note.get('id')
            href='https://openreview.net/forum?id='+forum if forum else 'https://iclr.cc/virtual_2020/papers.html'
            row=paper(title,href,'ICLR','ICLR',year,authorlist,content.get('abstract',''),precision='year',collection_url='https://iclr.cc/virtual_2020/papers.html')
            if row: found.append(row)
    else:
        url=f'https://iclr.cc/Downloads/{year}'
        soup=BeautifulSoup(get(url),'html.parser')
        seen=set()
        for a in soup.select('a[href]'):
            if not re.match(r'/virtual/'+str(year)+r'/poster/\d+/?$',a['href']): continue
            href=urljoin('https://iclr.cc',a['href'])
            if href in seen: continue
            seen.add(href)
            row=paper(a.get_text(' ',strip=True),href,'ICLR','ICLR',year,precision='year',collection_url=url)
            if row: found.append(row)
    if not found: raise LookupError('해당 연도의 ICLR 공식 프로그램에서 논문을 확인하지 못했습니다')
    return found,{'year':year,'collection_url':url,'coverage':'index','scope':f'ICLR {year} 공식 공개 프로그램의 논문 목록. 워크숍·초청강연을 제외하며 없는 저자·초록은 추정하지 않습니다.'}

def official_program(venue,year,host):
    """Read the public program and its own linked JSON, not guessed proceedings URLs."""
    index=f'{host}/virtual/{year}/papers.html'
    try:html=get(index)
    except requests.HTTPError as error:
        if error.response is not None and error.response.status_code in (404,410):raise LookupError(f'{venue} {year}: program index could not be verified at {index}') from error
        raise
    soup=BeautifulSoup(html,'html.parser')
    title=soup.title.get_text(' ',strip=True) if soup.title else ''
    if not re.search(re.escape(venue)+r'\s+'+str(year)+r'\s+Papers',title,re.I):
        raise LookupError(f'{venue} {year}: official program year could not be verified at {index}')
    scripts='\n'.join(tag.get_text() for tag in soup.select('script:not([src])'))
    paths=re.findall(r'''['"]([^'"]*'''+re.escape(venue.lower())+'-'+str(year)+r'''[^'"]*\.json)['"]''',scripts)
    program_path=next((x for x in paths if 'orals-posters' in x),None)
    abstract_path=next((x for x in paths if 'abstracts' in x),None)
    if not program_path:raise LookupError(f'{venue} {year}: the program data link could not be located at {index}')
    data_url=urljoin(host,program_path)
    data=json.loads(get(data_url))
    events=data.get('results',[])
    if data.get('next') or int(data.get('count',len(events)))!=len(events):
        raise RuntimeError('Official program response is incomplete; refusing to report a complete index')
    abstracts=json.loads(get(urljoin(host,abstract_path))) if abstract_path else {}
    rows={};accepted_events=0
    for event in events:
        if not event.get('visible',True):continue
        href=event.get('virtualsite_url','')
        if not re.match(r'/virtual/'+str(year)+r'/(?:loc/[^/]+/)?(?:poster|oral)/\d+/?$',href):continue
        if not str(event.get('decision','')).lower().startswith('accept'):continue
        source=event.get('sourceurl','') or ''
        track='Unspecified'
        if source==(f'https://openreview.net/group?id=NeurIPS.cc/{year}/Conference' if venue=='NeurIPS' else f'https://openreview.net/group?id=thecvf.com/ECCV/{year}/Conference'):track='Main'
        elif source==f'https://openreview.net/group?id=NeurIPS.cc/{year}/Evaluations_and_Datasets_Track':track='Evaluations & Datasets'
        elif source==f'https://openreview.net/group?id=NeurIPS.cc/{year}/Position_Paper_Track':track='Position'
        elif source.startswith('journal-track/'):track='Journal'
        elif source==f'mlrc-{year}':track='Reproducibility'
        elif source==f'neurips{year}-bridging-the-future':track='Bridging the Future'
        review=event.get('paper_url') or ''
        key=review if review.startswith('https://openreview.net/forum?id=') else source+':'+str(event.get('sourceid') or event['id'])
        # Multiple locations and oral/poster sessions are one work in the same track.
        key=(key,track)
        accepted_events+=1
        media=event.get('eventmedia',[])
        images=[m for m in media if m.get('type')=='Poster' and str(m.get('file','')).lower().endswith(('.png','.jpg','.jpeg','.webp'))]
        full=next((m['file'] for m in images if m.get('visible') and m.get('detailed_kind')!='thumb'),'')
        thumb=next((m['file'] for m in images if m.get('detailed_kind')=='thumb'),full)
        row=paper(event.get('name',''),urljoin(host,href),venue,venue,year,
                  [a['fullname'] for a in event.get('authors',[]) if a.get('fullname')],
                  abstracts.get(str(event['id']),''),pdf=event.get('paper_pdf_url') or '',precision='year',track=track,collection_url=index,
                  review_url=review,preview_url=urljoin(host,thumb) if thumb else '',preview_full_url=urljoin(host,full) if full else '',preview_kind='poster' if full else '')
        if not row:continue
        row['publication_status']='accepted'
        row['publications'][0].update(evidence='official-program',review_url=review,program_url=row['url'])
        previous=rows.get(key)
        if previous is None or ('/poster/' in href and '/poster/' not in previous['url']) or (row.get('preview_url') and not previous.get('preview_url')):
            rows[key]=row
    if not rows:raise LookupError(f'{venue} {year}: no accepted program records could be verified')
    return list(rows.values()),{'year':year,'collection_url':index,'data_url':data_url,'coverage':'index','listed_count':len(rows),
        'event_count':len(events),'accepted_event_count':accepted_events,
        'scope':f'{venue} {year} official accepted-paper program. Track is read from the explicit source group; repeated oral/poster/location events are deduplicated. This is program evidence, not a proceedings publication claim.'}

def neurips_program(year):
    return official_program('NeurIPS',year,'https://neurips.cc')

def eccv_program(year):
    rows,info=official_program('ECCV',year,'https://eccv.ecva.net')
    accepted_url=f'https://eccv.ecva.net/Conferences/{year}/AcceptedPapers'
    accepted=BeautifulSoup(get(accepted_url),'html.parser')
    urls={urljoin('https://eccv.ecva.net',a['href']) for a in accepted.select('a[href]') if re.fullmatch(r'/virtual/'+str(year)+r'/poster/\d+',a['href'])}
    actual={p['url'] for p in rows}
    if not urls or urls!=actual:raise RuntimeError('ECCV accepted list and program do not agree; completeness is not established')
    info.update(accepted_list_url=accepted_url,scope=f'ECCV {year} official accepted-paper list and program agree. Publisher checks may still apply; official-program evidence is distinct from proceedings publication.')
    return rows,info


def proceedings(host, venue, existing, requested_year=None):
    home=BeautifulSoup(get(host),'html.parser')
    choices=[]
    for a in home.select('a[href]'):
        href=a['href']
        match=re.search(r'/paper_files/paper/(20\d{2})(?:/[^?#]+)?/?$',href)
        label=a.get_text(' ',strip=True).casefold()
        if match and 'creative ai' not in label:
            choices.append((int(match.group(1)),int('main conference' in label),urljoin(host,href)))
    if requested_year is not None: choices=[c for c in choices if c[0]==requested_year]
    if not choices:
        if venue=='NeurIPS': return neurips_program(requested_year or YEAR)
        if venue=='ICLR' and requested_year is not None and 2020<=requested_year<=2023: return iclr_archive(requested_year)
        raise LookupError('해당 연도의 공식 논문 목록이 공개되어 있지 않습니다')
    if venue=='NeurIPS' and requested_year is None and max(c[0] for c in choices)<YEAR:
        try:return neurips_program(YEAR)
        except LookupError:pass
    year,_,url=max(choices)
    soup=BeautifulSoup(get(url),'html.parser')
    links=[a for a in soup.select('a[href]') if re.search(r'Abstract[^/]*\.html',a['href'],re.I)]
    found=[]
    for a in links:
        href=urljoin(url+'/',a['href'])
        par=a.find_parent('li') or a.parent
        authors=par.find('i') if par else None
        found.append(paper(a.get_text(' ',strip=True),href,venue,venue,year,
                           [authors.get_text(' ',strip=True)] if authors else [],precision='year',collection_url=url))
    found=[p for p in found if p]
    # Retrieve abstracts for a small rotating batch; index all titles immediately.
    pending=[p for p in found if not existing.get(p['url'],{}).get('abstract')][:min(BATCH,35)] if requested_year is None else []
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
    return found, {'year':year,'collection_url':url,'coverage':'index','scope':f'{year}년 공식 Proceedings 본 학회 목록. 초록은 순차 보강하며 개별 공개일이 없으면 연도만 표시합니다.'}

def pmlr(requested_year=None):
    home='https://proceedings.mlr.press/'
    soup=BeautifulSoup(get(home),'html.parser')
    links=[a for a in soup.select('li a[href]') if re.search(r'Proceedings of ICML\s+20\d{2}',a.find_parent('li').get_text(' ',strip=True))]
    links=[a for a in links if not re.search(r'workshop|symposium|tutorial|challenge',a.find_parent('li').get_text(' ',strip=True),re.I)]
    if requested_year is not None:
        links=[a for a in links if re.search(r'ICML\s+'+str(requested_year)+r'\b',a.find_parent('li').get_text(' ',strip=True))]
    if not links: raise LookupError('해당 연도의 ICML 공식 목록이 없습니다')
    a=links[0];year=int(re.search(r'ICML\s+(20\d{2})',a.find_parent('li').get_text(' ',strip=True)).group(1))
    url=urljoin(home,a['href']);soup=BeautifulSoup(get(url),'html.parser');found=[]
    for item in soup.select('.paper'):
        title=item.select_one('.title');authors=item.select_one('.authors')
        a=item.select_one('.links a[href$=".html"]')
        pdf=item.find('a',href=re.compile(r'\.pdf(?:\?|$)'))
        if a and title:
            found.append(paper(title.get_text(' ',strip=True),urljoin(url,a['href']),'PMLR','ICML',year,
                         [authors.get_text(' ',strip=True)] if authors else [],pdf=pdf['href'] if pdf else '',precision='year',collection_url=url))
    return found, {'year':year,'collection_url':url,'coverage':'index','scope':f'ICML {year} 공식 PMLR 목록. 개별 공개일이 없으면 연도로 표시합니다.'}

def acl(venue, requested_year=None):
    root=None;year=YEAR
    for candidate in ([requested_year] if requested_year is not None else [YEAR,YEAR-1]):
        url=f'https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/{candidate}.{venue.lower()}.xml'
        try:
            root=ET.fromstring(get(url));year=candidate;break
        except requests.HTTPError as e:
            if e.response.status_code!=404: raise
    if root is None: raise LookupError('해당 연도의 공식 Anthology 메타데이터가 없습니다')
    found=[]
    for volume in root.findall('volume'):
        vid=volume.get('id');meta=volume.find('meta');book=plain(meta.find('booktitle')) if meta is not None else ''
        track=('Findings' if 'findings' in book.lower() else 'Workshop' if 'workshop' in book.lower() else
               'Industry' if 'industry' in book.lower() else 'Demo' if 'demonstration' in book.lower() else
               'Tutorial' if 'tutorial' in book.lower() else 'Main')
        for p in volume.findall('paper'):
            if p.get('id')=='0': continue
            pid=f'{year}.{venue.lower()}-{vid}.{p.get("id")}'
            title=plain(p.find('title'));authors=[plain(a) for a in p.findall('author')]
            # Anthology author first/last names are distinct XML elements.
            authors=[' '.join(filter(None,[plain(a.find('first')),plain(a.find('last'))])) for a in p.findall('author')]
            abstract=plain(p.find('abstract'))
            url='https://aclanthology.org/'+pid+'/'
            found.append(paper(title,url,venue,venue,year,authors,abstract,pdf=url[:-1]+'.pdf',precision='year',track=track,doi=plain(p.find('doi')),collection_url=f'https://aclanthology.org/events/{venue.lower()}-{year}/'))
    return [p for p in found if p], {'year':year,'collection_url':f'https://aclanthology.org/events/{venue.lower()}-{year}/','coverage':'index','scope':f'{year}년 ACL Anthology 공식 XML. 본 학회·산업·데모·워크숍·튜토리얼 트랙을 구분합니다.'}

def cvf(venue, requested_year=None):
    host='https://openaccess.thecvf.com/'
    soup=BeautifulSoup(get(host+'menu'),'html.parser');choices=[]
    for a in soup.select('a[href]'):
        href=a['href'].strip('/')
        match=re.fullmatch(venue+r'(20\d{2})(?:\.py)?',href)
        if match: choices.append((int(match.group(1)),urljoin(host,href+'?day=all')))
    if requested_year is not None: choices=[c for c in choices if c[0]==requested_year]
    if not choices: raise LookupError('해당 연도의 CVF 공식 목록이 없습니다')
    year,url=max(choices);soup=BeautifulSoup(get(url),'html.parser');found=[]
    paper_links=list(soup.select('.ptitle a[href]'))
    if not paper_links:
        # Older CVF editions do not accept ?day=all. Follow the real dated links.
        index_url=url.split('?')[0]
        soup=BeautifulSoup(get(index_url),'html.parser')
        paper_links=list(soup.select('.ptitle a[href]'))
        if not paper_links:
            days={urljoin(index_url,a['href']) for a in soup.select('a[href]') if re.search(r'[?&]day=\d{4}-\d{2}-\d{2}',a['href'])}
            for day in sorted(days): paper_links.extend(BeautifulSoup(get(day),'html.parser').select('.ptitle a[href]'))
        url=index_url
    seen=set()
    for a in paper_links:
        if a['href'] in seen: continue
        seen.add(a['href'])
        found.append(paper(a.get_text(' ',strip=True),urljoin(url,a['href']),venue,venue,year,precision='year',collection_url=url))
    return [p for p in found if p], {'year':year,'collection_url':url,'coverage':'index','scope':f'{year}년 CVF Open Access 본 학회 제목 목록. 워크숍과 Findings는 포함하지 않습니다.'}

def ecva(requested_year=None):
    url='https://www.ecva.net/papers.php';soup=BeautifulSoup(get(url),'html.parser');found=[]
    for a in soup.select('a[href]'):
        match=re.search(r'eccv_(20\d{2})/.*/html/',a['href'],re.I)
        if match:
            found.append(paper(a.get_text(' ',strip=True),urljoin(url,a['href']),'ECCV','ECCV',int(match.group(1)),precision='year',collection_url=url))
    if not found: raise RuntimeError('ECVA 논문 목록을 찾지 못했습니다')
    latest=requested_year if requested_year is not None else max(p['year'] for p in found)
    if requested_year is None and latest<YEAR and YEAR%2==0:
        try:return eccv_program(YEAR)
        except LookupError:pass
    selected=[p for p in found if p['year']==latest]
    if not selected:return eccv_program(latest)
    return selected, {'year':latest,'collection_url':url,'coverage':'index','scope':f'ECVA의 {latest}년 ECCV 공식 목록.'}

def aaai(requested_year=None):
    # Publisher-deposited metadata for the exact AAAI Proceedings ISSN.
    # This avoids treating a short recent RSS feed as a full annual volume.
    year=requested_year or YEAR
    base='https://api.crossref.org/journals/2374-3468/works'
    cursor='*';found=[];total=None
    while True:
        url=base+'?'+urlencode({'filter':f'from-pub-date:{year}-01-01,until-pub-date:{year}-12-31','rows':1000,'cursor':cursor,
            'select':'DOI,title,author,published,abstract,URL,container-title,volume,issue'})
        message=json.loads(get(url))['message'];total=message['total-results'];items=message['items']
        if not items: break
        for item in items:
            if 'Proceedings of the AAAI Conference on Artificial Intelligence' not in item.get('container-title',[]): continue
            title=clean(' '.join(item.get('title',[])))
            authors=[clean(a.get('given','')+' '+a.get('family','')) for a in item.get('author',[])]
            parts=item.get('published',{}).get('date-parts',[[]])[0]
            date='-'.join([str(parts[0]),f'{parts[1]:02}',f'{parts[2]:02}']) if len(parts)>=3 else ''
            doi=item.get('DOI','');abstract=BeautifulSoup(item.get('abstract',''),'html.parser').get_text(' ',strip=True)
            track='Student Abstract' if '(Student Abstract)' in title else 'Unspecified'
            row=paper(title,'https://doi.org/'+doi,'AAAI','AAAI',year,authors,abstract,date,track=track,collection_url=base,doi=doi)
            if row:
                row['publications'][0]['evidence']='publisher-metadata'
                found.append(row)
        next_cursor=message.get('next-cursor')
        if len(items)<1000 or not next_cursor or next_cursor==cursor: break
        cursor=next_cursor;time.sleep(1)
    if not found: raise LookupError('해당 연도의 AAAI 출판사 등록 메타데이터가 없습니다')
    return found,{'year':year,'collection_url':base,'coverage':'index' if len(found)==total else 'partial','listed_count':total,
                  'scope':f'AAAI Proceedings {year}년 출판사 등록 Crossref 메타데이터. 본 학회/특별 트랙을 확인할 수 없는 항목은 트랙 미확인으로 표시합니다.'}

SOURCES=[('arXiv','https://arxiv.org/',rss),
 ('NeurIPS','https://proceedings.neurips.cc/',None),('ICLR','https://proceedings.iclr.cc/',None),
 ('PMLR','https://proceedings.mlr.press/',pmlr),('CVPR','https://openaccess.thecvf.com/',lambda y=None:cvf('CVPR',y)),
 ('ICCV','https://openaccess.thecvf.com/',lambda y=None:cvf('ICCV',y)),('ECCV','https://www.ecva.net/papers.php',ecva),
 ('ACL','https://aclanthology.org/',lambda y=None:acl('ACL',y)),('EMNLP','https://aclanthology.org/',lambda y=None:acl('EMNLP',y)),
 ('NAACL','https://aclanthology.org/',lambda y=None:acl('NAACL',y)),('AAAI','https://ojs.aaai.org/index.php/AAAI',aaai)]

def merge_paper(old,new):
    result=dict(old)
    if new.get('abstract') and new.get('abstract')!=old.get('abstract'): result['abstract']=new['abstract']
    if new.get('pdf'): result['pdf']=new['pdf']
    for key in ['authors','arxiv_id','doi','categories','track','review_url','preview_url','preview_full_url','preview_kind']:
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
    publications={tuple(r.get(k) for k in ['venue','year','track','url']):r for r in old.get('publications',[])+new.get('publications',[])}
    result['publications']=list(publications.values())
    result['publication_status']=status_for(list(publications.values()),result.get('arxiv_id'))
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
        r=requests.get('https://openprojectarchive.github.io/Paperly/data/state.json.gz',headers={'User-Agent':UA},timeout=(10,120))
        if r.status_code!=404:
            r.raise_for_status();previous=json.loads(gzip.decompress(r.content))
            if not previous.get('papers'): raise RuntimeError('Archive snapshot is empty; refusing to replace existing history')
    papers={p['id']:p for p in previous['papers']}
    by_title={}
    for key,p in papers.items(): by_title.setdefault(title_key(p['title']),[]).append(key)
    by_arxiv={p['arxiv_id']:key for key,p in papers.items() if p.get('arxiv_id')}
    by_url={url:key for key,p in papers.items() for url in [p['url'],p.get('review_url')]+[r['url'] for r in p.get('publications',[])] if url}
    by_doi={p['doi'].casefold():key for key,p in papers.items() if p.get('doi')}
    prior_sources={s['name']:s for s in previous['sources']}
    collections={c['id']:c for c in previous.get('collections',[])}
    audit_path=ROOT/'data'/'edition-audit.json'
    if audit_path.exists():
        for audited in json.loads(audit_path.read_text(encoding='utf-8')):
            if collections.get(audited['id'],{}).get('status') not in ['indexed','partial']:collections[audited['id']]={**audited,'collector_version':COLLECTOR_VERSION}
    statuses=[];new_count=0
    def absorb(rows):
        nonlocal new_count
        for row in rows:
            key=by_arxiv.get(row.get('arxiv_id')) or by_doi.get(row.get('doi','').casefold()) or by_url.get(row.get('review_url')) or by_url.get(row['url'])
            if key is None:
                key=next((candidate for candidate in by_title.get(title_key(row['title']),[]) if same_authorship(papers[candidate],row)),None)
            if key in papers: papers[key]=merge_paper(papers[key],row)
            else:
                key=hashlib.sha256((row['source']+':'+row['url']).encode()).hexdigest()[:18]
                row['id']=key
                row['sources']=[row['source']];papers[key]=row;new_count+=1
                by_title.setdefault(title_key(row['title']),[]).append(key)
            if row.get('arxiv_id'): by_arxiv[row['arxiv_id']]=key
            if row.get('doi'): by_doi[row['doi'].casefold()]=key
            by_url[row['url']]=key
            if row.get('review_url'):by_url[row['review_url']]=key
    def register(source, rows, info, error, requested_year=None, unavailable=False):
        name,url,_=source
        if name=='arXiv': return
        year=info.get('year',requested_year)
        if year is None: return
        key=f'{name}:{year}'
        item={**collections.get(key,{}),'id':key,'source':name,'venue':'ICML' if name=='PMLR' else name,'year':year,'checked_at':STAMP,'collector_version':COLLECTOR_VERSION}
        if error:
            item.update(status='unavailable' if unavailable else 'error',error=error)
        else:
            old_url=collections.get(key,{}).get('collection_url')
            new_url=info.get('collection_url',url)
            if info.get('coverage')=='index' and old_url and old_url!=new_url and urlsplit(old_url).netloc==urlsplit(new_url).netloc:
                official_urls={r['url'] for p in rows for r in p.get('publications',[])}
                for work in papers.values():
                    for record in work.get('publications',[]):
                        if record.get('evidence')=='official-proceedings' and record['venue']==item['venue'] and record['year']==year and record.get('collection_url')==old_url and record['url'] not in official_urls:
                            record['evidence']='needs-review'
            item.update(status='indexed' if info.get('coverage')=='index' else 'partial',error='',last_success=STAMP,
                        listed_count=info.get('listed_count',len(rows)),collection_url=info.get('collection_url',url),scope=info.get('scope',''))
        collections[key]=item
    def collect(source, requested_year=None):
        name,url,fn=source
        try:
            if name in ['NeurIPS','ICLR']:
                rows,info=proceedings(url,name,existing_snapshot,requested_year)
            elif name=='arXiv': rows,info=fn()
            else: rows,info=fn(requested_year)
            if not rows: raise RuntimeError('공개 목록에서 논문을 읽지 못했습니다')
            return source,rows,info,None,False
        except Exception as e:
            message=str(e)
            if '403' in message or '429' in message or '접근 제한' in message: message='공식 출처가 자동 접근을 제한했습니다. 다음 실행에서 재시도합니다.'
            return source,[],{},message[:240],isinstance(e,LookupError)
    # Workers read a stable index while the coordinator merges completed batches.
    existing_snapshot={u:p for p in papers.values() for u in [p['url']]+[r['url'] for r in p.get('publications',[])]}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for f in as_completed([pool.submit(collect,s) for s in SOURCES]):
            source,rows,info,error,unavailable=f.result();name,url,_=source
            status={**prior_sources.get(name,{}),'name':name,'url':url,'checked_at':STAMP}
            if error:
                status.update(status='error',error=error)
            else:
                status.update(status='ok',error='',last_success=STAMP,indexed=len(rows),**info)
                absorb(rows)
            register(source,rows,info,error,unavailable=unavailable)
            statuses.append(status)
            print(f'{name}: {len(rows)} papers' if not error else f'{name}: {error}',flush=True)
    # Historical editions are an explicit resumable queue, never a fake completeness claim.
    jobs=[]
    for year in range(ARCHIVE_START,YEAR+1):
        for source in SOURCES:
            name=source[0]
            if name=='arXiv': continue
            item=collections.get(f'{name}:{year}')
            if item and item.get('status')=='not_scheduled':continue
            if item and item.get('collector_version',0)>=(7 if year<YEAR else COLLECTOR_VERSION) and item.get('status') in ['indexed','partial'] and item.get('last_success','')>(NOW-timedelta(days=30)).isoformat(): continue
            retry_after=30 if item and item.get('status')=='unavailable' and year<YEAR else 1
            if item and item.get('collector_version',0)>=COLLECTOR_VERSION and item.get('checked_at','')>(NOW-timedelta(days=retry_after)).isoformat(): continue
            jobs.append((source,year))
    existing_snapshot={u:p for p in papers.values() for u in [p['url']]+[r['url'] for r in p.get('publications',[])]}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(collect,s,y):(s,y) for s,y in jobs[:ARCHIVE_BATCH]}
        for f in as_completed(futures):
            source,year=futures[f];_,batch,info,error,unavailable=f.result()
            if not error: absorb(batch)
            register(source,batch,info,error,year,unavailable)
            print(f'Archive {source[0]} {year}: {len(batch)} papers'+(f' ({error})' if error else ''),flush=True)
    # Retain conference records. RSS-only preprints are kept for 120 days.
    cutoff=(NOW-timedelta(days=120)).date().isoformat()
    rows=[]
    for p in papers.values():
        active=[r for r in p.get('publications',[]) if r.get('evidence') in ['official-proceedings','official-program','publisher-metadata']]
        if not active and p.get('arxiv_id') and p.get('published','')<cutoff: continue
        p['publication_status']=status_for(active,p.get('arxiv_id'))
        text=p['title']+' '+p.get('abstract','')
        p['topics']=classify_topics(p['title'],p.get('abstract',''))
        rows.append(p)
    if not rows: raise RuntimeError('No paper data available; refusing to publish an empty feed')
    rows.sort(key=lambda p:(p.get('published') or str(p['year'])+'-01-01',p['title']),reverse=True)
    # Compare the saved publication links with each parsed source index.
    captured={}
    for p in rows:
        for pub in p.get('publications',[]):
            if pub.get('evidence') not in ['official-proceedings','official-program','publisher-metadata']: continue
            source='PMLR' if pub['venue']=='ICML' else pub['venue']
            collection_key=f'{source}:{pub["year"]}'
            current_collection=collections.get(collection_key,{}).get('collection_url')
            if current_collection and pub.get('collection_url')!=current_collection:continue
            captured.setdefault(collection_key,set()).add(pub['url'])
    for item in collections.values(): item['captured_count']=len(captured.get(item['id'],set()))
    for year in range(ARCHIVE_START,YEAR+1):
        for source in SOURCES:
            if source[0]!='arXiv':
                key=f'{source[0]}:{year}'
                collections.setdefault(key,{'id':key,'source':source[0],'venue':'ICML' if source[0]=='PMLR' else source[0],
                                            'year':year,'status':'pending','captured_count':0})
    result={'schema_version':2,'archive_start':ARCHIVE_START,'updated_at':STAMP,'papers':rows,'collections':list(collections.values()),
            'sources':sorted(statuses,key=lambda s:next(i for i,v in enumerate(SOURCES) if v[0]==s['name'])),
            'new_this_run':new_count,'topic_method':'제목·초록 키워드 기반 자동 분류. 중요도나 논문 품질 평가가 아닙니다.'}
    result.update(trending=previous.get('trending',[]),signals_status=previous.get('signals_status',{}))
    from signals import collect_signals
    collect_signals(result)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf-8');tmp.replace(path)
    print(f'Total: {len(rows)} papers; new: {new_count}',flush=True)

if __name__=='__main__': main()
