/* Peças usadas por todas as telas. */
'use strict';
const $ = (s, raiz = document) => raiz.querySelector(s);
const $$ = (s, raiz = document) => [...raiz.querySelectorAll(s)];

/* html`...` escapa tudo que entra. Nome digitado por alguém nunca vira código na página. */
class Seguro { constructor(t) { this.t = t; } toString() { return this.t; } }
const esc = v => String(v).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const _v = v => v == null || v === false ? '' : v instanceof Seguro ? v.t : Array.isArray(v) ? v.map(_v).join('') : esc(v);
const html = (p, ...vs) => new Seguro(p.reduce((s, t, i) => s + _v(vs[i - 1]) + t));
const por = (el, h) => { el.innerHTML = _v(h); return el; };

const ICONES = {
  agora: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  criancas: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.6-7 8-7s8 3 8 7"/>',
  relatorios: '<path d="M4 20V10M10 20V4M16 20v-7M21 20H3"/>',
  mais: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  entrar: '<path d="M12 5v14M5 12h14"/>', busca: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
  fechar: '<path d="M6 6l12 12M18 6 6 18"/>', abre: '<path d="m6 9 6 6 6-6"/>', vai: '<path d="m9 6 6 6-6 6"/>',
  camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
  alerta: '<path d="M12 4 2.5 20h19zM12 10v4M12 17v.5"/>', ok: '<path d="m5 13 4 4L19 7"/>',
  gota: '<path d="M12 3s7 7.5 7 12a7 7 0 0 1-14 0c0-4.5 7-12 7-12z"/>', porta: '<path d="M6 21V4h12v17M3 21h18M14.5 12v1"/>', voz: '<path d="M4 10v4h4l5 4V6L8 10zM17 9a4 4 0 0 1 0 6"/>', prato: '<path d="M7 3v18M4 3v5a3 3 0 0 0 6 0V3M17 21V3c-3 1-4 5-4 9h4"/>', fralda: '<path d="M3 7h18v3a9 9 0 0 1-18 0zM3 10c4 0 6 3 6 8M21 10c-4 0-6 3-6 8"/>', coracao: '<path d="M12 20s-8-5-8-11a4.5 4.5 0 0 1 8-2.8A4.5 4.5 0 0 1 20 9c0 6-8 11-8 11z"/>', fone: '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a1 1 0 0 1-1 1A15 15 0 0 1 4 5a1 1 0 0 1 1-1z"/>', qr: '<path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 18h2v2h-2zM18 14h2M14 20h2"/>', nuvem: '<path d="M7 18a4.5 4.5 0 0 1 0-9 5.5 5.5 0 0 1 10.5 1A4 4 0 0 1 17 18zM12 16v-5m-2 2 2-2 2 2"/>',
  zap: '<path d="M4 20l1.3-4A8 8 0 1 1 8 18.8z"/>', baixar: '<path d="M12 4v11m-5-5 5 5 5-5M5 20h14"/>',
  virar: '<path d="M4 12a8 8 0 0 1 14-5l2 2M20 4v5h-5M20 12a8 8 0 0 1-14 5l-2-2M4 20v-5h5"/>',
};
const ic = n => new Seguro(`<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${ICONES[n]}</svg>`);

/* ── Conversa com o servidor ── */
class ErroApi extends Error { constructor(m, d = {}, status = 0) { super(m); this.d = d; this.status = status; } }
/* `semRede` = o servidor não respondeu na última tentativa. Wi-fi ligado sem internet também conta. */
let semRede = false;
async function api(rota, metodo = 'GET', corpo, prazo = 15000) {
  let r, j;
  const corte = new AbortController(), relogio = setTimeout(() => corte.abort(), prazo);
  const op = {method: metodo, headers: {}, signal: corte.signal}, caiu = () => { rede(false); return new ErroApi('Sem internet. Isto precisa de conexão; tente quando ela voltar.', {rede: true}); };
  if (corpo instanceof Blob) { op.body = corpo; op.headers['Content-Type'] = corpo.type; }
  else if (corpo !== undefined) { op.body = JSON.stringify(corpo); op.headers['Content-Type'] = 'application/json'; }
  // Resposta que não é nossa (página de erro do provedor, servidor reiniciando) vale como sem conexão.
  try { r = await fetch(rota, op); j = await r.json(); } catch (e) { throw caiu(); } finally { clearTimeout(relogio); }
  rede(true);
  if (j.ok) return j;
  if (r.status === 401) { if (window.limparAparelho) await limparAparelho(); location.replace('/login'); await new Promise(() => {}); }
  if (j.trocar_senha && window.telaSenhaObrigatoria) window.telaSenhaObrigatoria();
  throw new ErroApi(j.erro || 'Algo deu errado.', j, r.status);
}
function rede(ok) { if (semRede === ok) { semRede = !ok; if (window.mostrarSituacao) mostrarSituacao(); } }
addEventListener('offline', () => rede(false));

function avisar(texto, tipo = 'ok') {
  const a = document.createElement('div');
  a.className = 'aviso ' + tipo; a.textContent = texto;
  const caixa = $('#avisos');
  caixa.replaceChildren(a);       // só o último: aviso velho em cima da tela atrapalha
  // Reabre por cima de tudo: com uma janela aberta, o aviso ficaria escondido atrás dela.
  if (caixa.showPopover) { if (caixa.matches(':popover-open')) caixa.hidePopover(); caixa.showPopover(); }
  setTimeout(() => a.remove(), tipo === 'erro' ? 6000 : 3500);
}

/* Botão que chama o servidor: trava enquanto espera (sem toque duplo) e mostra o erro. */
async function comBotao(btn, fn) {
  if (btn && btn.disabled) return;
  if (btn) { btn.disabled = true; btn.setAttribute('aria-busy', 'true'); }
  try { return await fn(); }
  catch (e) { if (!(e instanceof ErroApi)) console.error(e); avisar(e instanceof ErroApi ? e.message : 'Algo deu errado. Tente de novo.', 'erro'); }
  finally { if (btn) { btn.disabled = false; btn.removeAttribute('aria-busy'); } }
}

/* ── Janela (sobe do rodapé no celular, centraliza no tablet e PC) ── */
function janela(titulo, conteudo, {larga = false, aoFechar} = {}) {
  const d = document.createElement('dialog');
  d.className = 'janela' + (larga ? ' larga' : '');
  por(d, html`<header><h2>${titulo}</h2><button type="button" class="so-icone" data-fechar aria-label="Fechar">${ic('fechar')}</button></header><div class="miolo">${conteudo}</div>`);
  document.body.append(d);
  d.addEventListener('click', e => { if (e.target.closest('[data-fechar]')) d.close(); });
  d.addEventListener('close', () => { d.remove(); if (aoFechar) aoFechar(); });
  d.showModal();
  return d;
}
function confirmar(titulo, texto, botao, perigo = true) {
  return new Promise(ok => {
    let r = false;
    const d = janela(titulo, html`<p>${texto}</p><footer><button class="btn" data-fechar>Voltar</button><button class="btn ${perigo ? 'perigo' : 'principal'}" data-sim>${botao}</button></footer>`, {aoFechar: () => ok(r)});
    $('[data-sim]', d).onclick = () => { r = true; d.close(); };
  });
}

/* ── Formatos ── */
const FUSO = 'America/Sao_Paulo';
const _f = o => new Intl.DateTimeFormat('pt-BR', {timeZone: FUSO, ...o});
const fHora = _f({hour: '2-digit', minute: '2-digit'}), fDia = _f({day: '2-digit', month: '2-digit'}),
  fDiaAno = _f({day: '2-digit', month: '2-digit', year: 'numeric'}), fSemana = _f({weekday: 'long', day: 'numeric', month: 'long'});
const hora = s => fHora.format(new Date(s)), dia = s => fDia.format(new Date(s)), diaAno = s => fDiaAno.format(new Date(s));
/* 'AAAA-MM-DD' é data pura: meio-dia evita cair no dia anterior por causa do fuso. */
const dataPura = s => new Date(s + 'T12:00:00-03:00');
const isoDia = d => new Intl.DateTimeFormat('en-CA', {timeZone: FUSO, year: 'numeric', month: '2-digit', day: '2-digit'}).format(d);
const paraCampo = s => { const d = new Date(s); return `${isoDia(d)}T${fHora.format(d)}`; };
const duracao = m => { if (m == null) return '–'; m = Math.max(0, Math.round(m)); const h = Math.floor(m / 60), r = m % 60; return h ? `${h}h${r ? String(r).padStart(2, '0') : ''}` : `${r} min`; };
const num = n => n == null ? '–' : n.toLocaleString('pt-BR');
const pl = (n, um, varios) => `${num(n)} ${n === 1 ? um : varios}`;
const tel = t => t.length === 11 ? `(${t.slice(0, 2)}) ${t.slice(2, 7)}-${t.slice(7)}` : `(${t.slice(0, 2)}) ${t.slice(2, 6)}-${t.slice(6)}`;
/* CPF: opcional no balcão. Quem não é gestor recebe do servidor só o miolo (***.456.789-**). */
const fmtCpf = c => c.replace(/(\d{3})(\d{3})(\d{3})(\d{2})/, '$1.$2.$3-$4'), ocultaCpf = c => c && !c.includes('*') ? `***.${c.slice(3, 6)}.${c.slice(6, 9)}-**` : c || null;
function cpfValido(v) {
  const d = v.replace(/\D/g, ''), conta = n => [...d.slice(0, n)].reduce((s, x, i) => s + x * (n + 1 - i), 0) * 10 % 11 % 10;
  return d.length === 11 && !/^(\d)\1+$/.test(d) && conta(9) === +d[9] && conta(10) === +d[10];
}
/* Põe a máscara quando termina de digitar, sem brigar com quem corrige no meio. */
const mascararCpf = x => { const n = x.value.replace(/\D/g, ''); if (n.length === 11 && x.selectionStart === x.value.length) x.value = fmtCpf(n); };
const semAcento = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const mesmoNome = (a, b) => semAcento(a).trim().split(/\s+/).join(' ') === semAcento(b).trim().split(/\s+/).join(' ');
const juntar = l => l.length < 2 ? l.join('') : l.slice(0, -1).join(', ') + ' e ' + l[l.length - 1];
const primeiro = n => n.trim().split(' ')[0];
const MESES = v => { const a = Math.floor(v / 12), m = v % 12; return [a && pl(a, 'ano', 'anos'), m && pl(m, 'mês', 'meses')].filter(Boolean).join(' e '); };
function mesesDe(nasc) { const [a, m, d] = nasc.split('-').map(Number), [ha, hm, hd] = isoDia(new Date()).split('-').map(Number); return (ha - a) * 12 + hm - m - (hd < d ? 1 : 0); }
/* Aviso de idade: academia sem idade mínima, ou criança já na idade, não mostra nada. */
const foraDaIdade = (nasc, minimo) => !!(minimo && nasc && mesesDe(nasc) >= 0 && mesesDe(nasc) < minimo);
function idade(nasc) {
  if (!nasc) return '';
  const meses = mesesDe(nasc);
  return meses < 24 ? pl(Math.max(0, meses), 'mês', 'meses') : pl(Math.floor(meses / 12), 'ano', 'anos');
}
function haQuanto(s) {
  const d = Math.round((dataPura(isoDia(new Date())) - dataPura(isoDia(new Date(s)))) / 864e5);
  return d <= 0 ? 'hoje' : d === 1 ? 'ontem' : `há ${d} dias`;
}
const zapUrl = (t, msg) => `https://wa.me/55${t}?text=${encodeURIComponent(msg)}`;

/* Foto, ou as iniciais. A cor sai do nome: a mesma criança tem sempre a mesma. */
function rosto(nome, foto, classe = '') {
  if (foto) return html`<img class="rosto ${classe}" src="${foto}" alt="">`;
  const p = nome.trim().split(/\s+/), ini = (p[0][0] + (p.length > 1 ? p[p.length - 1][0] : '')).toUpperCase();
  const cor = [...nome].reduce((s, c) => (s * 31 + c.codePointAt(0)) >>> 0, 7) % 6;
  return html`<span class="rosto cor${cor} ${classe}" aria-hidden="true">${ini}</span>`;
}

/* ── Câmera: funciona na webcam do PC, no tablet e no celular; se não houver, abre os arquivos ── */
const LADO = 480;
function recortar(fonte, w, h) {
  const l = Math.min(w, h), c = document.createElement('canvas');
  c.width = c.height = LADO;
  c.getContext('2d').drawImage(fonte, (w - l) / 2, (h - l) / 2, l, l, 0, 0, LADO, LADO);
  return new Promise(ok => c.toBlob(ok, 'image/jpeg', 0.85));
}
function tirarFoto(titulo) {
  return new Promise(ok => {
    let fluxo, blob = null, lado = 'environment', aberta = true;
    const parar = () => { if (fluxo) fluxo.getTracks().forEach(t => t.stop()); fluxo = null; };
    const d = janela(titulo, html`<div class="visor"><video playsinline muted></video><p>Abrindo a câmera…</p></div>
      <footer><label class="btn">Escolher arquivo<input type="file" accept="image/*" class="escondido"></label>
      <button class="btn" data-virar hidden>${ic('virar')} Virar</button>
      <button class="btn principal" data-clique disabled>${ic('camera')} Tirar foto</button></footer>`,
      {aoFechar: () => { aberta = false; parar(); ok(blob); }});
    const video = $('video', d), msg = $('.visor p', d), clique = $('[data-clique]', d);
    const abrir = async () => {
      parar(); clique.disabled = true;
      try {
        const f = await navigator.mediaDevices.getUserMedia({video: {facingMode: lado, width: {ideal: 1280}}, audio: false});
        if (!aberta) return f.getTracks().forEach(t => t.stop());
        fluxo = f; video.srcObject = f; await video.play();
        video.classList.toggle('espelho', lado === 'user');
        msg.hidden = true; clique.disabled = false;
        const cams = (await navigator.mediaDevices.enumerateDevices()).filter(x => x.kind === 'videoinput');
        $('[data-virar]', d).hidden = cams.length < 2;
      } catch (e) { msg.hidden = false; msg.textContent = 'Não consegui abrir a câmera. Libere a permissão no navegador ou escolha um arquivo.'; }
    };
    $('[data-virar]', d).onclick = () => { lado = lado === 'user' ? 'environment' : 'user'; abrir(); };
    clique.onclick = async () => { blob = await recortar(video, video.videoWidth, video.videoHeight); d.close(); };
    $('input[type=file]', d).onchange = async e => {
      const f = e.target.files[0];
      if (!f) return;
      try { const img = await createImageBitmap(f); blob = await recortar(img, img.width, img.height); d.close(); }
      catch (x) { avisar('Não consegui ler esta imagem. Tente outra.', 'erro'); }
    };
    abrir();
  });
}
