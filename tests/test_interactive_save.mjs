import {runInNewContext} from 'node:vm';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const src=readFileSync('addons/training_interactive/static/src/parent.js','utf8');
for(const codes of [[503,503,200],[409],[503,503,503,503],[502],[503]]){
 const handlers={},retry={},status={after(){}},receiver={postMessage(){}},calls=[];
 const cfg={save:'/save',attempt:1,nonce:'n',origin:'https://example.invalid',revision:0};
 const elements={config:{textContent:JSON.stringify(cfg)},content:{contentWindow:receiver},status};
 runInNewContext(src,{URLSearchParams,AbortController,document:{createElement:()=>retry,getElementById:k=>elements[k]},
 window:{addEventListener:(k,v)=>handlers[k]=v},setInterval(){},clearTimeout(){},setTimeout(fn,n){if(n<15000)queueMicrotask(fn)},
 async fetch(_,opt){const c=codes[calls.length];calls.push(opt.body.toString());return {ok:c===200,status:c,json:async()=>c===200?{ok:true,revision:1}:codes.length>1?{retry:'lock'}:{}}}});
 handlers.message({source:receiver,origin:cfg.origin,data:{nonce:'n',key:'unique',type:'report',data:{state:{page:1}}}});
 await new Promise(setImmediate);
 assert.equal(calls.length,codes.length);assert.equal(new Set(calls).size,1);assert.equal(retry.hidden,codes.includes(200));
}
console.log('M03_LECTEUR_OK · reprise bornée sur verrou uniquement, requête identique, conflit préservé');
// Coupure pendant plus de 100 réponses : la dernière est enregistrée, et le meilleur résultat n'est pas perdu.
const settle=async()=>{for(let n=0;n<20;n++)await new Promise(setImmediate)};
async function outage(reports){
 const handlers={},retry={},status={after(){}},receiver={postMessage(){}},sent=[],shown=[];
 let release;
 const gate=new Promise(done=>release=done);
 const cfg={save:'/save',attempt:1,nonce:'n',origin:'https://example.invalid',revision:0};
 const elements={config:{textContent:JSON.stringify(cfg)},content:{contentWindow:receiver},status};
 runInNewContext(src,{URLSearchParams,AbortController,document:{createElement:()=>retry,getElementById:k=>elements[k]},
 window:{addEventListener:(k,v)=>handlers[k]=v},setInterval(){},clearTimeout(){},setTimeout(){},
 async fetch(_,opt){await gate;shown.push(status.textContent);const item=JSON.parse(opt.body.get('payload'));sent.push(item);
  return {ok:true,status:200,json:async()=>({ok:true,revision:item.revision})}}});
 reports.forEach((data,n)=>handlers.message({source:receiver,origin:cfg.origin,data:{nonce:'n',key:'k'+n,type:'report',data}}));
 release();await settle();
 return {sent,shown,status:status.textContent};
}
const report=(page,score,completed=false)=>({state:{page},result:{score,maximum:100,completed}});
const burst=await outage(Array.from({length:250},(_,n)=>report(n,Math.floor(n/3))));
assert.deepEqual(burst.sent.map(x=>[x.revision,x.data.state.page]),[[1,0],[2,249]]);
assert.match(burst.status,/^✓ Enregistré/);assert.ok(burst.shown.every(x=>!x?.startsWith('✓')));
const lower=await outage([report(0,0),report(1,100,true),report(2,20),report(3,30)]);
assert.deepEqual(lower.sent.map(x=>x.data.state.page),[0,1,3]);
const partial=await outage([{state:{page:0}},{state:{page:1},result:{score:1,maximum:1,completed:true}},{state:{page:2}},{state:{page:3}}]);
assert.deepEqual(partial.sent.map(x=>x.data.state.page),[0,1,3]);
const full=await outage(Array.from({length:120},(_,n)=>report(n,99-n*0.5)));
assert.equal(full.sent.length,100);assert.match(full.status,/ne sont pas enregistrées/);
console.log('M03_FILE_OK · dernière réponse conservée après coupure, meilleur résultat préservé, perte signalée');
