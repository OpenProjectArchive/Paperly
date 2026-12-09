import gzip, json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
feed=json.loads((ROOT/'data'/'feed.json').read_text(encoding='utf-8'))
require=lambda c:None if c else (_ for _ in ()).throw(ValueError('Invalid paper data'))
ids=set()
for p in feed['papers']:
    require(bool(p.get('title')) and p.get('url','').startswith(('https://','http://')))
    require(p['id'] not in ids);ids.add(p['id'])
out=ROOT/'dist';(out/'data'/'abstracts').mkdir(parents=True,exist_ok=True)
chunks={}
index=[]
for p in feed['papers']:
    item={k:p[k] for k in ['id','title','url','venues','year','authors','published','date_label','topics','pdf','conference_url','first_seen','change'] if k in p}
    item['authors']=p['authors'][:6]
    item['preview']=p.get('abstract','')[:230] if p['source']=='arXiv' else ''
    index.append(item)
    if p.get('abstract'):chunks.setdefault(p['id'][:2],{})[p['id']]=p['abstract']
full={**feed,'papers':index}
for key,chunk in chunks.items():
    (out/'data'/'abstracts'/f'{key}.json').write_text(json.dumps(chunk,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
(out/'data'/'index.json').write_text(json.dumps(full,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
with (out/'data'/'state.json.gz').open('wb') as state_file:
    state_file.write(gzip.compress(json.dumps(feed,ensure_ascii=False,separators=(',',':')).encode('utf-8'),mtime=0))
initial={**full,'papers':index[:45],'loading':len(index)>45}
# Only initial papers and metadata are embedded; full abstracts load on demand.
initial.pop('new_this_run',None)
html=(ROOT/'site'/'template.html').read_text(encoding='utf-8')
script=(ROOT/'site'/'app.js').read_text(encoding='utf-8')
style=(ROOT/'site'/'styles.css').read_text(encoding='utf-8')
html=html.replace('__STYLE__',style).replace('__SCRIPT__',script).replace('__INITIAL__',json.dumps(initial,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c'))
require('__INITIAL__' not in html)
(out/'index.html').write_text(html,encoding='utf-8')
(out/'.nojekyll').write_text('',encoding='utf-8')
print(f'Built Paperly: {len(index)} papers, {len(chunks)} abstract chunks')
