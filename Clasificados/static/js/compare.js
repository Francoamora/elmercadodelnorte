// static/js/compare.js  (v2+, hardening + legacy purge + self CSS)
(() => {
  const MAX_ITEMS   = 4;
  const STORAGE_KEY = "cmp.items";
  const EL_ID       = "compare-tray-v2";
  const CSS_ID      = "compare-tray-css";

  // ---------- utils ----------
  const read   = () => { try { return JSON.parse(localStorage.getItem(STORAGE_KEY)) || []; } catch { return []; } };
  const write  = (arr) => localStorage.setItem(STORAGE_KEY, JSON.stringify(arr));
  const has    = (id)  => read().some(x => String(x.id) === String(id));
  const idsStr = ()    => read().map(x => x.id).join(",");

  const add = (item) => {
    const list = read();
    if (!has(item.id)) {
      if (list.length >= MAX_ITEMS) list.shift();
      list.push(item);
      write(list);
    }
    return list;
  };
  const remove = (id) => { const list = read().filter(x => String(x.id) !== String(id)); write(list); return list; };
  const clear  = () => write([]);

  const updateButtons = () => {
    document.querySelectorAll("[data-compare-add]").forEach(btn => {
      const id = btn.getAttribute("data-id");
      const active = has(id);
      btn.dataset.active = active ? "1" : "0";
      btn.classList.toggle("btn-primary", active);
      btn.classList.toggle("btn-outline-light", !active);
      btn.textContent = active ? "En comparador" : "Comparar";
    });
  };

  // ---------- matar legado de forma segura ----------
  function purgeLegacy() {
    document.getElementById("compareTray")?.remove();
    document.getElementById("compareToast")?.remove();
    document.querySelectorAll(".compare-tray").forEach(n => {
      if (n.id !== EL_ID) n.remove();
    });
  }

  // ---------- CSS propio ----------
  function ensureCss() {
    if (document.getElementById(CSS_ID)) return;
    const style = document.createElement("style");
    style.id = CSS_ID;
    style.textContent = `
      .compare-tray{position:fixed;bottom:16px;right:16px;z-index:1200;max-width:min(96vw,520px);}
      @media (max-width: 768px){ .compare-tray{right:12px;left:12px;max-width:unset;} }
      .compare-tray .compare-chip{display:flex;align-items:center;gap:8px;border:1px solid var(--border-color,#334155);border-radius:12px;padding:4px 6px;background:rgba(15,23,42,.75);backdrop-filter:blur(8px);}
      .compare-tray .cmp-thumb img{width:44px;height:44px;border-radius:8px;object-fit:cover;}
      .compare-tray .cmp-title{color:inherit;text-decoration:none;max-width:240px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
    `;
    document.head.appendChild(style);
  }

  // ---------- Bandeja flotante ----------
  const tray = (() => {
    let el;

    const render = () => {
      const items = read();

      if (!el) {
        purgeLegacy();
        ensureCss();

        el = document.createElement("div");
        el.id = EL_ID;
        el.className = "compare-tray card shadow-soft";
        el.innerHTML = `
          <div class="card-body p-2">
            <div class="d-flex align-items-center justify-content-between mb-2">
              <strong class="small">Comparador</strong>
              <div class="d-flex gap-2">
                <button class="btn btn-sm btn-outline-light" data-compare-share>Copiar enlace</button>
                <a class="btn btn-sm btn-primary" data-compare-go href="#">Comparar</a>
                <button class="btn btn-sm btn-outline-light" data-compare-clear>Vaciar</button>
              </div>
            </div>
            <div class="d-flex gap-2 flex-wrap" data-compare-list></div>
          </div>`;
        document.body.appendChild(el);

        el.addEventListener("click", (e) => {
          const rm = e.target.closest("[data-compare-remove]");
          if (rm) { remove(rm.getAttribute("data-id")); render(); updateButtons(); e.preventDefault(); return; }
          if (e.target.closest("[data-compare-clear]")) { clear(); render(); updateButtons(); e.preventDefault(); return; }
          if (e.target.closest("[data-compare-share]")) {
            const url = location.origin + "/comparar/?ids=" + idsStr();
            if (navigator.clipboard && window.isSecureContext) {
              const btn = e.target.closest("[data-compare-share]");
              const old = btn.textContent;
              navigator.clipboard.writeText(url).then(() => {
                btn.textContent = "Enlace copiado";
                setTimeout(() => (btn.textContent = old), 1200);
              });
            } else {
              prompt("Copiá este enlace:", url);
            }
            e.preventDefault();
          }
        });
      }

      const listEl = el.querySelector("[data-compare-list]");
      listEl.innerHTML = "";
      const ph = (window.APP_STATIC && window.APP_STATIC.placeholder) || "";

      items.forEach(it => {
        const node = document.createElement("div");
        node.className = "compare-chip";
        node.setAttribute("data-compare-item", it.id);
        node.innerHTML = `
          <div class="cmp-thumb"><img src="${it.img || ph}" onerror="this.src='${ph}'" alt=""></div>
          <a href="${it.url}" class="cmp-title">${it.title}</a>
          <button class="btn btn-sm btn-outline-light cmp-remove" data-compare-remove data-id="${it.id}" title="Quitar">✕</button>
        `;
        listEl.appendChild(node);
      });

      const go = el.querySelector("[data-compare-go]");
      if (items.length) {
        go.href = "/comparar/?ids=" + idsStr();
        go.textContent = `Comparar (${items.length})`;
        el.style.display = "block";
      } else {
        go.href = "#";
        go.textContent = "Comparar";
        el.style.display = "none";
      }
    };

    return { render };
  })();

  // ---------- Interacción botones ----------
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-compare-add]");
    if (!btn) return;
    e.preventDefault();
    const id    = btn.getAttribute("data-id");
    const title = btn.getAttribute("data-title") || "Item";
    const url   = btn.getAttribute("data-url")   || "#";
    const img   = btn.getAttribute("data-img")   || ((window.APP_STATIC && window.APP_STATIC.placeholder) || "");
    if (has(id)) remove(id); else add({ id, title, url, img });
    tray.render();
    updateButtons();
    document.dispatchEvent(new CustomEvent("compare:changed"));
  });

  // ---------- Init ----------
  window.addEventListener("DOMContentLoaded", () => {
    purgeLegacy();
    ensureCss();
    tray.render();
    updateButtons();
  });

  // mantener sincronía entre pestañas
  window.addEventListener("storage", (ev) => {
    if (ev.key === STORAGE_KEY) {
      tray.render();
      updateButtons();
      document.dispatchEvent(new CustomEvent("compare:changed"));
    }
  });
})();
