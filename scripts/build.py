"""Build year-sharded paper indexes and an explicit coverage manifest."""
import gzip, json
from collections import defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
feed=json.loads((ROOT/'data'/'feed.json').read_text(encoding='utf-8'))
out=ROOT/'dist';(out/'data'/'library').mkdir(parents=True,exist_ok=True);(out/'data'/'abstracts').mkdir(exist_ok=True)
def dump(path,value): path.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
years=defaultdict(list);abstracts=defaultdict(dict);preprints=[];ids=set();venue_stats=defaultdict(lambda:defaultdict(int));venue_main_stats=defaultdict(lambda:defaultdict(int));track_stats=defaultdict(int)
for paper in feed['papers']:
    if paper['id'] in ids or not paper.get('title') or not paper.get('url','').startswith(('https://','http://')): raise ValueError('Invalid paper identity')
    ids.add(paper['id'])
    publications=[r for r in paper.get('publications',[]) if r.get('evidence') in ['official-proceedings','publisher-metadata']]
    item={key:paper[key] for key in ['id','title','url','venues','year','published','date_label','topics','pdf','conference_url','first_seen','change','arxiv_id','doi'] if key in paper}
    item.update(publications=publications,authors=paper.get('authors',[]),author_count=len(paper.get('authors',[])))
    abstracts[paper['id'][:2]][paper['id']]={'abstract':paper.get('abstract',''),'authors':paper.get('authors',[])}
    for year in set(r['year'] for r in publications): years[year].append(item)
    for record in publications:
        venue_stats[record['venue']][str(record['year'])]+=1
        track_stats[record['track']]+=1
        if record['track']=='Main': venue_main_stats[record['venue']][str(record['year'])]+=1
    if paper.get('arxiv_id') and not publications: preprints.append(item)
for year,items in years.items():
    items.sort(key=lambda p:(next((r['venue'] for r in p['publications'] if r['year']==year),''),p['title']))
    dump(out/'data'/'library'/f'{year}.json',items)
preprints.sort(key=lambda p:(p.get('published',''),p.get('change')=='new',p['title']),reverse=True)
dump(out/'data'/'preprints.json',preprints)
for prefix,chunk in abstracts.items():dump(out/'data'/'abstracts'/f'{prefix}.json',chunk)
latest=max(years) if years else None
if latest is None:raise ValueError('No provenance-backed conference papers; refusing to publish an unverified library')
manifest={key:feed.get(key) for key in ['schema_version','archive_start','updated_at','sources','collections','topic_method']}
manifest.update(latest_year=latest,years=sorted(years,reverse=True),year_counts={str(y):len(items) for y,items in years.items()},
                venue_counts=dict(venue_stats),venue_main_counts=dict(venue_main_stats),track_counts=dict(track_stats),preprint_count=len(preprints),
                conference_count=len({p['id'] for items in years.values() for p in items}),
                unverified_count=sum(not p.get('publications') and not p.get('arxiv_id') for p in feed['papers']))
dump(out/'data'/'catalog.json',manifest)
with (out/'data'/'state.json.gz').open('wb') as state_file:state_file.write(gzip.compress(json.dumps(feed,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
# Initial render contains the default year's verified main-conference papers.
initial=[p for p in years[latest] if any(r['year']==latest and r['track']=='Main' for r in p['publications'])][:30]
html=(ROOT/'site'/'template.html').read_text(encoding='utf-8')
scripts=(ROOT/'site'/'library.js').read_text(encoding='utf-8')+'\n'+(ROOT/'site'/'app.js').read_text(encoding='utf-8')
html=html.replace('__STYLE__',(ROOT/'site'/'styles.css').read_text(encoding='utf-8')).replace('__SCRIPT__',scripts)
html=html.replace('__INITIAL__',json.dumps({'catalog':manifest,'papers':initial},ensure_ascii=False,separators=(',',':')).replace('<','\\u003c'))
if '__INITIAL__' in html:raise ValueError('Missing initial data')
(out/'index.html').write_text(html,encoding='utf-8');(out/'.nojekyll').write_text('',encoding='utf-8')
print(f'Built archive: {manifest["conference_count"]} conference works across {len(years)} years; {len(preprints)} preprints')
