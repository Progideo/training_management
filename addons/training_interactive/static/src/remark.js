/* Remark to the author: one small dialog shared by the reader, the course pages and the mock exams.
   Any button with data-remark-url opens it. The server finds the course and the activity from the page. */
(() => {
    const KINDS=[['','Choisir (facultatif)'],['error','Une erreur'],['hard','Trop difficile'],['easy','Trop simple'],['idea','Une suggestion']];
    const STYLE=`.tm-remark{box-sizing:border-box;width:min(34rem,calc(100vw - 2rem));max-height:calc(100vh - 2rem);margin:auto;padding:1.25rem;border:1px solid #8a96a8;background:#fff;color:#2f3947;font:1rem/1.45 system-ui,'Segoe UI',Arial,sans-serif;text-align:left}
.tm-remark::backdrop{background:rgba(11,37,69,.55)}
.tm-remark h2{margin:0 0 .5rem;font-size:1.25rem;color:#0b2545}.tm-remark p{margin:0 0 .75rem;font-size:.9rem}
.tm-remark label{display:block;margin:0 0 .25rem;font-weight:700}
.tm-remark select,.tm-remark textarea{box-sizing:border-box;width:100%;margin:0 0 .9rem;padding:.5rem;border:1px solid #66758a;background:#fff;color:inherit;font:inherit}
.tm-remark textarea{min-height:8rem;resize:vertical}.tm-remark div{display:flex;flex-wrap:wrap;gap:.75rem;justify-content:flex-end}
.tm-remark button{padding:.55rem 1.1rem;border:2px solid #00509d;background:#fff;color:#00509d;font:inherit;font-weight:700;cursor:pointer}
.tm-remark button[type=submit]{background:#00509d;color:#fff}.tm-remark button:disabled{opacity:.6;cursor:default}
.tm-remark [role=status]:empty{display:none}.tm-remark :focus-visible{outline:3px solid #ffc20e;outline-offset:2px}`;
    const make=(tag,text,values={})=>Object.assign(document.createElement(tag),text?{textContent:text}:{},values);
    const unique=()=>globalThis.crypto?.randomUUID?.()||Date.now()+'-'+Math.random().toString(36).slice(2);
    let parts;
    function build() {
        const dialog=make('dialog','',{className:'tm-remark'}),form=make('form');
        const title=make('h2','Une remarque pour l’auteur ?',{id:'tm-remark-title'}),about=make('p');
        const kind=make('select','',{id:'tm-remark-kind'}),text=make('textarea','',{id:'tm-remark-text',required:true,maxLength:4000});
        KINDS.forEach(([value,label])=>kind.append(make('option',label,{value})));
        const status=make('p'),close=make('button','Fermer',{type:'button'}),send=make('button','Envoyer',{type:'submit'}),actions=make('div');
        status.setAttribute('role','status');dialog.setAttribute('aria-labelledby',title.id);
        actions.append(close,send);
        form.append(title,about,make('label','Type de remarque',{htmlFor:kind.id}),kind,make('label','Votre remarque',{htmlFor:text.id}),text,
            make('p','L’auteur verra votre nom et pourra vous répondre par courriel. Une réponse n’est pas garantie.'),status,actions);
        dialog.append(make('style',STYLE),form);document.body.append(dialog);
        return {dialog,form,about,kind,text,status,close,send};
    }
    function open(button) {
        parts||=build();
        const {dialog,form,about,kind,text,status,close,send}=parts,data=button.dataset,draft='tm-remark:'+data.remarkPage;
        // The position is read when the dialog opens: the learner may have moved on since the page loaded.
        const marker=data.remarkPosition?document.querySelector(data.remarkPosition):null;
        const place=(marker?marker.textContent:data.remarkPlace||'').trim();
        let key=unique(),sent=false;
        const keep=value=>{try{value?sessionStorage.setItem(draft,value):sessionStorage.removeItem(draft);}catch(e){/* private browsing */}};
        try{text.value=sessionStorage.getItem(draft)||'';}catch(e){text.value='';}
        kind.value='';status.textContent='';send.hidden=false;send.disabled=false;text.readOnly=false;kind.disabled=false;
        about.textContent='Erreur, exercice trop difficile ou trop simple, idée : dites ce que vous souhaitez voir changer.'
            +(place?' Votre position est jointe : '+(marker?'question '+place:place)+'.':'')
            +(data.remarkNote?' '+data.remarkNote:'');
        text.oninput=()=>{key=unique();keep(text.value);};
        kind.onchange=()=>{key=unique();};
        close.onclick=()=>dialog.close();
        form.onsubmit=async event=>{
            event.preventDefault();
            if(sent||send.disabled) return;
            if(!text.value.trim()) {status.textContent='Écrivez votre remarque avant de l’envoyer.';text.focus();return;}
            send.disabled=true;text.readOnly=true;kind.disabled=true;status.textContent='Envoi en cours…';
            const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),15000);
            try {
                const response=await fetch(data.remarkUrl,{method:'POST',credentials:'same-origin',signal:controller.signal,
                    body:new URLSearchParams({csrf_token:data.remarkCsrf,page:data.remarkPage,place,kind:kind.value,message:text.value,request_key:key})});
                if(!response.ok||response.redirected||!(await response.json()).ok) throw new Error();
                sent=true;keep('');send.hidden=true;status.textContent='Merci, votre remarque est transmise.';close.focus();
            } catch(error) {
                // The same key is sent again: a remark already received is not recorded twice.
                status.textContent='La remarque n’est pas envoyée. Votre texte est conservé : réessayez, ou rechargez la page.';
                send.disabled=false;text.readOnly=false;kind.disabled=false;
            } finally {clearTimeout(timeout);}
        };
        dialog.showModal();text.focus();
    }
    document.addEventListener('click',event=>{
        const button=event.target.closest?.('[data-remark-url]');
        if(button) open(button);
    });
})();
