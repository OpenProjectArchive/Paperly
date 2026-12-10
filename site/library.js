(function(root){
  'use strict';
  const venues=['NeurIPS','ICLR','ICML','AAAI','CVPR','ICCV','ECCV','ACL','EMNLP','NAACL'];
  const records=p=>(p.publications||[]).filter(r=>venues.includes(r.venue)&&Number.isInteger(r.year)&&['official-proceedings','official-program','publisher-metadata'].includes(r.evidence)&&/^https?:\/\//.test(r.url||''));
  function publication(p,state={}){return records(p).filter(r=>(!state.venue||r.venue===state.venue)&&(!state.year||state.year==='all'||r.year===Number(state.year))&&(!state.track||state.track==='all'||r.track===state.track)).sort((a,b)=>b.year-a.year||Number(b.track==='Main')-Number(a.track==='Main'))[0]||null}
  function matches(p,state){
    const pubs=records(p),scope=state.view;
    if(scope==='feed'&&!publication(p,state))return false;
    if(scope==='preprints'&&(!p.arxiv_id||pubs.length))return false;
    if(scope==='preprints'&&state.change!=='all'&&p.change!==state.change)return false;
    if(scope==='saved'&&state.saved&&!state.saved.has(p.id))return false;
    const q=(state.q||'').toLocaleLowerCase().trim();
    if(q&&![p.title,...(typeof PaperlyMath!=='undefined'?[PaperlyMath.plain(p.title)]:[]),...(p.authors||[]),...(p.topics||[]),...(p.topics||[]).map(t=>state.topicNames?.[t]||t),...pubs.map(r=>r.venue)].join(' ').toLocaleLowerCase().includes(q))return false;
    if(state.topic&&!(p.topics||[]).includes(state.topic))return false;
    if(state.following&&!(p.topics||[]).some(t=>state.followed.has(t)))return false;
    if(scope==='preprints'&&state.period!=='all'){
      const cutoff=new Date(state.now||Date.now());cutoff.setDate(cutoff.getDate()-Number(state.period));
      if(!p.published||p.published<cutoff.toISOString().slice(0,10))return false;
    }
    return true;
  }
  function mergeRows(groups){return [...new Map(groups.flat().map(p=>[p.id,p])).values()]}
  const api={venues,records,publication,matches,mergeRows};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.PaperlyLibrary=api;
})(typeof globalThis!=='undefined'?globalThis:this);
