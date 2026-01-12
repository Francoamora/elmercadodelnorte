/* Chat Thread – autosize, adjuntos con preview, drag&drop, typing,
   WS con keep-alive + read (timestamp) y compat con read_receipt (ids)
   + Envío XHR con barra de progreso y fallback PRG.
*/
(function(){
  const $ = (s, c=document) => c.querySelector(s);
  const scope = $('#chat-container');
  if (!scope) return;

  // Evita doble inicialización si el bundle se inyecta más de una vez
  if (scope.dataset.jsInited === '1') return;
  scope.dataset.jsInited = '1';

  const card = $('#chatCard', scope);
  const scrollBox = $('#msgScroll', scope);
  const form = $('#msgForm', scope);
  const input = $('#msgInput', scope);
  const sendBtn = $('#btnSend', scope);
  const jumpBtn = $('#jumpToBottom', scope);
  const threadList = document.querySelector('.thread-list');
  const composer = $('#composerBox', scope);

  const fileInput = $('#fileInput', scope);
  const attachPrev = $('#attachPreview', scope);

  const convId = Number(card?.dataset?.conv || 0);
  const myUid  = Number(card?.dataset?.uid  || 0);

  /* ===== Helpers UI ===== */
  function notifyError(msg){
    try{
      const host = card || document.body;
      const box = document.createElement('div');
      box.setAttribute('role','alert');
      box.style.position='absolute';
      box.style.right='12px';
      box.style.top='12px';
      box.style.zIndex='10';
      box.style.background='rgba(220,38,38,.12)';
      box.style.border='1px solid rgba(220,38,38,.35)';
      box.style.color='#fecaca';
      box.style.padding='8px 12px';
      box.style.borderRadius='8px';
      box.style.backdropFilter='blur(6px)';
      box.textContent = msg || 'Ocurrió un error';
      host.appendChild(box);
      setTimeout(()=>{ box.remove(); }, 3500);
    }catch(_){ alert(msg || 'Ocurrió un error'); }
  }

  function ensureProgressEl(){
    if(!attachPrev) return null;
    let el = attachPrev.querySelector('.upload-progress');
    if(!el){
      el = document.createElement('div');
      el.className = 'upload-progress';
      el.innerHTML = '<div class="bar" style="width:0%"></div>';
      attachPrev.appendChild(el);
    }
    return el.querySelector('.bar');
  }

  function setProgress(pct){
    const bar = ensureProgressEl();
    if(bar) bar.style.width = Math.max(0, Math.min(100, pct)) + '%';
  }

  function clearProgress(){
    const el = attachPrev?.querySelector('.upload-progress');
    if(el) el.remove();
  }

  /* ===== Alturas seguras ===== */
  function viewportH(){
    return (window.visualViewport && window.visualViewport.height) || window.innerHeight;
  }
  function setHeights(){
    try{
      if(card){
        const top = card.getBoundingClientRect().top + window.scrollY;
        const avail = Math.max(240, viewportH() - (top - window.scrollY) - 24);
        card.style.setProperty('--chat-available-h', `${avail}px`);
      }
      if(threadList){
        const top2 = threadList.getBoundingClientRect().top + window.scrollY;
        const avail2 = Math.max(240, viewportH() - (top2 - window.scrollY) - 24);
        threadList.style.height = `${avail2}px`;
      }
    }catch(_){}
  }
  setHeights();
  ['resize','orientationchange','load'].forEach(ev=>window.addEventListener(ev, setHeights));
  if (window.visualViewport) {
    window.visualViewport.addEventListener('resize', setHeights);
    window.visualViewport.addEventListener('scroll', setHeights);
  }

  /* ===== Scroll / “Nuevos” ===== */
  function isAtBottom(n){ return n.scrollTop + n.clientHeight >= n.scrollHeight - 16; }
  function scrollToBottom(){ if(scrollBox) scrollBox.scrollTop = scrollBox.scrollHeight; }
  function updateJump(){ if(!scrollBox||!jumpBtn) return; jumpBtn.style.display = isAtBottom(scrollBox) ? 'none' : 'inline-flex'; }
  requestAnimationFrame(scrollToBottom);
  scrollBox?.addEventListener('scroll', ()=>{
    updateJump();
    if (isAtBottom(scrollBox)) sendReadReceipt();
  });
  jumpBtn?.addEventListener('click', ()=>{ scrollToBottom(); updateJump(); sendReadReceipt(); });

  /* ===== Autosize + Enter para enviar ===== */
  function autoGrow(){
    if(!input) return;
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 180) + 'px';
  }
  input?.addEventListener('input', ()=>{ autoGrow(); updateJump(); });
  autoGrow();
  input?.addEventListener('keydown', (e)=>{
    if(e.key === 'Enter' && !e.shiftKey){
      e.preventDefault();
      sendBtn?.click();
    }
  });

  /* ===== Preview de adjunto en el composer ===== */
  function fmtBytes(b){
    if(b === undefined || b === null) return '';
    const u = ['B','KB','MB','GB','TB']; let i=0;
    while(b >= 1024 && i < u.length-1){ b /= 1024; i++;
    }
    return `${b.toFixed(b<10 && i>0 ? 1 : 0)} ${u[i]}`;
  }
  function clearPreview(){
    if(!attachPrev) return;
    attachPrev.innerHTML = '';
    attachPrev.classList.add('visually-hidden');
  }
  function renderPreview(file){
    if(!attachPrev || !file) return;
    const isImg = /image\//.test(file.type || '');
    const thumb = isImg ? `<img class="thumb me-2" alt="preview" />` : '';
    attachPrev.innerHTML = `
      <div class="attach-pill">
        <i class="bi bi-paperclip"></i>
        ${thumb}
        <span class="name">${file.name}</span>
        <span class="size">(${fmtBytes(file.size)})</span>
        ${isImg ? '<span class="hint">Imagen</span>' : ''}
        <button type="button" class="btn-close ms-1" aria-label="Quitar"></button>
      </div>
    `;
    attachPrev.classList.remove('visually-hidden');
    if(isImg){
      const img = attachPrev.querySelector('.thumb');
      try{
        img.src = URL.createObjectURL(file);
        img.onload = ()=> URL.revokeObjectURL(img.src);
      }catch(_){}
    }
  }
  fileInput?.addEventListener('change', ()=>{
    if(fileInput.files && fileInput.files[0]) renderPreview(fileInput.files[0]);
    else clearPreview();
  });
  attachPrev?.addEventListener('click', (e)=>{
    if(e.target.closest('.btn-close')){
      if(fileInput) fileInput.value = '';
      clearPreview();
      input?.focus();
    }
  });

  /* IMPORTANTE:
     - No disparamos fileInput.click() desde JS.
     - El <label for="fileInput" id="btnAttach"> ya abre el diálogo nativamente.
     - Esto evita la doble apertura / doble "change".
  */

  /* ===== Drag & Drop + Paste ===== */
  function setFileFromUser(file){
    if(!file || !fileInput) return;
    try{
      const dt = new DataTransfer();
      dt.items.add(file);
      fileInput.files = dt.files;
      fileInput.dispatchEvent(new Event('change', {bubbles:true}));
    }catch(_){}
  }
  composer?.addEventListener('dragenter', (e)=>{ e.preventDefault(); composer.classList.add('drag-over'); });
  composer?.addEventListener('dragover',  (e)=>{ e.preventDefault(); composer.classList.add('drag-over'); });
  ['dragleave','dragend','drop'].forEach(ev=>{
    composer?.addEventListener(ev, ()=> composer.classList.remove('drag-over'));
  });
  composer?.addEventListener('drop', (e)=>{
    e.preventDefault();
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if(f) setFileFromUser(f);
  });
  input?.addEventListener('paste', (e)=>{
    const items = e.clipboardData && e.clipboardData.files;
    if(items && items.length){
      const f = items[0];
      setFileFromUser(f);
      e.preventDefault();
    }
  });

  /* ===== Enviar (XHR con progreso) ===== */
  function disableSend(dis){
    if(!composer) return;
    composer.classList.toggle('sending', !!dis);
  }

  function submitViaXHR(){
    if(!form) return false;
    try{
      const hasText = (input?.value || '').trim().length > 0;
      const hasFile = !!(fileInput?.files?.length);
      if(!hasText && !hasFile){
        input?.focus();
        return true; // no hacemos nada, pero prevenimos submit
      }

      const url = form.getAttribute('action') || window.location.href;
      const fd  = new FormData(form);
      fd.append('ajax', '1'); // ayuda al backend para detectar XHR

      const xhr = new XMLHttpRequest();
      xhr.open('POST', url, true);
      xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
      if(window.__csrftoken){
        xhr.setRequestHeader('X-CSRFToken', window.__csrftoken);
      }

      xhr.upload.onprogress = (evt)=>{
        if(!evt.lengthComputable) return;
        const pct = (evt.loaded / evt.total) * 100;
        setProgress(pct);
      };

      xhr.onreadystatechange = ()=>{
        if(xhr.readyState !== 4) return;

        // Reset estado de UI
        disableSend(false);
        clearProgress();

        if(xhr.status >= 200 && xhr.status < 300){
          let res = {};
          try{ res = JSON.parse(xhr.responseText || '{}'); }catch(_){}
          if(res && res.ok && res.payload){
            // Limpiar form local
            if(input) input.value = '';
            if(fileInput) fileInput.value = '';
            clearPreview();
            input?.dispatchEvent(new Event('input'));

            appendMessage(res.payload);
            requestAnimationFrame(()=>{ scrollToBottom(); sendReadReceipt(); });
            return;
          } else {
            notifyError((res && res.error) || 'No se pudo enviar el mensaje.');
          }
        } else {
          // Si el server devolvió HTML (PRG), hacemos fallback a submit clásico
          try{ JSON.parse(xhr.responseText); }
          catch(_){
            form.submit(); // fallback PRG
            return;
          }
          notifyError('No se pudo enviar el mensaje.');
        }
      };

      // Mostrar progreso si hay archivo
      if(hasFile){ setProgress(0); }
      disableSend(true);
      xhr.send(fd);
      return true; // prevenimos submit clásico
    }catch(_){
      disableSend(false);
      clearProgress();
      return false;
    }
  }

  sendBtn?.addEventListener('click', ()=>{
    const handled = submitViaXHR();
    if(!handled && form){
      // Fallback extremo si algo explotó antes
      form.submit();
    }
  });

  /* ===== WS: typing + read + reconexión ===== */
  let ws = null, lastTyping = 0, retry = 0, retryTimer = null;
  const typingBox = $('#typingBox', scope);
  const typingUser = $('#typingUser', scope);

  function showTyping(name){
    if(!typingBox || !typingUser) return;
    typingUser.textContent = name || 'Usuario';
    typingBox.style.display = 'block';
    clearTimeout(showTyping._t);
    showTyping._t = setTimeout(()=> typingBox.style.display='none', 1800);
    updateJump();
  }

  function lastMsgRow(){
    const rows = scrollBox?.querySelectorAll('.msg-row');
    return rows && rows.length ? rows[rows.length-1] : null;
  }
  function timeFromPayload(p){
    const human = p?.creado_humano || p?.created_human || '';
    const m = String(human).match(/(\d{2}:\d{2})$/);
    if(m) return m[1];
    try{ return new Date().toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'}); }
    catch(_){ return ''; }
  }

  function appendMessage(payload){
    if(!scrollBox || !payload) return;

    const atBottom = isAtBottom(scrollBox);

    const isMine   = Number(payload?.autor_id ?? payload?.author_id) === myUid;
    const username = String(payload?.autor_username || payload?.author_username || (isMine ? 'Tú' : 'Usuario'));
    const timeStr  = timeFromPayload(payload);

    const attach = String(
      payload?.attachment_url ??
      payload?.adjunto_url ??
      payload?.file_url ??
      ''
    );
    const attachName = String(payload?.attachment_name || payload?.adjunto_nombre || '');
    const isImage = !!(payload?.is_image ?? payload?.isImage ?? (/(\.png|\.jpe?g|\.gif|\.webp|\.bmp|\.svg)$/i.test(attach)));

    const text = String(payload?.cuerpo || payload?.texto || '');

    // Row + bubble
    const row = document.createElement('div');
    row.className = `msg-row ${isMine ? 'sent' : 'received'}`;
    row.dataset.author = String(payload?.autor_id || payload?.author_id || '');
    if (payload?.id) row.dataset.msgId = String(payload.id);
    if (payload?.creado_ts) row.dataset.ts = String(payload.creado_ts);

    const bubble = document.createElement('div');
    bubble.className = 'msg-bubble';

    // stack si el último era del mismo autor
    const last = lastMsgRow();
    if(last && last.dataset.author && last.dataset.author === row.dataset.author){
      bubble.classList.add('msg-stack');
    }

    // ===== Adjuntos
    if(attach){
      if(isImage){
        const imgWrap = document.createElement('div');
        imgWrap.className = 'msg-attach';
        const img = document.createElement('img');
        img.src = attach;
        img.alt = attachName || 'Imagen adjunta';
        img.loading = 'lazy';
        img.className = 'img-fluid rounded';
        img.style.maxWidth = '280px';
        img.style.cursor = 'zoom-in';
        img.setAttribute('data-bs-toggle','modal');
        img.setAttribute('data-bs-target','#imgModal');
        img.setAttribute('data-img', attach);
        imgWrap.appendChild(img);
        bubble.appendChild(imgWrap);
      } else {
        const wrap = document.createElement('div');
        wrap.className = 'msg-attach';
        const a = document.createElement('a');
        a.href = attach;
        a.target = '_blank';
        a.rel = 'noopener';
        a.className = 'attach-chip';
        a.innerHTML = `<i class="bi bi-paperclip"></i><span>${attachName || 'Ver adjunto'}</span>`;
        wrap.appendChild(a);
        bubble.appendChild(wrap);
      }
    }

    // Texto
    if(text){
      const div = document.createElement('div');
      div.className = 'msg-text';
      div.textContent = text;
      bubble.appendChild(div);
    }

    // Meta
    const meta = document.createElement('div');
    meta.className = 'msg-meta';

    if(isMine){
      const t = document.createElement('span');
      t.className = 'msg-time';
      t.setAttribute('aria-label', `Enviado a las ${timeStr}`);
      t.textContent = timeStr;

      const av = document.createElement('div');
      av.className = 'avatar';
      av.setAttribute('aria-hidden','true');
      av.textContent = (username[0] || 'T').toUpperCase();

      const ticks = document.createElement('span');
      ticks.className = 'ticks';
      ticks.title = 'Enviado';
      ticks.innerHTML = `<i class="bi bi-check"></i>`;

      meta.appendChild(t);
      meta.appendChild(av);
      meta.appendChild(ticks);
    } else {
      const av = document.createElement('div');
      av.className = 'avatar';
      av.setAttribute('aria-hidden','true');
      av.textContent = (username[0] || 'U').toUpperCase();

      const author = document.createElement('strong');
      author.className = 'msg-author';
      author.textContent = '@' + username;

      const t = document.createElement('span');
      t.className = 'msg-time';
      t.textContent = timeStr;

      meta.appendChild(av);
      meta.appendChild(author);
      meta.appendChild(t);
    }

    row.appendChild(bubble);
    row.appendChild(meta);
    scrollBox.appendChild(row);

    if(atBottom){ scrollToBottom(); }
    updateJump();

    // Si el mensaje es recibido, y estamos al fondo, mandar read
    if (!isMine && isAtBottom(scrollBox)) sendReadReceipt();
  }

  /* ===== Read receipts (timestamp) ===== */
  let lastSentReadTs = 0;

  function rowTs(row){
    // Soporta data-ts y fallbacks antiguos
    const a = Number(row?.dataset?.ts || 0);
    if (a) return a;
    const b = Number(row?.dataset?.msgTs || 0);
    if (b) return b;
    const c = Number(row?.getAttribute?.('data-msg-ts') || 0);
    return c || 0;
  }

  function maxReceivedTs(){
    let max = 0;
    scrollBox?.querySelectorAll('.msg-row.received').forEach(row=>{
      const ts = rowTs(row);
      if(ts > max) max = ts;
    });
    return max;
  }

  function sendReadReceipt(){
    if(!ws || ws.readyState !== 1) return;
    const ts = maxReceivedTs();
    if(ts && ts > lastSentReadTs){
      lastSentReadTs = ts;
      try{
        ws.send(JSON.stringify({type:'read', read_ts: ts}));
      }catch(_){}
    }
  }

  function markMyMessagesReadUpTo(readTs){
    if(!readTs) return;
    scrollBox?.querySelectorAll('.msg-row.sent').forEach(row=>{
      const ts = rowTs(row);
      if(ts && ts <= readTs){
        const ticks = row.querySelector('.ticks');
        if(ticks) ticks.innerHTML = '<i class="bi bi-check2-all"></i>';
        if(ticks) ticks.title = 'Leído';
      }
    });
  }

  // Compat: si llega 'read_receipt' por IDs (otro backend), marcar por id
  function markMyMessagesReadByIds(ids){
    if(!ids || !ids.length) return;
    ids.forEach((id) => {
      const row = scrollBox?.querySelector(`.msg-row.sent[data-msg-id="${id}"]`);
      if (!row) return;
      const ticks = row.querySelector('.ticks');
      if (ticks) {
        ticks.innerHTML = `<i class="bi bi-check2-all"></i>`;
        ticks.title = 'Leído';
      }
    });
  }

  // ===== Guard global anti-doble socket por conversación
  window.__chatWSMap = window.__chatWSMap || {};
  if (convId && window.__chatWSMap[convId]) {
    // Ya hay un WS activo para este hilo; no duplicamos
    return;
  }

  function connectWS(){
    if(!convId) return;
    try{
      const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
      ws = new WebSocket(`${scheme}://${location.host}/ws/mensajes/${convId}/`);

      ws.addEventListener('open', ()=>{
        window.__chatWSMap[convId] = ws;
        retry = 0;
        if(retryTimer){ clearTimeout(retryTimer); retryTimer = null; }
        // keep-alive
        ws._pingInterval && clearInterval(ws._pingInterval);
        ws._pingInterval = setInterval(()=>{
          if(ws && ws.readyState === 1){
            try{ ws.send(JSON.stringify({type:'ping'})); }catch(_){}
          }
        }, 25000);

        // Al conectar, si ya estamos al fondo, enviar lectura
        if (scrollBox && isAtBottom(scrollBox)) sendReadReceipt();
      });

      ws.addEventListener('message', (ev)=>{
        try{
          const data = JSON.parse(ev.data || '{}');
          if(data.type === 'typing'){
            if(Number(data.user_id) !== myUid){
              showTyping(data.username || 'Usuario');
            }
          } else if(data.type === 'chat_message'){
            const p = data.payload || {};
            // Evitamos duplicar mi propio mensaje: yo lo agrego por XHR.
            if(Number(p.autor_id ?? p.author_id) !== myUid){
              appendMessage(p);
            }
          } else if(data.type === 'read'){
            // Otro usuario leyó hasta read_ts -> marcar mis mensajes como leídos
            if(Number(data.user_id) !== myUid){
              const readTs = Number(data.read_ts || 0);
              markMyMessagesReadUpTo(readTs);
            }
          } else if (data.type === 'read_receipt') {
            // Compat: backend que envía IDs
            if(Number(data.reader_id) !== myUid) {
              const ids = Array.isArray(data.message_ids) ? data.message_ids : [];
              markMyMessagesReadByIds(ids);
            }
          } else if(data.type === 'pong'){
            // opcional
          }
        }catch(_){}
      });

      ws.addEventListener('close', ()=>{
        if (window.__chatWSMap[convId] === ws) {
          delete window.__chatWSMap[convId];
        }
        ws && ws._pingInterval && clearInterval(ws._pingInterval);
        if(retry < 6){
          const base = Math.min(5000, 400 * Math.pow(2, retry++));
          const jitter = Math.floor(Math.random() * 250);
          retryTimer = setTimeout(connectWS, base + jitter);
        }
      });

      ws.addEventListener('error', ()=>{ try{ ws.close(); }catch(_){ } });
      window.addEventListener('beforeunload', ()=>{ try{ ws.close(); }catch(_){ } });

      // Enfocar ventana -> posible lectura
      window.addEventListener('focus', ()=>{ sendReadReceipt(); });
    }catch(_){}
  }
  connectWS();

  input?.addEventListener('input', ()=>{
    const now = Date.now();
    if(ws && ws.readyState === 1 && now - lastTyping > 500){
      lastTyping = now;
      try{ ws.send(JSON.stringify({type:'typing'})); }catch(_){}
    }
  });

  /* Mantener bottom al cargar imágenes nuevas */
  scrollBox?.addEventListener('load', (ev)=>{
    if(ev.target?.tagName === 'IMG' && isAtBottom(scrollBox)) scrollToBottom();
  }, true);

  /* Acciones: copiar y responder */
  scope.addEventListener('click', (e)=>{
    const btn = e.target.closest('[data-act]');
    if(!btn) return;
    const act = btn.getAttribute('data-act');
    if(act === 'copy'){
      const txt = btn.getAttribute('data-text') || '';
      if(txt && navigator.clipboard){ navigator.clipboard.writeText(txt).catch(()=>{}); }
    } else if(act === 'reply'){
      const user = btn.getAttribute('data-user') || '';
      if(input){
        const s = input.selectionStart ?? input.value.length;
        const mention = user ? `@${user} ` : '';
        input.value = input.value.slice(0,s) + mention + input.value.slice(s);
        input.focus(); input.dispatchEvent(new Event('input'));
      }
    }
  });
})();
