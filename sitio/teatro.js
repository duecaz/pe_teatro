// Lima Cultural: lo que depende del día (hoy, esta semana, pasado), los filtros, los guardados y el tema.
// El HTML ya trae todas las tarjetas (sirve sin JavaScript); aquí sólo se ordenan, se filtran y se esconden.
(function () {
  'use strict';

  // ── el día, en Lima ──
  const fmt = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Lima' }); // da AAAA-MM-DD
  const hoy = fmt.format(new Date());
  function sumarDias(iso, n) {
    const d = new Date(iso + 'T12:00:00Z');
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  }

  // ── qué es cada tarjeta ──
  function datos(el) {
    const d = el.dataset;
    const funciones = (d.funciones || '').split(' ').filter(Boolean).map(f => f.slice(0, 10));
    const desde = d.desde || '', hasta = d.hasta || desde;
    return {
      el, desde, hasta, funciones,
      permanente: d.permanente === '1',
      expo: d.expo === '1',
      parcial: d.parcial === '1',
      sinFecha: !desde && d.permanente !== '1',
      gratis: d.gratis === '1', ninos: d.ninos === '1',
      familia: d.familia, distrito: d.distrito, texto: d.texto || '', id: d.id,
    };
  }
  const enRango = (e, dia) => e.desde && e.desde <= dia && dia <= e.hasta;
  function ocurreEn(e, dia) {
    if (e.permanente) return true;
    if (e.funciones.includes(dia)) return true;
    if ((e.expo || e.parcial || !e.funciones.length) && enRango(e, dia)) return true;
    return false;
  }
  function pasado(e) {
    if (e.permanente || e.sinFecha) return false;
    const fin = [e.hasta, ...e.funciones].sort().pop();
    return fin < hoy;
  }
  const enLosProximos = (e, n) => { for (let i = 0; i < n; i++) if (ocurreEn(e, sumarDias(hoy, i))) return true; return false; };
  const enCartel = e => !pasado(e) && (e.permanente || e.sinFecha || (e.desde <= hoy && e.hasta > e.desde));

  // ── guardados (en este navegador, sin cuentas) ──
  const CLAVE = 'lc-guardados';
  function guardados() { try { return new Set(JSON.parse(localStorage.getItem(CLAVE) || '[]')); } catch (_) { return new Set(); } }
  function pintarGuardados() {
    const g = guardados();
    document.querySelectorAll('[data-guardar]').forEach(b => {
      const si = g.has(b.dataset.guardar);
      b.setAttribute('aria-pressed', si ? 'true' : 'false');
      b.textContent = b.classList.contains('guardar-grande') ? (si ? '★ Guardado' : '☆ Guardar') : (si ? '★' : '☆');
    });
  }
  document.addEventListener('click', ev => {
    const b = ev.target.closest('[data-guardar]');
    if (!b) return;
    ev.preventDefault();
    const g = guardados(), id = b.dataset.guardar;
    g.has(id) ? g.delete(id) : g.add(id);
    try { localStorage.setItem(CLAVE, JSON.stringify([...g])); } catch (_) {}
    pintarGuardados();
  });

  // ── tema claro / oscuro ──
  document.addEventListener('click', ev => {
    if (!ev.target.closest('.tema')) return;
    const raiz = document.documentElement;
    const oscuroAhora = raiz.dataset.tema ? raiz.dataset.tema === 'oscuro' : matchMedia('(prefers-color-scheme: dark)').matches;
    raiz.dataset.tema = oscuroAhora ? 'claro' : 'oscuro';
    try { localStorage.setItem('lc-tema', raiz.dataset.tema); } catch (_) {}
  });

  // ── portada: reparte las tarjetas en secciones ──
  function portada() {
    const todo = document.querySelector('[data-seccion="todo"]');
    if (!todo) return;
    const tarjetas = [...todo.querySelectorAll('.tarjeta')].map(datos);
    const g = guardados();
    const reglas = {
      hoy: e => !pasado(e) && ocurreEn(e, hoy),
      semana: e => !pasado(e) && !ocurreEn(e, hoy) && enLosProximos(e, 7),
      cartel: enCartel,
      pronto: e => e.desde > hoy,
      gratis: e => !pasado(e) && e.gratis,
      ninos: e => !pasado(e) && e.ninos,
      guardados: e => g.has(e.id),
    };
    for (const [clave, regla] of Object.entries(reglas)) {
      const sec = document.querySelector(`[data-seccion="${clave}"]`);
      const caja = sec.querySelector('.rejilla');
      caja.replaceChildren(...tarjetas.filter(regla).map(e => e.el.cloneNode(true)));
      sec.hidden = !caja.children.length;
    }
    tarjetas.forEach(e => { e.el.hidden = pasado(e); });
  }

  // ── explorar, lugar y archivo: filtros ──
  function filtrable() {
    const caja = document.querySelector('.filtrable');
    if (!caja) return;
    const tarjetas = [...caja.querySelectorAll('.tarjeta')].map(datos);
    const form = document.querySelector('.filtros');
    const vacio = document.querySelector('.vacio');
    const contador = document.querySelector('.contador');
    const norm = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

    if (form) { // los filtros vienen de la dirección, para poder compartirlos
      const p = new URLSearchParams(location.search);
      for (const el of form.elements) {
        if (!el.name || !p.has(el.name)) continue;
        el.type === 'checkbox' ? (el.checked = p.get(el.name) === '1') : (el.value = p.get(el.name));
      }
    }
    function aplicar() {
      const f = form ? Object.fromEntries(new FormData(form)) : {};
      const q = norm(f.q || '').trim().split(/\s+/).filter(Boolean);
      let n = 0;
      for (const e of tarjetas) {
        let ok = true;
        if (caja.classList.contains('solo-pasados')) ok = pasado(e);
        else if (caja.classList.contains('solo-vigentes')) ok = !pasado(e);
        else if (f.cuando === 'hoy') ok = !pasado(e) && ocurreEn(e, hoy);
        else if (f.cuando === 'semana') ok = !pasado(e) && enLosProximos(e, 7);
        else if (f.cuando === 'mes') ok = !pasado(e) && (enLosProximos(e, 30) || e.permanente || e.sinFecha);
        else if (f.cuando !== 'todo') ok = !pasado(e);
        if (ok && f.familia) ok = e.familia === f.familia;
        if (ok && f.distrito) ok = e.distrito === f.distrito;
        if (ok && f.gratis) ok = e.gratis;
        if (ok && f.ninos) ok = e.ninos;
        if (ok && q.length) { const t = norm(e.texto); ok = q.every(w => t.includes(w)); }
        e.el.hidden = !ok;
        if (ok) n++;
      }
      if (vacio) vacio.hidden = n > 0;
      if (contador) contador.textContent = n === 1 ? '1 evento' : `${n} eventos`;
      if (form) {
        const p = new URLSearchParams();
        for (const [k, v] of Object.entries(f)) if (v) p.set(k, v);
        history.replaceState(null, '', p.toString() ? '?' + p : location.pathname);
      }
    }
    if (form) form.addEventListener('input', aplicar);
    aplicar();
  }

  // ── detalle: avisa si ya pasó y tacha las funciones pasadas ──
  function detalle() {
    const art = document.querySelector('.detalle');
    if (!art) return;
    const e = datos(art);
    e.funciones = [...art.querySelectorAll('[data-funcion]')].map(li => li.dataset.funcion.slice(0, 10));
    art.querySelectorAll('[data-funcion]').forEach(li => li.classList.toggle('pasada', li.dataset.funcion.slice(0, 10) < hoy));
    art.querySelector('.aviso-pasado').hidden = !pasado(e);
  }

  portada();
  filtrable();
  detalle();
  pintarGuardados();
})();
