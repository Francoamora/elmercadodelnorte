(function(){
  const KEY = 'wl:ids';
  function get(){ try{ const r=localStorage.getItem(KEY); return r? JSON.parse(r):[]; }catch(e){ return []; } }
  function set(arr){ localStorage.setItem(KEY, JSON.stringify(Array.from(new Set(arr)))); }
  function has(id){ return get().includes(id); }
  function toggle(id){ const a=get(); const i=a.indexOf(id); if(i>=0){ a.splice(i,1);} else { a.push(id);} set(a); return a.includes(id); }

  // Init states
  document.querySelectorAll('[data-wishlist-toggle]').forEach(btn=>{
    const id = Number(btn.dataset.id);
    updateBtn(btn, has(id));
    btn.addEventListener('click', ()=>{
      const on = toggle(id);
      updateBtn(btn, on);
      toast(on ? 'Guardado en favoritos' : 'Quitado de favoritos');
      // Emitir evento por si querés contar en header
      document.dispatchEvent(new CustomEvent('wishlist:changed',{detail:{ids:get()}}));
    });
  });

  // Copy link buttons
  document.querySelectorAll('[data-copy-link]').forEach(btn=>{
    btn.addEventListener('click', async ()=>{
      try{ await navigator.clipboard.writeText(btn.dataset.url); toast('Link copiado'); }
      catch(e){ toast('No se pudo copiar'); }
    });
  });

  function updateBtn(btn, on){
    const icon = btn.querySelector('i');
    if(on){ btn.classList.remove('btn-outline-light'); btn.classList.add('btn-primary'); if(icon) icon.className='bi bi-heart-fill'; }
    else{ btn.classList.add('btn-outline-light'); btn.classList.remove('btn-primary'); if(icon) icon.className='bi bi-heart'; }
  }

  // Bootstrap toast liviano (sin dependencias extra)
  function toast(msg){
    let holder = document.getElementById('toaster');
    if(!holder){
      holder = document.createElement('div');
      holder.id='toaster';
      holder.style.cssText='position:fixed;right:12px;bottom:12px;z-index:1080;display:flex;flex-direction:column;gap:8px';
      document.body.appendChild(holder);
    }
    const el = document.createElement('div');
    el.className='toast align-items-center text-bg-dark border-0 show';
    el.setAttribute('role','status');
    el.innerHTML=`<div class="d-flex"><div class="toast-body">${msg}</div>
      <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Cerrar"></button></div>`;
    holder.appendChild(el);
    setTimeout(()=>{ el.classList.remove('show'); el.addEventListener('transitionend',()=>el.remove(),{once:true}); }, 2200);
  }
})();
