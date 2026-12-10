(function(root,factory){
  'use strict';
  const api=factory(typeof module!=='undefined'&&module.exports?require('./vendor/katex/katex.min.js'):root.katex);
  if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.PaperlyMath=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(katex){
  'use strict';
  const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const symbols={varepsilon:'ε',epsilon:'ϵ',mu:'μ',alpha:'α',beta:'β',gamma:'γ',delta:'δ',zeta:'ζ',eta:'η',theta:'θ',vartheta:'ϑ',iota:'ι',kappa:'κ',lambda:'λ',nu:'ν',xi:'ξ',pi:'π',rho:'ρ',sigma:'σ',tau:'τ',upsilon:'υ',phi:'ϕ',varphi:'φ',chi:'χ',psi:'ψ',omega:'ω',Gamma:'Γ',Delta:'Δ',Theta:'Θ',Lambda:'Λ',Xi:'Ξ',Pi:'Π',Sigma:'Σ',Phi:'Φ',Psi:'Ψ',Omega:'Ω',times:'×',cdot:'·',leq:'≤',geq:'≥',infty:'∞',to:'→',pm:'±'};
  function segments(text){
    text=String(text??'');
    const parts=[],pattern=/\\\(([\s\S]*?)\\\)|\\\[([\s\S]*?)\\\]|\$\$([\s\S]*?)\$\$|(?<![\\$])\$(?!\$)([^$\n]+?)(?<!\\)\$(?!\$)/g;
    let match,position=0;
    while((match=pattern.exec(text))){
      if(match.index>position)parts.push({text:text.slice(position,match.index)});
      parts.push({math:match[1]??match[2]??match[3]??match[4],raw:match[0],display:match[2]!==undefined||match[3]!==undefined});
      position=pattern.lastIndex;
    }
    if(position<text.length)parts.push({text:text.slice(position)});
    return parts;
  }
  function prose(text){
    for(let i=0;i<4;i++)text=text.replace(/\\(?:texttt|textsc|textrm|textbf|textit|emph)\{([^{}]*)\}/g,'$1');
    return text;
  }
  function readable(tex){return tex.replace(/\\([a-zA-Z]+)\b/g,(whole,name)=>symbols[name]??(['left','right'].includes(name)?'':name)).replace(/[{}]/g,'').replace(/\s+/g,' ').trim()}
  function plain(text){return segments(text).map(part=>part.text!==undefined?prose(part.text):readable(part.math)).join('')}
  function html(text,options={}){
    return segments(text).map(part=>{
      if(part.text!==undefined)return escape(prose(part.text));
      if(!katex||part.math.length>4096)return '<span class="math-fallback">'+escape(part.raw)+'</span>';
      try{return katex.renderToString(part.math,{displayMode:!!options.display&&part.display,output:'htmlAndMathml',throwOnError:true,trust:false,strict:'ignore',maxExpand:100,maxSize:10,macros:{}})}
      catch{return '<span class="math-fallback">'+escape(part.raw)+'</span>'}
    }).join('');
  }
  return {html,plain,segments};
});
