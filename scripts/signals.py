"""Collect attributed community signals; attention never establishes conference acceptance."""
import hashlib,json,re
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit
import requests

API='https://huggingface.co/api/daily_papers?sort=trending&limit=100'
PAGE='https://huggingface.co/papers/trending'

def collect_signals(feed,entries=None):
    import collect as c
    stamp=datetime.now(timezone.utc).isoformat(timespec='seconds')
    old={p.get('arxiv_id'):p for p in feed.get('trending',[])}
    try:
        if entries is None:
            response=requests.get(API,headers={'User-Agent':c.UA},timeout=(10,45));response.raise_for_status();entries=response.json()
        if not isinstance(entries,list) or not entries:raise ValueError('Empty or invalid community signal response')
        works=feed['papers'];by_id={p.get('arxiv_id'):p for p in works if p.get('arxiv_id')};by_title={}
        for p in works:by_title.setdefault(c.title_key(p['title']),[]).append(p)
        rows=[];seen=set()
        for rank,entry in enumerate(entries,1):
            data=entry.get('paper',{});pid=data.get('id','')
            if not re.fullmatch(r'\d{4}\.\d{4,5}',pid) or pid in seen:continue
            seen.add(pid)
            title=data.get('title') or entry.get('title','');authors=[a['name'] for a in data.get('authors',[]) if a.get('name')]
            row=c.paper(title,'https://arxiv.org/abs/'+pid,'arXiv','arXiv',int((data.get('publishedAt') or entry.get('publishedAt'))[:4]),authors,data.get('summary') or entry.get('summary',''),(data.get('publishedAt') or entry.get('publishedAt'))[:10],arxiv_id=pid)
            if not row:continue
            known=by_id.get(pid)
            if not known:known=next((p for p in by_title.get(c.title_key(title),[]) if c.same_authorship(p,row)),None)
            row.update(id=known['id'] if known else hashlib.sha256(('arXiv:'+row['url']).encode()).hexdigest()[:18],
                       publications=known.get('publications',[]) if known else [],sources=list(set((known or {}).get('sources',[])+['Hugging Face'])),
                       first_seen=(known or old.get(pid) or {}).get('first_seen',stamp),topics=c.classify_topics(title,row['abstract']))
            row['publication_status']=c.status_for(row['publications'],pid)
            media=entry.get('mediaUrls') or data.get('mediaUrls') or []
            video=next((u for u in media if isinstance(u,str) and u.startswith('https://') and urlsplit(u).path.lower().endswith(('.mp4','.webm'))),'')
            row.update(preview_url=entry.get('thumbnail') or '',preview_full_url=entry.get('thumbnail') or '',preview_video_url=video,preview_kind='demo' if video else 'paper',preview_source='Hugging Face')
            previous=old.get(pid,{}).get('signal',{});before=previous.get('rank') if previous.get('observed_at') and previous['observed_at']!=stamp else None
            row['signal']={'source':'Hugging Face','source_url':'https://huggingface.co/papers/'+pid,'rank':rank,'upvotes':data.get('upvotes',0),'github_stars':data.get('githubStars'),'observed_at':stamp,'previous_rank':before,'rank_change':before-rank if before is not None else None}
            rows.append(row)
        if not rows:raise ValueError('No valid arXiv identities in community signals')
        feed['trending']=rows
        feed['signals_status']={'status':'ok','checked_at':stamp,'updated_at':stamp,'source_url':PAGE,'api_url':API,'count':len(rows),'error':''}
    except (requests.RequestException,ValueError,KeyError,TypeError) as error:
        feed['signals_status']={**feed.get('signals_status',{}),'status':'error','checked_at':stamp,'error':str(error)[:220],'source_url':PAGE}
    return feed

if __name__=='__main__':
    path=Path(__file__).resolve().parents[1]/'data/feed.json'
    feed=json.loads(path.read_text(encoding='utf-8'));collect_signals(feed)
    path.write_text(json.dumps(feed,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    print(json.dumps(feed['signals_status']))
