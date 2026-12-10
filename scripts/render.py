"""Render bilingual UI from built data, without refetching or reindexing the archive."""
import json,re,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def render_site(manifest,initial,out):
    from fetch_katex import ensure_renderer
    ensure_renderer()
    template=(ROOT/'site'/'template.html').read_text(encoding='utf-8')
    shutil.copytree(ROOT/'site'/'vendor'/'katex',out/'assets'/'katex',dirs_exist_ok=True)
    scripts=(ROOT/'site'/'relevance.js').read_text(encoding='utf-8')+'\n'+(ROOT/'site'/'math.js').read_text(encoding='utf-8')+'\n'+(ROOT/'site'/'library.js').read_text(encoding='utf-8')+'\n'+(ROOT/'site'/'app.js').read_text(encoding='utf-8')
    translations=json.loads((ROOT/'site'/'en.json').read_text(encoding='utf-8'))
    pattern=re.compile('|'.join(re.escape(k) for k in sorted(translations,key=len,reverse=True)))
    def english(text):
        return pattern.sub(lambda match:translations[match.group()],text)

    def localized_manifest(locale):
        data=json.loads(json.dumps(manifest))
        if locale=='en':
            data['topic_method']='Keyword matching on titles and available abstracts; labels may be incomplete or incorrect.'
            for source in data['sources']:
                source['scope']=source['name']+(' official accepted-paper program. Main and associated tracks are verified separately; program evidence is distinct from proceedings publication.' if source.get('data_url') else ' public metadata. See the edition table for collection coverage.')
                if source.get('error'):source['error']='The source could not be collected. Existing records are preserved for a later retry.'
            for edition in data['collections']:
                edition['scope']=f"{edition['venue']} {edition['year']}: publication links checked against the source index. Track labels are retained only when confirmed."
                if edition.get('error'):edition['error']='The configured sources have not yet verified this edition.' if edition['status']=='unavailable' else 'Collection failed; a later run will retry.'
        return data

    signal_path=out/'data/trending.json'
    signal_data=json.loads(signal_path.read_text(encoding='utf-8')) if signal_path.exists() else {'papers':[]}
    for locale in ['en','ko']:
        page=template.replace('__STYLE__',(ROOT/'site'/'styles.css').read_text(encoding='utf-8')).replace('__SCRIPT__',scripts)
        if locale=='en':
            page=english(page).replace("'ko-KR'","'en-US'")
            remaining=re.findall(r'[^\n]{0,90}[가-힣][^\n]{0,90}',page)
            if remaining:raise ValueError('Untranslated interface text: '+repr(remaining))
        page=page.replace('__LANG__',locale).replace('__BASE__','../' if locale=='ko' else './').replace('__HOME__','ko/' if locale=='ko' else './')
        page=page.replace('__LANG_URL__','./' if locale=='ko' else 'ko/').replace('__OTHER_LANG__','en' if locale=='ko' else 'ko')
        page=page.replace('__LANG_LABEL__','Switch to English' if locale=='ko' else 'Read in Korean').replace('__LANG_NAME__','English' if locale=='ko' else 'Korean')
        if locale=='en' and re.search(r'[가-힣]',page):raise ValueError('Korean text remains in the completed English interface')
        page=page.replace('__INITIAL__',json.dumps({'catalog':localized_manifest(locale),'papers':initial,'trending':signal_data['papers'][:12]},ensure_ascii=False,separators=(',',':')).replace('<','\\u003c'))
        if '__INITIAL__' in page:raise ValueError('Missing initial data')
        target=out/'ko' if locale=='ko' else out
        target.mkdir(exist_ok=True)
        (target/'index.html').write_text(page,encoding='utf-8')
    (out/'.nojekyll').write_text('',encoding='utf-8')

if __name__=='__main__':
    out=ROOT/'dist'
    manifest=json.loads((out/'data/catalog.json').read_text(encoding='utf-8'))
    rows=json.loads((out/'data/library'/f"{manifest['latest_year']}.json").read_text(encoding='utf-8'))
    initial=[p for p in rows if any(r['year']==manifest['latest_year'] and r['track']=='Main' for r in p['publications'])][:30]
    render_site(manifest,initial,out)
    print('Rendered English and Korean reader interfaces')
