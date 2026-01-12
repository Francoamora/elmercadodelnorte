(function(){
  const root = document.querySelector('[data-gallery]');
  if(!root) return;

  const mainImg = root.querySelector('.gp-main-img');
  const thumbs  = root.querySelectorAll('.gp-thumb');
  const modal   = document.querySelector('[data-modal]');
  const modalImg= modal?.querySelector('.gp-modal-img');

  let images = [];
  thumbs.forEach(btn => images.push(btn.dataset.src));
  if(mainImg && !images.length) images = [mainImg.src];

  // Miniaturas → cambian la principal
  thumbs.forEach(btn=>{
    btn.addEventListener('mouseenter', ()=>{ mainImg.src = btn.dataset.src; setActive(btn); });
    btn.addEventListener('click',      ()=>{ mainImg.src = btn.dataset.src; setActive(btn); openFullscreen(); });
  });

  // Fullscreen
  const openBtn = root.querySelector('[data-open-fullscreen]');
  if(openBtn && modal){
    openBtn.addEventListener('click', openFullscreen);
    modal.querySelectorAll('[data-close-fullscreen]').forEach(el=> el.addEventListener('click', closeFullscreen));
    modal.addEventListener('keydown', (e)=>{
      if(e.key==='Escape') closeFullscreen();
      if(e.key==='ArrowLeft') nav(-1);
      if(e.key==='ArrowRight') nav(1);
    });
    modal.querySelector('[data-prev]').addEventListener('click', ()=>nav(-1));
    modal.querySelector('[data-next]').addEventListener('click', ()=>nav(1));
  }

  function openFullscreen(){
    if(!modal) return;
    modal.hidden = false;
    const idx = currentIndex();
    modalImg.src = images[idx] || mainImg.src;
    modal.focus();
    // gestos (mobile)
    let startX=null;
    modalImg.addEventListener('pointerdown', e=>{ startX = e.clientX; });
    modalImg.addEventListener('pointerup', e=>{
      if(startX===null) return;
      const dx = e.clientX - startX;
      if(Math.abs(dx) > 30) nav(dx<0 ? 1 : -1);
      startX=null;
    });
  }
  function closeFullscreen(){ modal.hidden = true; }

  function currentIndex(){
    const src = mainImg.src;
    const i = images.findIndex(s => s === src);
    return i >= 0 ? i : 0;
  }
  function nav(delta){
    const i = (currentIndex() + delta + images.length) % images.length;
    const nextSrc = images[i];
    modalImg.src = nextSrc;
    // sincronicemos miniatura activa y principal
    mainImg.src = nextSrc;
    thumbs.forEach(t => t.classList.toggle('is-active', t.dataset.src === nextSrc));
  }
  function setActive(btn){
    thumbs.forEach(t => t.classList.remove('is-active'));
    btn.classList.add('is-active');
  }
})();
