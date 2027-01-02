/* Portal-side broker: current user authorization and CSRF stay outside package origin. */
(() => {
    const cfg=JSON.parse(document.getElementById('config').textContent);
    const frame=document.getElementById('content'),status=document.getElementById('status');
    const retry=document.createElement('button');retry.textContent='Réessayer la sauvegarde';retry.hidden=true;
    status.after(retry);
    const next=document.getElementById('next');
    let revision=cfg.revision, queue=[], busy=false, failed=false, dropped=false, leaving=false;
    const seen=new Set();
    // A newer report supersedes a waiting one only when neither its state nor its best result is lost.
    function covers(next,old) {
        if(old.state&&!next.state) return false;
        if(!old.result) return true;
        const a=next.result, b=old.result;
        return !!a&&(a.completed||!b.completed)&&a.maximum===b.maximum&&a.score>=b.score;
    }
    function enqueue(item) {
        // An item with a revision may already be stored: keep its key and content.
        while(queue.length&&!queue[queue.length-1].revision&&covers(item.data,queue[queue.length-1].data)) queue.pop();
        if(queue.length>=100) {dropped=true;return;}
        queue.push(item);
    }
    async function flush() {
        if(busy||failed||!queue.length) return;
        busy=true;
        const item=queue[0];
        if(!item.revision) item.revision=revision+1;
        const controller=new AbortController();
        const timeout=setTimeout(()=>controller.abort(),15000);
        try {
            const form=new URLSearchParams({csrf_token:cfg.csrf,payload:JSON.stringify({key:item.key,revision:item.revision,data:item.data})});
            let response;
            // Only a rolled-back lock refusal is retryable. Keep key, revision and body unchanged.
            for(let n=0;n<4;n++){
                response=await fetch(cfg.save,{method:'POST',body:form,credentials:'same-origin',signal:controller.signal});
                if(response.redirected||response.status!==503||n===3) break;
                const reason=await response.json().catch(()=>null);
                if(reason?.retry!=='lock') break;
                await new Promise(resolve=>setTimeout(resolve,100*2**n+Math.random()*90));
            }
            if(!response.ok||response.redirected) throw new Error('Sauvegarde refusée ('+response.status+').');
            const receipt=await response.json();
            if(!receipt.ok) throw new Error('Sauvegarde non confirmée.');
            revision=receipt.revision;queue.shift();
            if(next&&item.data.result?.completed) {
                // The server has the last word when the link is followed.
                next.disabled=false;next.querySelector('small')?.remove();next.classList.add('ready');
            }
            const receiver=frame.contentWindow;
            const time=new Date().toLocaleTimeString('fr-FR',{hour:'2-digit',minute:'2-digit'});
            status.textContent=dropped?'Des réponses récentes ne sont pas enregistrées. Rechargez le lecteur avant de continuer.'
                :queue.length?'Enregistrement en cours…'
                :'✓ Enregistré à '+time+(receiver?'':' · rechargez le lecteur pour reprendre');
            if(receiver) receiver.postMessage({type:'saved',nonce:cfg.nonce,revision},cfg.origin);
        } catch(error) {
            failed=true;retry.hidden=false;
            status.textContent=error.message+' Les données en attente restent dans cet onglet. En cas de conflit, rechargez le lecteur.';
        } finally {clearTimeout(timeout);busy=false;if(!failed) flush();if(leaving) follow();}
    }
    // The next activity opens only once every answer is stored.
    async function follow() {
        if(failed||dropped) {leaving=false;return;}
        if(busy||queue.length) {leaving=true;status.textContent='Enregistrement en cours…';return;}
        leaving=false;next.disabled=true;
        const controller=new AbortController();
        const timeout=setTimeout(()=>controller.abort(),15000);
        try {
            const response=await fetch(cfg.next.url,{method:'POST',credentials:'same-origin',signal:controller.signal,
                body:new URLSearchParams({csrf_token:cfg.csrf})});
            if(!response.ok||response.redirected) throw new Error();
            const answer=await response.json();
            if(answer.ok) {location.assign(answer.url);return;}
            status.textContent=answer.error;
        } catch(error) {status.textContent='La suite ne peut pas être ouverte. Réessayez ou quittez le module.';}
        finally {clearTimeout(timeout);}
        next.disabled=false;
    }
    if(next) next.onclick=follow;
    retry.onclick=()=>{failed=false;retry.hidden=true;flush();};
    window.addEventListener('message',event=>{
        const receiver=frame.contentWindow;
        if(!receiver||event.origin!==cfg.origin||event.source!==receiver) return;
        const message=event.data;
        if(!message||typeof message!=='object'||message.nonce!==cfg.nonce) return;
        let size;try{size=JSON.stringify(message).length;}catch(e){return;}
        if(size>131072) return;
        if(message.type==='ready'&&!queue.length&&!failed) status.textContent=cfg.save?'Prêt · enregistrement automatique':'Aperçu · rien n’est enregistré';
        if(message.type==='error') status.textContent='Le lecteur signale une erreur. Rechargez ou contactez la coordination.';
        if(message.type==='place'&&typeof message.place==='string'&&/\D/.test(message.place)) {
            // Where the learner is in the content: only joined to a remark, never saved as progress. A bare number says nothing to the author.
            const remark=document.getElementById('remark');
            if(remark) remark.dataset.remarkPlace=message.place.slice(0,200);
        }
        if(message.type==='report'&&cfg.attempt&&typeof message.key==='string'&&message.key.length<=80
                &&message.data&&typeof message.data==='object'&&!seen.has(message.key)) {
            seen.add(message.key);enqueue({key:message.key,data:message.data});
            if(dropped) status.textContent='Trop de sauvegardes en attente. Attendez leur confirmation.';
            else if(queue.length>1&&!failed) status.textContent='Enregistrement en cours…';
            flush();
        }
    });
    setInterval(async()=>{
        const controller=new AbortController();
        const timeout=setTimeout(()=>controller.abort(),15000);
        try {
            const response=await fetch(cfg.renew,{
                method:'POST',credentials:'same-origin',signal:controller.signal,body:new URLSearchParams({csrf_token:cfg.csrf,lease:String(cfg.lease)})});
            if(!response.ok||response.redirected) throw new Error();
        } catch(e) {status.textContent='Autorisation indisponible. Rechargez le lecteur pour reprendre.';frame.remove();}
        finally {clearTimeout(timeout);}
    },120000);
    window.addEventListener('beforeunload',event=>{if(queue.length){event.preventDefault();event.returnValue='';}});
})();
