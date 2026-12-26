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
