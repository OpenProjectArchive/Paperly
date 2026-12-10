(function(root){
 'use strict';
 const normalize=s=>String(s||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
 const stem=s=>['electroencephalography','electroencephalogram','electroencephalograms'].includes(s)?'eeg':s.length>4&&s.endsWith('s')?s.slice(0,-1):s;
 const words=s=>normalize(s).split(' ').filter(Boolean).map(stem);
 const aliases={'eeg':['electroencephalography','electroencephalogram'],'brain decoding':['neural decoding','brain to text','brain to image'],'foundation model':['foundation models','pretrained model'],'vlm':['vision language model'],"\ub1cc \ub514\ucf54\ub529":['brain decoding','neural decoding'],"\uc74c\uc131 \uc778\uc2dd":['speech recognition']};
 const stop=new Set(['for','the','and','of','in','with','a','an','to']),features=new WeakMap(),profiles=new WeakMap();
 function terms(value){return [...new Set(String(value||'').split(/[,;\n]/).map(x=>x.trim().slice(0,80)).filter(Boolean))].slice(0,20)}
 function query(term){const key=normalize(term);return {term,key,variants:[term,...(aliases[key]||[])].map(v=>({phrase:normalize(v),tokens:words(v).filter(w=>!stop.has(w))}))}}
 function all(set,q){return q.tokens.length>0&&q.tokens.every(w=>set.includes(' '+w+' '))}
 function evaluate(p,profile={}){
  let f=features.get(p);if(!f){const title=normalize(p.title),abstract=normalize(p.excerpt||'');f={title,abstract,titleWords:' '+words(title).join(' ')+' ',abstractWords:' '+words(abstract).join(' ')+' ',topics:new Set((p.topics||[]).map(normalize))};features.set(p,f)}
  let qs=profiles.get(profile);if(!qs){qs={terms:(profile.terms||[]).map(query),exclude:(profile.exclude||[]).map(query)};profiles.set(profile,qs)}
  const combined=qs.exclude.length?f.titleWords+' '+f.abstractWords:null;
  if(qs.exclude.some(q=>q.variants.some(v=>all(combined,v))))return {score:0,why:[],excluded:true};
  let score=0;const why=[];
  for(const q of qs.terms){
   if(f.topics.has(q.key)){score+=8;why.push({term:q.term,where:'topic'});continue}
   const t=q.variants.find(v=>all(f.titleWords,v));if(t){score+=f.title.includes(t.phrase)?14:10;why.push({term:q.term,where:'title'});continue}
   const a=q.variants.find(v=>all(f.abstractWords,v));if(a){score+=f.abstract.includes(a.phrase)?8:6;why.push({term:q.term,where:'abstract'})}
  }
  return {score,why,excluded:false};
 }
 const api={terms,evaluate,normalize};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.PaperlyRelevance=api;
})(typeof globalThis!=='undefined'?globalThis:this);
