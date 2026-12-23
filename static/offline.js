/* O app funciona no aparelho e conversa com o servidor quando dá.
 *
 * - `base` (crianças e responsáveis) e `quadro` (quem está lá) são a última cópia do servidor;
 * - `fila` são os registros feitos aqui: cada um é gravado no aparelho ANTES de tentar subir;
 * - a tela mostra sempre cópia + fila, então com ou sem internet ela funciona igual.
 *
 * Um registro só sai da fila depois que o servidor confirmou E a cópia nova chegou. */
'use strict';

/* ── Banco do navegador (IndexedDB) ── */
const cofre = (() => {
  let abre;
  const banco = () => abre = abre || new Promise((ok, ruim) => {
    const p = indexedDB.open('joga-kids', 1);
    p.onupgradeneeded = () => { p.result.createObjectStore('copia'); p.result.createObjectStore('fila', {keyPath: 'id'}); };
    p.onsuccess = () => ok(p.result); p.onerror = () => ruim(p.error);
  });
  const usar = async (loja, modo, fn) => {
    const b = await banco();
    return new Promise((ok, ruim) => { const t = b.transaction(loja, modo), r = fn(t.objectStore(loja)); t.oncomplete = () => ok(r && r.result); t.onerror = t.onabort = () => ruim(t.error); });
  };
  return {
    ler: k => usar('copia', 'readonly', l => l.get(k)), guardar: (k, v) => usar('copia', 'readwrite', l => l.put(v, k)),
    limpar: () => usar('copia', 'readwrite', l => l.clear()), fila: () => usar('fila', 'readonly', l => l.getAll()),
    por: op => usar('fila', 'readwrite', l => l.put(op)), tirar: id => usar('fila', 'readwrite', l => l.delete(id)),
  };
})();

let base = {versao: 0, criancas: []}, quadro = {presentes: [], sairam: []}, fila = [], difRelogio = 0, seqFila = 0;
const DIAS_SEM_CONTATO = 3;
const agoraServidor = () => new Date(Date.now() + difRelogio);
const novoId = () => crypto.randomUUID ? crypto.randomUUID() : '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, c => (+c ^ crypto.getRandomValues(new Uint8Array(1))[0] & 15 >> +c / 4).toString(16));
const minhas = estado => fila.filter(o => o.ac === eu.academia_id && (!estado || o.estado === estado));

/* Sair ou perder o acesso apaga nomes, telefones e fotos deste aparelho. A fila fica: é registro que
 * ainda não subiu, e sobe quando alguém da mesma academia entrar. */
window.limparAparelho = async () => { try { await cofre.limpar(); await caches.delete('kids-fotos'); } catch (e) { console.warn(e); } };

async function carregarCopia() {
  const [b, q, f, d] = await Promise.all([cofre.ler('base'), cofre.ler('quadro'), cofre.fila(), cofre.ler('dif')]);
  if (b) base = b; if (q) quadro = q; difRelogio = d || 0;
  fila = f.sort((x, y) => x.n - y.n);
  // Ficou sem resposta porque o app fechou no meio: a pessoa já foi embora achando que valeu.
  for (const o of fila) if (o.estado === 'recusado') o.estado = 'atencao'; else if (o.estado === 'pendente') o.offline = true;
}

/* ── Registrar ── */
async function enfileirar(tipo, dados, local, em, extra) {
  const op = {id: novoId(), n: Date.now() * 1000 + (seqFila++ % 1000), ac: eu.academia_id, por: eu.id, tipo, dados, local, informado: !!em,
    em: em ? em + ':00-03:00' : agoraServidor().toISOString(), offline: semRede, estado: 'pendente', tentativas: 0, ...extra};
  try { await cofre.por(op); }
  catch (e) { console.error(e); if (semRede) throw new ErroApi('Este aparelho não deixou guardar o registro. Libere espaço ou use outro aparelho.'); }
  fila.push(op);
  return op;
}
/* Devolve {op, guardado}. guardado = ficou no aparelho e sobe depois. Recusa do servidor vira erro na tela. */
async function fazer(tipo, dados, local, em) {
  const op = await enfileirar(tipo, dados, local, em), envio = sincronizar();
  if (!semRede) await Promise.race([envio, new Promise(ok => setTimeout(ok, 4000))]);
  if (op.estado === 'recusado') { tirarDaFila(op); await cofre.tirar(op.id); throw new ErroApi(op.erro); }
  const guardado = op.estado === 'pendente';
  if (guardado) { op.offline = true; await cofre.por(op).catch(() => {}); }
  redesenhar();
  return {op, guardado};
}
const tirarDaFila = op => { fila = fila.filter(o => o.id !== op.id); };
const recado = (texto, r) => avisar(r.guardado ? `${texto} Guardado no aparelho.` : texto);

/* ── Subir ── */
let corrente = Promise.resolve(), esperando = 0;
function sincronizar() {
  esperando++;
  const uma = () => navigator.locks ? navigator.locks.request('joga-kids-envio', rodada) : rodada();
  return corrente = corrente.then(uma).catch(e => { if (!(e instanceof ErroApi)) console.error(e); else if (!e.d.rede) mostrarSituacao(e.message); }).finally(() => { esperando--; });
}

/* 'op:<código>' vira o número que o servidor deu, em tudo que ainda depende dele. */
async function trocarCodigos(op) {
  const de = 'op:' + op.id, r = op.res, para = {};
  if (r.visita_id && op.tipo === 'entrada') para[de] = r.visita_id;
  if (op.tipo === 'crianca') para[de] = r.crianca_id;
  if (r.responsaveis) { r.responsaveis.forEach((id, i) => para[`${de}:${i}`] = id); }
  for (const o of fila) {
    let mudou = false;
    const troca = alvo => { for (const k in alvo) if (typeof alvo[k] === 'string') { if (para[alvo[k]]) { alvo[k] = para[alvo[k]]; mudou = true; } } else if (alvo[k] && typeof alvo[k] === 'object') troca(alvo[k]); };
    troca(o.dados); troca(o.local);
    if (mudou) await cofre.por(o).catch(() => {});
  }
}

async function rodada() {
  if (!eu || !eu.academia_id) return;
  // Outra aba pode ter mexido na fila.
  const gravada = await cofre.fila().catch(() => null);
  if (gravada) { const tem = new Map(gravada.map(o => [o.id, o])); for (const o of gravada) if (!fila.some(x => x.id === o.id)) fila.push(o); fila = fila.filter(o => tem.has(o.id) || o.estado === 'pendente').sort((a, b) => a.n - b.n); }

  const pend = minhas('pendente').filter(o => o.tipo !== 'foto');
  for (let i = 0; i < pend.length; i += 40) {
    const parte = pend.slice(i, i + 40), ops = parte.map(o => {
      const d = {...o.dados};
      if (o.tipo === 'entrada' && o.offline) { const s = pend.find(x => x.tipo === 'saida' && x.dados.visita_id === 'op:' + o.id); if (s) d.saida_prevista = s.em; }
      return {id: o.id, tipo: o.tipo, por: o.por, em: o.em, informado: o.informado, offline: o.offline, dados: d};
    });
    const {resultados} = await api('/api/lote', 'POST', {ops}, 12000);
    for (const [k, o] of parte.entries()) {
      const r = resultados[k];
      if (r.ok) { o.estado = 'enviado'; o.res = r; await trocarCodigos(o); }
      else if (r.status >= 500 && ++o.tentativas < 20) { /* tenta de novo na próxima */ }
      // Recusado com offline=false, mas a tela já tinha seguido em frente: volta como offline.
      else if (o.offline && !ops[k].offline) continue;
      else { o.estado = o.offline ? 'atencao' : 'recusado'; o.erro = r.erro; }
      await cofre.por(o).catch(() => {});
    }
  }
  for (const o of minhas('pendente').filter(o => o.tipo === 'foto' && typeof o.dados.dono === 'number')) {
    try { await api(`/api/fotos/${o.dados.de}/${o.dados.dono}`, 'PUT', o.blob, 30000); o.estado = 'enviado'; o.res = {}; }
    catch (e) { if (e.d.rede || e.status === 403) throw e; if (e.status < 500 || ++o.tentativas >= 20) { o.estado = 'atencao'; o.erro = e.message; } }
    await cofre.por(o).catch(() => {});
  }

  const enviados = minhas('enviado'), q = await api('/api/agora', 'GET', undefined, 10000);
  difRelogio = new Date(q.agora) - Date.now();        // o relógio que vale é o do servidor
  if (q.versao !== base.versao || enviados.some(o => o.tipo === 'crianca' || o.tipo === 'foto')) {
    base = await api('/api/base', 'GET', undefined, 20000);
    await cofre.guardar('base', base).catch(() => {});
    limparFotosVelhas();
  }
  quadro = q;
  for (const o of enviados) { tirarDaFila(o); await cofre.tirar(o.id).catch(() => {}); }
  await Promise.all([cofre.guardar('quadro', quadro), cofre.guardar('dif', difRelogio), cofre.guardar('contato', Date.now())]).catch(() => {});
  // A foto de quem pode buscar precisa abrir na saída mesmo se a internet cair agora.
  for (const p of quadro.presentes) for (const f of [p.foto, ...p.responsaveis.map(r => r.foto)]) if (f) new Image().src = f;
  redesenhar();
}
async function limparFotosVelhas() {
  if (!window.caches) return;
  const valem = new Set(base.criancas.flatMap(c => [c.foto, ...c.responsaveis.map(r => r.foto)]).filter(Boolean)), c = await caches.open('kids-fotos');
  for (const k of await c.keys()) { const u = new URL(k.url); if (!valem.has(u.pathname + u.search)) await c.delete(k); }
}

/* ── O que a tela mostra: cópia do servidor + fila ── */
const urlsBlob = new Map();
const urlBlob = o => { if (!urlsBlob.has(o.id)) urlsBlob.set(o.id, URL.createObjectURL(o.blob)); return urlsBlob.get(o.id); };
function vista() {
  const cs = new Map(base.criancas.map(c => [c.id, {...c, responsaveis: c.responsaveis.map(r => ({...r}))}]));
  let presentes = quadro.presentes.map(p => ({...p})), sairam = quadro.sairam.map(s => ({...s}));
  for (const o of minhas()) {
    if (o.estado !== 'pendente' && o.estado !== 'enviado') continue;
    const d = o.dados, espera = o.estado === 'pendente';
    if (o.tipo === 'crianca') {
      const id = o.res ? o.res.crianca_id : 'op:' + o.id;
      if (!cs.has(id)) cs.set(id, {id, nome: d.nome, nascimento: d.nascimento, alerta: d.alerta, nao_pode_buscar: d.nao_pode_buscar, foto: null, visitas: 0, ultima: null, termo: false, conferir: false, autorizou_foto: d.autorizou_foto, espera,
        responsaveis: d.responsaveis.map((r, i) => ({...r, cpf: ocultaCpf(r.cpf), novo: false, id: o.res ? o.res.responsaveis[i] : r.id || `op:${o.id}:${i}`, foto: r.id && [...cs.values()].flatMap(c => c.responsaveis).find(x => x.id === r.id)?.foto || null}))});
    } else if (o.tipo === 'foto') {
      for (const c of cs.values()) { if (d.de === 'crianca' && c.id === d.dono) c.foto = urlBlob(o); if (d.de === 'responsavel') for (const r of c.responsaveis) if (r.id === d.dono) r.foto = urlBlob(o); }
    } else if (o.tipo === 'vincular') {
      const id = o.res ? o.res.responsaveis[0] : `op:${o.id}:0`;
      for (const k of d.criancas) { const c = cs.get(k); if (c && !c.responsaveis.some(r => r.id === id)) c.responsaveis.push({...d.responsavel, id, foto: null, novo: false}); }
    } else if (o.tipo === 'entrada') {
      const c = cs.get(d.crianca_id); if (!c) continue;
      c.visitas++; c.ultima = o.em; c.conferir = false; for (const r of c.responsaveis) if (r.id === d.trouxe_id) r.novo = false;
      if (!presentes.some(p => p.crianca_id === c.id)) presentes.push({id: o.res ? o.res.visita_id : 'op:' + o.id, crianca_id: c.id, nome: c.nome, alerta: c.alerta, nascimento: c.nascimento, foto: c.foto, responsaveis: c.responsaveis, obs: d.obs, entrada_em: o.em, trouxe_id: d.trouxe_id, trouxe_nome: d.trouxe_nome, espera});
    } else {
      const p = presentes.find(p => p.id === d.visita_id) || presentes.find(p => p.crianca_id === o.local.crianca_id);
      if (!p) continue;
      presentes = presentes.filter(x => x !== p);
      if (o.tipo === 'saida') sairam.unshift({id: p.id, crianca_id: p.crianca_id, nome: p.nome, entrada_em: p.entrada_em, saida_em: o.em < p.entrada_em ? p.entrada_em : o.em, retirou_nome: d.retirou_nome, retirou_autorizado: !!d.retirou_id, espera});
    }
  }
  const hoje = isoDia(agoraServidor());
  for (const p of presentes) { p.de_outro_dia = isoDia(new Date(p.entrada_em)) !== hoje; const c = cs.get(p.crianca_id); if (c) { c.dentro = true; p.responsaveis = c.responsaveis; p.foto = p.foto || c.foto; } }
  sairam = sairam.filter(s => isoDia(new Date(s.saida_em)) === hoje);
  presentes.sort((a, b) => new Date(a.entrada_em) - new Date(b.entrada_em));
  return {criancas: [...cs.values()], presentes, sairam};
}
function procurar(q, ordem) {
  const t = semAcento(q).trim(), soNum = t && !/[a-z]/.test(t) && t.replace(/\D/g, ''), termos = soNum ? [soNum] : t.split(/\s+/).filter(Boolean);
  // CPF inteiro digitado: compara com o miolo, que é o que fica no aparelho.
  const miolo = soNum && cpfValido(soNum) && ocultaCpf(soNum);
  const cs = vista().criancas.filter(c => { if (!termos.length || miolo && c.responsaveis.some(r => r.cpf === miolo)) return true; const alvo = semAcento(c.nome + ' ' + c.responsaveis.map(r => `${r.nome} ${r.telefone}`).join(' ')); return termos.every(x => alvo.includes(x)); });
  const nome = (a, b) => a.nome.localeCompare(b.nome, 'pt-BR');
  // Na entrada: primeiro quem acabou de se cadastrar pelo QR, depois quem veio por último; quem já está lá, no fim.
  return cs.sort(ordem === 'nome' ? nome : (a, b) => !!a.dentro - !!b.dentro || !!b.conferir - !!a.conferir || (b.ultima || '').localeCompare(a.ultima || '') || nome(a, b));
}

/* ── Faixa no topo ── */
window.mostrarSituacao = msg => {
  const f = $('#situacao'); if (!f || !eu || !eu.academia_id) return;
  const n = minhas('pendente').filter(o => o.offline && o.tipo !== 'foto').length, ruins = minhas('atencao').length;
  f.classList.toggle('atencao-fila', !!ruins && !semRede);
  f.hidden = !(semRede || n || ruins || typeof msg === 'string');
  por(f, html`${semRede ? html`<b>Sem internet, pode continuar.</b> ${n ? `${pl(n, 'registro guardado', 'registros guardados')} neste aparelho, ${n === 1 ? 'sobe sozinho' : 'sobem sozinhos'} quando voltar.` : 'Entradas e saídas ficam guardadas e sobem quando voltar.'}` : typeof msg === 'string' ? msg : n ? `Enviando ${pl(n, 'registro', 'registros')}…` : ''}
    ${ruins ? html`<button class="texto-btn" data-atencao>${pl(ruins, 'registro precisa', 'registros precisam')} de atenção</button>` : ''}`);
};
document.addEventListener('click', e => { if (e.target.closest('[data-atencao]')) janelaAtencao(); });
function janelaAtencao() {
  const nomes = {crianca: 'Cadastro', vincular: 'Responsável', entrada: 'Entrada', saida: 'Saída', cancelar: 'Cancelamento', foto: 'Foto'};
  const d = janela('Registros que não foram aceitos', html`<p>Estes registros foram feitos sem internet e o servidor não aceitou. Anote ou lance de novo, e depois tire da lista.</p><ul class="lista">${minhas('atencao').map(o => html`<li class="linha"><span class="meio"><b>${nomes[o.tipo]}: ${(o.local && o.local.nome) || o.dados.nome || ''}</b><span>${dia(o.em)} às ${hora(o.em)}${o.dados.retirou_nome ? ` · saiu com ${o.dados.retirou_nome}` : o.dados.trouxe_nome ? ` · com ${o.dados.trouxe_nome}` : ''}</span><span>${o.erro}</span></span><button class="btn pequeno" data-tirar-op="${o.id}">Tirar</button></li>`)}</ul>`);
  $$('[data-tirar-op]', d).forEach(b => b.onclick = async () => { const o = fila.find(x => x.id === b.dataset.tirarOp); if (o) { tirarDaFila(o); await cofre.tirar(o.id); } b.closest('li').remove(); mostrarSituacao(); if (!minhas('atencao').length) d.close(); });
}
const redesenhar = () => { mostrarSituacao(); if (window.aoMudarDados) aoMudarDados(); };

/* Vários aparelhos ao mesmo tempo: relê a cada 15 s, ao voltar para a tela e quando a internet volta. */
const reler = () => { if (eu && eu.academia_id && !document.hidden && !esperando) sincronizar(); };
setInterval(reler, 15000);
document.addEventListener('visibilitychange', reler);
addEventListener('online', reler);
