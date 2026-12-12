const $=s=>document.querySelector(s), status=$('#status');
async function api(path,data={}){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':$('meta[name=csrf]').content},body:JSON.stringify(data)});const j=await r.json();if(!r.ok)throw Error(j.error||'Request failed');return j;}
const loginForm = $('#login');
if (loginForm) {
    loginForm.addEventListener('submit', async e => {
        e.preventDefault();
        const button = loginForm.querySelector('button');
        button.disabled = true;
        status.textContent = 'Connecting...';
        try {
            await api('/login', {sessionid: loginForm.elements.sessionid.value.trim()});
            loginForm.reset();
            location.reload();
        } catch (err) {
            status.textContent = err.message;
        } finally {
            button.disabled = false;
        }
    });
}
const buttons=[...document.querySelectorAll('[data-kind]')];
async function poll(){try{const r=await fetch('/status',{cache:'no-store'});if(!r.ok)return;const s=await r.json();status.textContent=s.message+' · '+s.done+'/'+s.total+(s.errors?' · '+s.errors+' errors':'')+(s.last_error?' · '+s.last_error:'');$('#progress').max=s.total||1;$('#progress').value=s.done;buttons.forEach(b=>b.disabled=s.running);$('#logout').disabled=s.running}catch(e){status.textContent='Backend connection lost.'}}
buttons.forEach(b=>b.onclick=async()=>{buttons.forEach(x=>x.disabled=true);try{await api('/download/'+b.dataset.kind);await poll()}catch(e){status.textContent=e.message;buttons.forEach(x=>x.disabled=false)}});
if($('#logout')){$('#logout').onclick=async()=>{try{await api('/logout');location.reload()}catch(e){status.textContent=e.message}};poll();setInterval(poll,1500)}
