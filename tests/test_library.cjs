const assert=require('node:assert/strict');
const L=require('../site/library.js');
const record=(venue,year,track='Main')=>({venue,year,track,url:`https://example.org/${venue}/${year}`,evidence:'official-proceedings'});
const p={id:'work-1',title:'A vision paper',authors:['A. Author'],topics:['Vision'],venues:['NeurIPS','arXiv'],arxiv_id:'2601.00001',published:'2026-01-01',publications:[]};
assert.equal(L.matches(p,{view:'feed',year:'2026',track:'Main'}),false,'arXiv venue text must not establish acceptance');
assert.equal(L.matches(p,{view:'preprints',change:'all',period:'all'}),true);
const accepted={...p,publications:[record('ICLR',2020),record('ICML',2026,'Workshop')]};
assert.equal(L.matches(accepted,{view:'preprints',change:'all',period:'all'}),false,'Confirmed publication leaves unverified preprint feed');
assert.equal(L.matches(accepted,{view:'feed',venue:'ICLR',year:'2020',track:'Main'}),true);
assert.equal(L.matches(accepted,{view:'feed',venue:'ICLR',year:'2026',track:'Main'}),false,'Venue and year must match the same publication record');
assert.equal(L.matches(accepted,{view:'feed',year:'2026',track:'Main'}),false,'Workshop must not pass main conference filter');
assert.equal(L.matches(accepted,{view:'feed',year:'2026',track:'all'}),true);
assert.equal(L.publication(accepted,{year:'2020'}).venue,'ICLR');
assert.equal(L.matches(accepted,{view:'feed',year:'2020',track:'Main',q:'컴퓨터비전',topicNames:{Vision:'컴퓨터비전'}}),true);
assert.equal(L.mergeRows([[p],[accepted]]).length,1,'Sharded years must deduplicate works by stable ID');
assert.equal(L.records({...p,publications:[{...record('NeurIPS',2026),evidence:'inferred-from-arxiv'}]}).length,0);
console.log('PASS: publication provenance, separate preprints, year/track filters, cross-year records, Korean topics, stable IDs');

global.PaperlyMath=require('../site/math.js');
assert.equal(L.matches({...accepted,title:String.raw`\(\varepsilon\)-Optimally Solving Two-Player Zero-Sum POSGs`},{view:'feed',year:'2020',track:'Main',q:'ε-Optimally'}),true,'Rendered math symbols should also be searchable');

const programPaper={...p,publications:[{...record('NeurIPS',2026),evidence:'official-program'}]};
assert.equal(L.matches(programPaper,{view:'feed',year:'2026',track:'Main'}),true);
assert.equal(L.matches({...programPaper,publications:[{...programPaper.publications[0],track:'Evaluations & Datasets'}]},{view:'feed',year:'2026',track:'Main'}),false);
