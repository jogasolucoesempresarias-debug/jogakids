/* Telas do dia a dia: Agora, Famílias, Mais e (para a plataforma) Academias. */
'use strict';
let eu = null, atual = null;
const NOME = document.body.dataset.nome;
const PARENTESCOS = ['Mãe', 'Pai', 'Avó', 'Avô', 'Tia', 'Tio', 'Irmã', 'Irmão', 'Babá', 'Outro'];

const TELAS = {
  agora: {nome: 'Agora', icone: 'agora', abre: telaAgora, papeis: ['gestor', 'monitor']},
  criancas: {nome: 'Famílias', icone: 'criancas', abre: telaCriancas, papeis: ['gestor', 'monitor']},
  relatorios: {nome: 'Relatórios', icone: 'relatorios', abre: telaRelatorios, papeis: ['gestor']},
  academias: {nome: 'Academias', icone: 'criancas', abre: telaAcademias, papeis: ['plataforma']},
  mais: {nome: 'Mais', icone: 'mais', abre: telaMais, papeis: ['gestor', 'monitor', 'plataforma']},
};
const minhasTelas = () => Object.keys(TELAS).filter(t => TELAS[t].papeis.includes(eu.papel));

async function abrir(t) {
  if (!minhasTelas().includes(t)) t = minhasTelas()[0];
  atual = t;
  if (location.hash !== '#' + t) history.replaceState(null, '', '#' + t);
  document.title = `${TELAS[t].nome} · ${NOME}`;
  por($('#nav'), html`<div class="marca"><img src="/static/joga-mark.svg" alt="" width="34" height="34">${NOME}</div>${minhasTelas().map(k =>
    html`<button data-ir="${k}" ${k === t ? new Seguro('aria-current="page"') : ''}>${ic(TELAS[k].icone)}${TELAS[k].nome}</button>`)}`);
  scrollTo(0, 0); vigiarTempo();
  try { await TELAS[t].abre($('#tela')); }
  catch (e) { if (!(e instanceof ErroApi)) console.error(e); por($('#tela'), html`<div class="vazio"><b>Não deu para abrir esta tela</b>${e.message}<br><br><button class="btn" data-ir="${t}">Tentar de novo</button></div>`); }
}
document.addEventListener('click', e => {
  const ir = e.target.closest('[data-ir]'); if (ir) abrir(ir.dataset.ir);
  const fi = e.target.closest('[data-ficha]'); if (fi) comBotao(fi, () => ficha(fi.dataset.ficha));
});
addEventListener('hashchange', () => { if (location.hash.slice(1) !== atual) abrir(location.hash.slice(1)); });

/* ───────── Agora ───────── */
async function telaAgora(tela) {
  por(tela, html`<div id="placar"></div><section class="secao" id="chegando"></section><section class="secao" id="presentes"></section><section class="secao" id="sairam"></section>`);
  desenharQuadro();
  if (!esperando) sincronizar();
}
window.aoMudarDados = () => { vigiarTempo(); if (atual === 'agora' && $('#placar')) desenharQuadro(); if (atual === 'criancas' && window.refazerBusca) refazerBusca(); };
/* O tempo de cada criança anda na tela mesmo sem internet. */
setInterval(() => { vigiarTempo(); if (atual === 'agora' && $('#placar') && !document.hidden) desenharQuadro(); }, 30000);
/* Passou do tempo máximo: número no menu, em qualquer tela, e um aviso com som na hora em que passa. */
const jaAvisei = new Set();
function vigiarTempo() {
  if (!eu || !eu.academia_id || !$('#nav [data-ir=agora]')) return;
  const lim = eu.limite_min, ps = lim ? vista().presentes.filter(p => !p.de_outro_dia && minutosDentro(p) > lim) : [], b = $('#nav [data-ir=agora]');
  let c = $('.conta', b); if (!c) { c = document.createElement('span'); c.className = 'conta num'; b.append(c); }
  c.hidden = !ps.length; c.textContent = ps.length; c.setAttribute('aria-label', `${pl(ps.length, 'criança passou', 'crianças passaram')} do tempo`);
  // Só quem passou agora há pouco: abrir o app no fim do dia não pode disparar uma fila de avisos.
  const novas = ps.filter(p => !jaAvisei.has(p.crianca_id + p.entrada_em) && minutosDentro(p) - lim < 5);
  ps.forEach(p => jaAvisei.add(p.crianca_id + p.entrada_em));
  if (!novas.length) return;
  avisar(`${juntar(novas.map(p => primeiro(p.nome)))} ${novas.length > 1 ? 'passaram' : 'passou'} de ${duracao(lim)}. Chame o responsável.`, 'erro');
  if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
  try { const a = new AudioContext(), o = a.createOscillator(), g = a.createGain(); o.frequency.value = 880; g.gain.value = .15; o.connect(g).connect(a.destination); o.start(); o.stop(a.currentTime + .35); o.onended = () => a.close(); } catch (e) { /* sem som neste aparelho */ }
}
const avisoIdade = c => foraDaIdade(c.nascimento, eu.idade_min_meses) ? html`<p class="atencao"><b>Abaixo da idade mínima:</b> ${primeiro(c.nome || 'A criança')} tem ${idade(c.nascimento)} e a área kids recebe a partir de ${MESES(eu.idade_min_meses)}.</p>` : '';
const minutosDentro = p => (agoraServidor() - new Date(p.entrada_em)) / 6e4;
const seloEspera = x => x.espera ? html` <span class="selo">${ic('nuvem')} no aparelho</span>` : '';

function desenharQuadro() {
  const {presentes: ps, sairam, criancas} = vista(), n = ps.length, cheia = eu.capacidade && n >= eu.capacidade;
  por($('#placar'), html`<div class="placar"><div class="quantas"><b>${n}</b><span>${n === 1 ? 'criança' : 'crianças'} na área kids agora<small>${eu.capacidade ? (cheia ? `Lotação de ${eu.capacidade} atingida · ` : `de ${eu.capacidade} vagas · `) : ''}${pl(sairam.length, 'já saiu hoje', 'já saíram hoje')}</small></span></div><button class="btn principal grande" data-entrada>${ic('entrar')} Dar entrada</button></div>`);
  const novos = criancas.filter(c => c.conferir && !c.dentro);
  por($('#chegando'), novos.length ? html`<header><h2>Cadastros novos pelo QR code</h2></header><ul class="lista">${novos.slice(0, 5).map(c => html`<li class="linha">${rosto(c.nome, c.foto)}<span class="meio"><b>${c.nome}</b><span>${c.responsaveis.map(r => r.nome).join(', ')}</span></span><button class="btn pequeno principal" data-entrar-c="${c.id}">Dar entrada</button></li>`)}${novos.length > 5 ? html`<li class="linha"><span class="meio fraco">e mais ${novos.length - 5}. Use “Dar entrada” para achar pelo nome.</span></li>` : ''}</ul>` : '');
  $('#chegando').hidden = !novos.length;
  por($('#presentes'), n ? html`${novos.length ? html`<header><h2>Na área kids</h2></header>` : ''}<ul class="lista">${ps.map(p => {
    const m = minutosDentro(p), lim = eu.limite_min, passou = p.de_outro_dia || (lim && m > lim);
    return html`<li class="presente ${passou ? 'passou' : ''}">${rosto(p.nome, p.foto)}
      <button class="quem" data-ficha="${p.crianca_id}"><b>${p.nome}</b><span>${[idade(p.nascimento), p.trouxe_nome && `com ${p.trouxe_nome}`].filter(Boolean).join(' · ')}</span>${p.alerta ? html`<br><span class="selo alerta">${ic('alerta')} ${p.alerta}</span>` : ''}${p.obs ? html`<br><span class="selo">${p.obs}</span>` : ''}${p.espera ? html`<br>${seloEspera(p)}` : ''}</button>
      <div class="tempo num">${p.de_outro_dia ? 'sem saída' : duracao(m)}<small>${p.de_outro_dia ? `desde ${dia(p.entrada_em)} ${hora(p.entrada_em)}` : passou ? `passou ${duracao(m - lim)}` : `desde ${hora(p.entrada_em)}`}</small></div>
      <div class="acoes"><button class="btn" data-chamar="${p.id}">${ic('zap')} Chamar</button><button class="btn escuro" data-saida="${p.id}">Dar saída</button></div>
      ${lim && !p.de_outro_dia ? html`<div class="barra"><i style="width:${Math.max(2, Math.min(100, m / lim * 100))}%"></i></div>` : ''}</li>`; })}</ul>`
    : html`<div class="lista vazio"><b>Nenhuma criança aqui agora</b>Quando alguém chegar, toque em “Dar entrada”.</div>`);
  const aberto = $('#sairam details')?.open;
  por($('#sairam'), sairam.length ? html`<details><summary>${ic('abre')} Já saíram hoje (${sairam.length})</summary><ul class="lista">${sairam.map(v => html`<li><button class="linha" data-ficha="${v.crianca_id}"><span class="meio"><b>${v.nome}</b><span>${hora(v.entrada_em)} às ${hora(v.saida_em)} · saiu com ${v.retirou_nome || '–'}${v.retirou_autorizado === false ? ' (fora do cadastro)' : ''}${seloEspera(v)}</span></span><span class="fim num">${duracao((new Date(v.saida_em) - new Date(v.entrada_em)) / 6e4)}</span></button></li>`)}</ul></details>` : '');
  if (aberto) $('#sairam details').open = true;
}
const presente = id => vista().presentes.find(p => String(p.id) === id);
const criancaLocal = id => vista().criancas.find(c => String(c.id) === String(id));
document.addEventListener('click', e => {
  if (e.target.closest('[data-entrada]')) janelaEntrada();
  const s = e.target.closest('[data-saida]'), c = e.target.closest('[data-chamar]'), n = e.target.closest('[data-entrar-c]');
  if (s) { const p = presente(s.dataset.saida); if (p) janelaSaida(p); }
  if (c) { const p = presente(c.dataset.chamar); if (p) janelaChamar(p); }
  if (n) { const x = criancaLocal(n.dataset.entrarC); if (x) confirmarEntrada(x); }
});

/* ── Chamar o responsável: um toque abre a conversa dele com a mensagem escrita ── */
const CHAMADAS = [
  ['chamando', 'coracao', 'Está te chamando', n => `${n} está te chamando. Pode dar uma passadinha aqui, por favor?`],
  ['agua', 'gota', 'Quer água', n => `${n} está com sede. Pode trazer uma água, por favor?`],
  ['banheiro', 'porta', 'Precisa ir ao banheiro', n => `${n} precisa ir ao banheiro. Pode vir até aqui, por favor?`],
  ['fralda', 'fralda', 'Trocar a fralda', n => `${n} precisa trocar a fralda. Pode vir até aqui, por favor?`],
  ['fome', 'prato', 'Está com fome', n => `${n} está com fome. Pode trazer um lanche, por favor?`],
  ['chorando', 'voz', 'Está chorando', n => `${n} está chorando e quer você por perto. Pode vir até aqui, por favor?`],
  ['tempo', 'agora', 'Hora de buscar', (n, p) => `${n} está aqui há ${duracao(minutosDentro(p))}${eu.limite_min ? ` e o tempo da área kids é de ${duracao(eu.limite_min)}` : ''}. Pode vir buscar, por favor?`],
  ['mal', 'alerta', 'Não está bem', n => `${n} não está se sentindo bem. Pode vir até aqui agora, por favor?`],
];
const saudacao = r => `Olá, ${primeiro(r.nome)}! Aqui é ${primeiro(eu.nome)}, da área kids da ${eu.academia}. `;
function janelaChamar(p) {
  const rs = p.responsaveis, nome = primeiro(p.nome);
  if (!rs.length) return avisar('Esta criança está sem responsável no cadastro.', 'erro');
  let r = rs.find(x => x.id === p.trouxe_id) || rs[0];
  const d = janela(`Chamar por ${nome}`, html`${rs.length > 1 ? html`<fieldset class="opcoes"><legend>Quem chamar?</legend>${rs.map((x, i) => opcaoResp('chamar', x, i, x === r))}</fieldset>` : ''}<div data-msgs></div>`, {larga: true});
  const desenhar = () => {
    por($('[data-msgs]', d), html`<p class="rotulo">Toque no motivo: abre o WhatsApp de ${primeiro(r.nome)} com a mensagem pronta</p>
      <div class="chamadas">${CHAMADAS.map(([k, i, t, f]) => html`<a class="chamada ${k === 'mal' ? 'urgente' : ''}" data-motivo="${k}" target="_blank" rel="noopener" href="${zapUrl(r.telefone, saudacao(r) + f(nome, p))}">${ic(i)} ${t}</a>`)}</div>
      <label class="campo" style="margin-top:16px">Outro motivo<input data-livre maxlength="300" placeholder="Ex.: quer o brinquedo que ficou no carro" autocomplete="off"></label>
      <p class="previa" data-previa hidden></p><footer style="margin-top:12px"><a class="btn" href="tel:+55${r.telefone}">${ic('fone')} Ligar para ${primeiro(r.nome)}</a><a class="btn principal" data-enviar hidden target="_blank" rel="noopener">${ic('zap')} Abrir WhatsApp</a></footer>
      ${semRede ? html`<p class="atencao" style="margin-top:12px">Sem internet o WhatsApp pode não enviar. Se for urgente, use “Ligar”.</p>` : ''}`);
    const l = $('[data-livre]', d); l.oninput = () => { const t = l.value.trim(), m = `${saudacao(r)}${nome}: ${t}`; $('[data-previa]', d).hidden = $('[data-enviar]', d).hidden = !t; $('[data-previa]', d).textContent = m; $('[data-enviar]', d).href = zapUrl(r.telefone, m); };
  };
  $$('[name=chamar]', d).forEach(x => x.onchange = () => { r = rs.find(z => String(z.id) === x.value); desenhar(); });
  d.addEventListener('click', e => { if (e.target.closest('.chamada, [data-enviar]')) setTimeout(() => d.close(), 300); });
  desenhar();
}

function janelaEntrada() {
  const d = janela('Quem está chegando?', html`<div class="busca">${ic('busca')}<input type="search" placeholder="Nome, telefone ou CPF" aria-label="Buscar por nome da criança, nome, telefone ou CPF do responsável" autocomplete="off" autofocus></div><ul class="lista"></ul><button class="btn" data-nova>${ic('entrar')} Cadastrar criança nova</button>`);
  const campo = $('input', d), ul = $('ul', d);
  const buscar = () => {
    const q = campo.value.trim(), cs = procurar(q).slice(0, 20);
    ul.hidden = !cs.length && !q;
    por(ul, cs.length ? cs.map(c => html`<li><button class="linha" data-c="${c.id}" ${c.dentro ? new Seguro('disabled') : ''}>${rosto(c.nome, c.foto)}<span class="meio"><b>${c.nome}</b><span>${c.responsaveis.map(x => primeiro(x.nome)).join(', ')}</span></span>${c.dentro ? html`<span class="selo dentro">já está aqui</span>` : html`${c.conferir ? html`<span class="selo alerta">novo pelo QR</span>` : ''}${ic('vai')}`}</button></li>`)
      : html`<li class="vazio"><b>Não achei “${q}”</b>Confira a escrita ou cadastre abaixo.</li>`);
    $$('[data-c]', ul).forEach(b => b.onclick = () => { d.close(); confirmarEntrada(criancaLocal(b.dataset.c)); });
  };
  campo.oninput = buscar;
  $('[data-nova]', d).onclick = () => { const q = campo.value.trim(); d.close(); formCrianca(null, {nome: /\d/.test(q) ? '' : q, entrar: true}); };
  buscar();
}
const outroHorario = (rotulo, valor) => html`<details><summary>${ic('abre')} ${rotulo}</summary><input type="datetime-local" name="em" aria-label="${rotulo}" max="${paraCampo(agoraServidor())}" value="${valor || ''}"></details>`;
const opcaoResp = (nome, r, i, marcado) => html`<label class="opcao"><input type="radio" name="${nome}" value="${r.id}" ${marcado ? new Seguro('checked') : ''}>${rosto(r.nome, r.foto)}<span class="t"><b>${r.nome}</b><small>${[r.parentesco, r.telefone.length > 9 && tel(r.telefone)].filter(Boolean).join(' · ')}</small></span>${r.novo ? html`<span class="selo alerta">novo no cadastro</span>` : ''}</label>`;
/* Irmãos = crianças que dividem a pessoa `rid` (ou, com outra pessoa, qualquer responsável). */
const irmaosDe = (c, lista, rid) => lista.filter(x => (x.crianca_id || x.id) !== (c.crianca_id || c.id) && x.responsaveis.some(r => rid === 'outra' ? c.responsaveis.some(z => z.id === r.id) : String(r.id) === rid));
const naoPode = c => c.nao_pode_buscar ? html`<p class="nao-pode">${ic('alerta')}<span><b>Não pode buscar ${primeiro(c.nome)}:</b> ${c.nao_pode_buscar}</span></p>` : '';
const opcoesParentesco = v => html`<option value=""></option>${[...new Set([...PARENTESCOS, v].filter(Boolean))].map(x => html`<option ${x === v ? new Seguro('selected') : ''}>${x}</option>`)}`;
const soTel = v => { const n = v.replace(/\D/g, ''); return n.length > 11 && n.startsWith('55') ? n.slice(2) : n; };
const problemaPessoa = r => { if (r.nome.trim().length < 2) return 'Preencha o nome do responsável.'; const n = soTel(r.telefone); if (![10, 11].includes(n.length) || n[0] === '0') return 'Telefone inválido. Use DDD + número, por exemplo (28) 99999-0000.'; };
const mascararTel = x => { const n = x.value.replace(/\D/g, ''); if (x.selectionStart === x.value.length && (n.length === 10 || n.length === 11)) x.value = tel(n); };
/* O mesmo registro para vários irmãos. Se um for recusado, os outros valem e a tela diz qual ficou. */
async function paraTodos(lista, fn) {
  const feitos = [], erros = [];
  for (const c of lista) { try { feitos.push([c, await fn(c)]); } catch (e) { if (!(e instanceof ErroApi)) throw e; erros.push([c, e]); } }
  if (!feitos.length) throw erros[0][1];
  return {feitos, erro: erros.map(([c, e]) => `${primeiro(c.nome)}: ${e.message}`).join(' ')};
}
/* O servidor aceita número ou 'op:...' (cadastro que ainda não subiu). */
const codigo = v => /^\d+$/.test(v) ? +v : v;
/* Sem internet o servidor não confere o horário: confere aqui antes de guardar. */
function horarioValido(v, minimo) {
  if (!v) return true;
  const t = new Date(v + ':00-03:00');
  if (t > agoraServidor()) avisar('Este horário ainda não chegou.', 'erro');
  else if (minimo && t < new Date(minimo).setSeconds(0, 0)) avisar('A saída não pode ser antes da entrada.', 'erro');
  else if (!minimo && agoraServidor() - t > 864e5) avisar('A entrada pode ser lançada com até 24 horas de atraso.', 'erro');
  else return true;
  return false;
}

/* Os três jeitos de trabalhar. Quem escolhe é a academia, em Mais. */
const MODOS = [
  ['simples', 'Simples', 'Só no balcão: responsável, telefone, nome e nascimento da criança. Sem QR code e sem termo.'],
  ['hibrido', 'Híbrido', 'Pelo QR code, cadastro completo com CPF e termo. No balcão, cadastro simples.'],
  ['completo', 'Completo', 'QR code e balcão pedem CPF e termo. O que faltar fica marcado, mas não impede a entrada.'],
];
const opcoesModo = v => html`<fieldset class="opcoes"><legend>Como fazer os cadastros</legend>${MODOS.map(([k, t, x]) => html`<label class="opcao"><input type="radio" name="modo" value="${k}" ${k === v ? new Seguro('checked') : ''}><span class="t"><b>${t}</b><small>${x}</small></span></label>`)}</fieldset>`;
const IDADES = [6, 12, 18, 24, 30, 36, 48, 60, 72];
const camposLimite = (idadeMin, limite) => html`<div class="dois"><label class="campo">Idade mínima<select name="idade_min_meses"><option value="">Sem mínimo</option>${[...new Set([...IDADES, idadeMin].filter(Boolean))].sort((a, b) => a - b).map(v => html`<option value="${v}" ${v === idadeMin ? new Seguro('selected') : ''}>${MESES(v)}</option>`)}</select><small>Abaixo disso, avisa na entrada, sem bloquear.</small></label><label class="campo">Tempo máximo, em minutos<input name="limite_min" type="number" inputmode="numeric" min="10" max="720" value="${limite ?? ''}"><small>Passou disso, o app avisa a equipe. Em branco: sem limite.</small></label></div>`;
/* Horário por dia. Marcar um dia traz 8h às 22h, em um turno; o segundo é opcional. Academia nova já vem de segunda a sexta. */
const DIAS = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo'], TURNO = ['08:00', '22:00'], SEMANA = DIAS.map((_, i) => i < 5 ? [TURNO] : []);
function camposHorario(alvo, inicial) {
  const dias = DIAS.map((_, i) => ((inicial || [])[i] || []).map(t => [...t]));
  const campoHora = (i, t, k, rotulo) => html`<input type="time" data-h="${i},${t},${k}" value="${dias[i][t][k]}" aria-label="${DIAS[i]}: ${rotulo}">`;
  const desenhar = foco => {
    const abertos = dias.flatMap((d, i) => d.length ? [i] : []);
    por(alvo, html`<fieldset class="horarios"><legend>Horário de funcionamento</legend><small class="fraco">Aparece no termo. Marque os dias em que abre e ajuste as horas.</small>${DIAS.map((n, i) => html`<div class="dia"><label class="marcar"><input type="checkbox" data-dia="${i}" ${dias[i].length ? new Seguro('checked') : ''}><span>${n}</span></label>${dias[i].length === 1 ? html`<button type="button" class="texto-btn" data-turno="${i}">+ 2º turno</button>` : dias[i].length ? html`<button type="button" class="texto-btn" data-turno="${i}">Tirar 2º turno</button>` : html`<span class="fraco">não abre</span>`}${dias[i].map((_, t) => html`<div class="turno">${campoHora(i, t, 0, t ? 'abre no 2º turno' : 'abre')}<span>às</span>${campoHora(i, t, 1, t ? 'fecha no 2º turno' : 'fecha')}</div>`)}${i === abertos[0] && abertos.length > 1 ? html`<button type="button" class="texto-btn repetir" data-repetir>Repetir este horário nos outros dias marcados</button>` : ''}</div>`)}</fieldset>`);
    $$('[data-h]', alvo).forEach(x => x.oninput = () => { const [i, t, k] = x.dataset.h.split(','); dias[i][t][k] = x.value; });
    $$('[data-dia]', alvo).forEach(x => x.onchange = () => { const i = +x.dataset.dia; dias[i] = x.checked ? [[...TURNO]] : []; desenhar(`[data-dia="${i}"]`); });
    $$('[data-turno]', alvo).forEach(x => x.onclick = () => { const i = +x.dataset.turno; if (dias[i].length === 2) dias[i].pop(); else dias[i].push(['', '']); desenhar(dias[i].length === 2 ? `[data-h="${i},1,0"]` : `[data-turno="${i}"]`); });
    const rep = $('[data-repetir]', alvo); if (rep) rep.onclick = () => { for (const i of abertos) dias[i] = dias[abertos[0]].map(t => [...t]); desenhar('[data-repetir]'); };
    if (foco) $(foco, alvo).focus();
  };
  desenhar(); return () => dias;
}
const faltaCpf = c => eu.modo === 'completo' && !c.responsaveis.some(r => r.cpf);
const seloFalta = c => eu.modo === 'completo' && (faltaCpf(c) || !c.termo) ? 'incompleto' : eu.termo_ativo && !c.termo ? 'sem termo' : '';

/* Termo ou CPF pendente: avisa, oferece o link e deixa a equipe decidir. O link do termo já pede o CPF. */
function avisoTermo(alvo, c) {
  if (eu.termo_ativo && c.termo && faltaCpf(c)) return por(alvo, html`<p class="atencao"><b>Cadastro incompleto:</b> falta o CPF do responsável. Coloque em “Editar cadastro”, na ficha.</p>`);
  if (!eu.termo_ativo || c.termo) return;
  por(alvo, html`<div class="atencao"><b>${faltaCpf(c) ? 'Cadastro incompleto: faltam o CPF e o termo.' : 'Termo ainda não aceito.'}</b> <span data-t>${semRede || typeof c.id !== 'number' ? 'Peça o aceite quando a internet voltar.' : 'Preparando o link…'}</span></div>`);
  if (semRede || typeof c.id !== 'number') return;
  api(`/api/criancas/${c.id}/termo-links`).then(({links}) => { const s = $('[data-t]', alvo); if (s) por(s, html`Peça o aceite antes da entrada:<br>${c.responsaveis.map(r => links[r.id] ? html`<a class="texto-btn" style="display:inline-block;padding:8px 12px 0 0" target="_blank" rel="noopener" href="${zapUrl(r.telefone, `${saudacao(r)}Para ${primeiro(c.nome)} usar a área kids, leia e aceite o termo neste link: ${links[r.id]}`)}">Mandar para ${primeiro(r.nome)}</a>` : '')}${c.responsaveis[0] ? html`<a class="texto-btn" style="display:inline-block;padding:8px 0 0" target="_blank" rel="noopener" href="${links[c.responsaveis[0].id]}">Aceitar neste aparelho</a>` : ''}`); })
    .catch(e => { const s = $('[data-t]', alvo); if (s) s.textContent = e.message; });
}

/* junto = irmãos já marcados; pessoa = quem trouxe, já digitado no cadastro. */
function confirmarEntrada(c, junto = [], pessoa = null) {
  const lotado = eu.capacidade && vista().presentes.length >= eu.capacidade, marcados = new Set(junto.map(String));
  const d = janela('Dar entrada', html`<div class="resumo">${rosto(c.nome, c.foto, 'maior')}<div><b>${c.nome}</b><span class="fraco">${idade(c.nascimento)}</span></div></div>
    ${c.conferir ? html`<p class="atencao"><b>Cadastro feito pelo QR code.</b> Confira com o responsável o nome, o telefone e quem pode buscar.</p>` : ''}
    ${avisoIdade(c)}${c.alerta ? html`<p class="atencao"><b>Atenção:</b> ${c.alerta}</p>` : ''}${lotado ? html`<p class="atencao">A área kids está com a lotação completa (${eu.capacidade}).</p>` : ''}<div data-termo></div>
    <form><fieldset class="opcoes"><legend>Quem trouxe?</legend>${c.responsaveis.map((r, i) => opcaoResp('trouxe', r, i, i === 0))}<label class="opcao"><input type="radio" name="trouxe" value="outra"><span class="t"><b>Outra pessoa trouxe</b><small>Entra no cadastro agora</small></span></label></fieldset>
    <div data-outra hidden class="bloco"><label class="campo">Nome completo<input name="o_nome" maxlength="120" autocomplete="off" autocapitalize="words"></label><div class="dois"><label class="campo">Telefone (WhatsApp)<input name="o_telefone" type="tel" inputmode="tel" maxlength="20" placeholder="(28) 99999-0000" autocomplete="off"></label><label class="campo">Parentesco <small>(opcional)</small><select name="o_parentesco">${opcoesParentesco()}</select></label></div></div>
    <div data-irmaos></div>
    <label class="campo">Observação <small>(opcional)</small><input name="obs" maxlength="200" placeholder="Ex.: deixou mochila azul" autocomplete="off"></label>
    ${outroHorario('Chegou em outro horário')}<button class="btn principal grande">Confirmar entrada</button></form>`);
  avisoTermo($('[data-termo]', d), c);
  const f = $('form', d), alvo = $('[data-irmaos]', d);
  const irmaos = () => irmaosDe(c, vista().criancas, f.trouxe.value).filter(x => !x.dentro);
  const trocou = () => {
    $('[data-outra]', d).hidden = f.trouxe.value !== 'outra';
    const l = irmaos();
    por(alvo, l.length ? html`<fieldset class="opcoes"><legend>Veio mais alguém junto?</legend>${l.map(x => html`<label class="opcao"><input type="checkbox" name="junto" value="${x.id}" ${marcados.has(String(x.id)) ? new Seguro('checked') : ''}>${rosto(x.nome, x.foto)}<span class="t"><b>${x.nome}</b><small>${[idade(x.nascimento), foraDaIdade(x.nascimento, eu.idade_min_meses) && 'abaixo da idade mínima', x.alerta, seloFalta(x)].filter(Boolean).join(' · ')}</small></span></label>`)}</fieldset>` : '');
    $$('[name=junto]', alvo).forEach(x => x.onchange = () => { marcados[x.checked ? 'add' : 'delete'](x.value); botao(); }); botao();
  };
  const botao = () => { const n = 1 + $$('[name=junto]:checked', alvo).length; $('.principal', f).textContent = n > 1 ? `Confirmar entrada das ${n}` : 'Confirmar entrada'; };
  $$('[name=trouxe]', f).forEach(x => x.onchange = () => { trocou(); if (x.value === 'outra') f.o_nome.focus(); }); f.o_telefone.oninput = () => mascararTel(f.o_telefone);
  if (!c.responsaveis.length || pessoa) f.trouxe.value = 'outra';
  if (pessoa) { f.o_nome.value = pessoa.nome; f.o_telefone.value = pessoa.telefone; f.o_parentesco.value = pessoa.parentesco || ''; }
  trocou();
  f.onsubmit = e => { e.preventDefault(); if (!horarioValido(f.em.value)) return;
    const outra = f.trouxe.value === 'outra', p = {nome: f.o_nome.value.trim().replace(/\s+/g, ' '), telefone: f.o_telefone.value, parentesco: f.o_parentesco.value || null}, erro = outra && problemaPessoa(p);
    if (erro) return avisar(erro, 'erro');
    const todos = [c, ...irmaos().filter(x => marcados.has(String(x.id)))];
    comBotao($('.principal', d), async () => {
      let id = codigo(f.trouxe.value), nome = p.nome;
      if (outra) { const {op} = await fazer('vincular', {criancas: todos.map(x => x.id), responsavel: {...p, telefone: soTel(p.telefone)}}, {nome: p.nome}); id = op.res ? op.res.responsaveis[0] : `op:${op.id}:0`; }
      else nome = c.responsaveis.find(x => String(x.id) === f.trouxe.value).nome;
      const {feitos, erro} = await paraTodos(todos, x => fazer('entrada', {crianca_id: x.id, trouxe_id: id, trouxe_nome: nome, obs: f.obs.value.trim()}, {crianca_id: x.id, nome: x.nome}, f.em.value));
      d.close(); if (erro) avisar(erro, 'erro'); else recado(`${juntar(feitos.map(([x]) => primeiro(x.nome)))} ${feitos.length > 1 ? 'entraram' : 'entrou'}.`, {guardado: feitos.some(x => x[1].guardado)});
      if (atual !== 'agora') abrir('agora'); }); };
}

function janelaSaida(p) {
  const m = minutosDentro(p), agora_ = agoraServidor(), r0 = p.responsaveis[0], marcados = new Set();
  const d = janela('Dar saída', html`<div class="resumo">${rosto(p.nome, p.foto, 'maior')}<div><b>${p.nome}</b>${p.obs ? html`<span class="selo">${p.obs}</span>` : ''}</div></div><div data-perigo></div>
    <div class="fechamento num"><div>Entrou<strong>${hora(p.entrada_em)}</strong></div><div>Sai<strong data-sai>${p.de_outro_dia ? '–' : hora(agora_)}</strong></div><div class="ficou">Ficou<strong data-ficou>${p.de_outro_dia ? '–' : duracao(m)}</strong></div></div>
    <form>${p.de_outro_dia ? html`<p class="atencao">Esta entrada é de ${dia(p.entrada_em)} e ficou sem saída. Informe o horário em que a criança saiu.</p><label class="campo">Horário da saída<input type="datetime-local" name="em" min="${paraCampo(p.entrada_em)}" max="${paraCampo(agora_)}" required></label>` : ''}
    <fieldset class="opcoes"><legend>Quem está levando?</legend>${p.responsaveis.map((r, i) => opcaoResp('leva', r, i, r.id === p.trouxe_id))}<label class="opcao"><input type="radio" name="leva" value="outra"><span class="t"><b>Outra pessoa</b><small>Não está no cadastro da criança</small></span></label></fieldset>
    <p class="atencao" data-novo hidden></p>
    <div data-outra hidden class="bloco"><p class="atencao">Confirme com o responsável antes de liberar.${r0 ? html` <a target="_blank" rel="noopener" href="${zapUrl(r0.telefone, `${saudacao(r0)}Outra pessoa veio buscar ${primeiro(p.nome)}. Você autoriza?`)}">Perguntar a ${primeiro(r0.nome)} no WhatsApp</a>` : ''}</p><label class="campo">Nome completo de quem está levando<input name="outra" maxlength="120" minlength="2" autocomplete="off"></label></div>
    <div data-irmaos></div>
    ${p.de_outro_dia ? '' : outroHorario('Saiu em outro horário')}<button class="btn principal grande">Confirmar saída</button></form>
    <button class="texto-btn apagar" data-engano>Entrada feita por engano</button>`);
  const f = $('form', d), alvo = $('[data-irmaos]', d);
  const irmaos = () => p.de_outro_dia ? [] : irmaosDe(p, vista().presentes, f.leva.value).filter(x => !x.de_outro_dia);
  const todos = () => [p, ...irmaos().filter(x => marcados.has(String(x.id)))];
  const conferir = () => { const n = todos(); $('.principal', f).textContent = n.length > 1 ? `Confirmar saída das ${n.length}` : 'Confirmar saída'; 
    // O aviso de um filho vale para os irmãos: quem não pode levar um provavelmente não pode levar o outro.
    const cs = vista().criancas, meus = n.map(x => cs.find(c => c.id === x.crianca_id)).filter(Boolean), casa = new Map([...meus, ...meus.flatMap(c => irmaosDe(c, cs, 'outra'))].filter(c => c.nao_pode_buscar).reverse().map(c => [c.nao_pode_buscar, c]));
    por($('[data-perigo]', d), [...casa.values()].map(naoPode)); };
  const levar = () => {
    const o = f.leva.value === 'outra', r = p.responsaveis.find(x => String(x.id) === f.leva.value), novo = $('[data-novo]', d), l = f.leva.value ? irmaos() : [];
    $('[data-outra]', d).hidden = !o; f.outra.required = o;
    novo.hidden = !(r && r.novo); if (r && r.novo) novo.textContent = `${primeiro(r.nome)} entrou no cadastro pelo QR code e a equipe ainda não confirmou. Confira quem é antes de liberar.`;
    por(alvo, l.length ? html`<fieldset class="opcoes"><legend>Vai levar mais alguém?</legend>${l.map(x => html`<label class="opcao"><input type="checkbox" name="junto" value="${x.id}" ${marcados.has(String(x.id)) ? new Seguro('checked') : ''}>${rosto(x.nome, x.foto)}<span class="t"><b>${x.nome}</b><small>desde ${hora(x.entrada_em)}</small></span></label>`)}</fieldset>` : '');
    $$('[name=junto]', alvo).forEach(x => x.onchange = () => { marcados[x.checked ? 'add' : 'delete'](x.value); conferir(); }); conferir();
  };
  $$('[name=leva]', f).forEach(x => x.onchange = levar); levar();
  f.em.oninput = () => { const s = f.em.value && new Date(f.em.value + ':00-03:00'); $('[data-sai]', d).textContent = hora(s || agora_); $('[data-ficou]', d).textContent = duracao(((s || agora_) - new Date(p.entrada_em)) / 6e4); };
  f.onsubmit = e => { e.preventDefault(); if (!f.leva.value) return avisar('Marque quem está levando a criança.', 'erro');
    const lista = todos(); if (!horarioValido(f.em.value, lista.map(x => x.entrada_em).sort((a, b) => new Date(b) - new Date(a))[0])) return;
    const outra = f.leva.value === 'outra', r = p.responsaveis.find(x => String(x.id) === f.leva.value), nome = outra ? f.outra.value.trim() : r.nome;
    if (nome.length < 2) return avisar('Escreva o nome de quem está levando.', 'erro');
    comBotao($('.principal', d), async () => {
      const {feitos, erro} = await paraTodos(lista, y => fazer('saida', {visita_id: y.id, retirou_id: outra ? null : codigo(f.leva.value), retirou_nome: nome}, {crianca_id: y.crianca_id, nome: y.nome}, f.em.value)), x = feitos[0][1];
      d.close(); if (erro) return avisar(erro, 'erro');
      recado(feitos.length > 1 ? `${juntar(feitos.map(([y]) => primeiro(y.nome)))} saíram.` : `${primeiro(p.nome)} saiu. Ficou ${duracao((new Date(x.op.em) - new Date(p.entrada_em)) / 6e4)}.`, {guardado: feitos.some(y => y[1].guardado)}); }); };
  $('[data-engano]', d).onclick = async () => { if (await confirmar('Cancelar esta entrada?', `Use só se ${p.nome} não esteve aqui. A visita não aparece nos relatórios.`, 'Cancelar entrada')) comBotao(null, async () => { const x = await fazer('cancelar', {visita_id: p.id}, {crianca_id: p.crianca_id, nome: p.nome}); d.close(); recado('Entrada cancelada.', x); }); };
}

/* ───────── Famílias: o responsável principal e os filhos dele ───────── */
function familias(cs) {
  const m = new Map();
  for (const c of cs) { const r = c.responsaveis[0], k = r ? r.id : 'c' + c.id; if (!m.has(k)) m.set(k, {r, filhos: []}); m.get(k).filhos.push(c); }
  return [...m.values()].sort((a, b) => (a.r ? a.r.nome : '').localeCompare(b.r ? b.r.nome : '', 'pt-BR'));
}
async function telaCriancas(tela) {
  por(tela, html`<div class="secao" style="margin:0"><header><h1>Famílias</h1><button class="btn principal" data-nova>${ic('entrar')} Cadastrar</button></header></div><div class="busca">${ic('busca')}<input type="search" placeholder="Nome, telefone ou CPF" aria-label="Buscar por nome da criança, nome, telefone ou CPF do responsável" autocomplete="off"></div><p class="fraco pequeno" data-total style="margin:12px 0 8px">&nbsp;</p><div class="familias" data-lista></div>`);
  const ul = $('[data-lista]', tela), campo = $('input', tela);
  $('[data-nova]', tela).onclick = () => formCrianca(null, {});
  window.refazerBusca = () => {
    if (!ul.isConnected) return;
    const q = campo.value.trim(), achou = new Set(procurar(q, 'nome').map(c => c.id));
    const fs = familias(vista().criancas.sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR'))).filter(f => f.filhos.some(c => achou.has(c.id))), mostra = fs.slice(0, 50), n = fs.reduce((t, f) => t + f.filhos.length, 0);
    $('[data-total]', tela).textContent = n ? `${pl(n, 'criança', 'crianças')} em ${pl(fs.length, 'família', 'famílias')}` + (fs.length > 50 ? ', mostrando 50. Use a busca para achar as outras.' : '') : '';
    por(ul, mostra.length ? mostra.map(({r, filhos}) => html`<section class="familia"><header>${r ? html`<span class="meio"><b>${r.nome}</b><span>${[r.parentesco, tel(r.telefone)].filter(Boolean).join(' · ')}</span></span><button class="btn pequeno" data-filho="${filhos[0].id}" aria-label="Cadastrar outro filho de ${r.nome}">${ic('entrar')} Filho</button>` : html`<span class="meio"><b>Sem responsável</b></span>`}</header><ul>${filhos.map(c => html`<li><button class="linha" data-ficha="${c.id}">${rosto(c.nome, c.foto)}<span class="meio"><b>${c.nome}</b><span>${[idade(c.nascimento), ...c.responsaveis.slice(1, 3).map(x => `com ${primeiro(x.nome)}`)].filter(Boolean).join(' · ')}</span></span>${c.dentro ? html`<span class="selo dentro">na área kids</span>` : c.espera ? seloEspera(c) : c.conferir ? html`<span class="selo alerta">novo pelo QR</span>` : seloFalta(c) ? html`<span class="selo">${seloFalta(c)}</span>` : ''}${ic('vai')}</button></li>`)}</ul></section>`)
      : html`<div class="lista vazio"><b>${q ? `Não achei “${q}”` : 'Nenhuma família cadastrada'}</b>${q ? 'Confira a escrita ou cadastre.' : 'O cadastro leva menos de um minuto: responsável, telefone, nome e nascimento da criança.'}</div>`);
  };
  ul.onclick = e => { const b = e.target.closest('[data-filho]'); if (b) formCrianca(null, {de: criancaLocal(b.dataset.filho)}); };
  campo.oninput = refazerBusca; refazerBusca();
  if (!esperando) sincronizar();
}

async function ficha(id) {
  // Sem internet a ficha abre com o que está no aparelho, sem o histórico de visitas.
  const l = criancaLocal(id); let c = l && {...l, total_visitas: l.visitas, visitas: null, historico: false};
  if (!semRede && /^\d+$/.test(id)) { try { c = {...(await api('/api/criancas/' + id, 'GET', undefined, 6000)).crianca, historico: true}; } catch (e) { if (!e.d || !e.d.rede || !c) throw e; } }
  if (!c) return avisar('Este cadastro só abre com internet.', 'erro');
  const dentro = l && l.dentro, irmaos = l ? irmaosDe(l, vista().criancas, 'outra') : [];
  const d = janela('Ficha da criança', html`<div class="resumo">${rosto(c.nome, c.foto, 'maior')}<div><b>${c.nome}</b><span class="fraco">${[idade(c.nascimento), pl(c.total_visitas, 'visita', 'visitas'), c.media_min != null && `${duracao(c.media_min)} em média`].filter(Boolean).join(' · ')}</span></div></div>
    ${naoPode(c)}${c.alerta ? html`<p class="atencao"><b>Atenção:</b> ${c.alerta}</p>` : ''}
    <div><p class="rotulo">Responsáveis</p><ul class="lista">${c.responsaveis.map(r => html`<li class="linha">${rosto(r.nome, r.foto)}<span class="meio"><b>${r.nome}</b><span>${[r.parentesco, tel(r.telefone)].filter(Boolean).join(' · ')}</span>${r.cpf ? html`<span>CPF ${r.cpf.includes('*') ? r.cpf : fmtCpf(r.cpf)}</span>` : ''}</span>${r.novo ? html`<span class="selo alerta">novo no cadastro</span>` : ''}<a class="so-icone" target="_blank" rel="noopener" href="${zapUrl(r.telefone, saudacao(r))}" aria-label="WhatsApp de ${r.nome}">${ic('zap')}</a></li>`)}</ul></div>
    ${irmaos.length ? html`<p class="pequeno">Irmãos: ${irmaos.map((x, i) => html`${i ? ', ' : ''}<button type="button" class="texto-btn" data-irmao="${x.id}">${x.nome}</button>`)}</p>` : ''}
    ${c.historico && c.termo ? html`<p class="pequeno">Termo aceito em ${diaAno(c.termo.em)} por ${c.termo.nome}. <a target="_blank" href="/termo/${c.id}">Ver termo</a></p>` : ''}<div data-termo></div>
    ${!c.historico ? html`<p class="fraco pequeno">O histórico de visitas aparece quando houver internet.</p>` : c.visitas.length ? html`<details><summary>${ic('abre')} Últimas visitas</summary><table class="tabela"><thead><tr><th>Dia</th><th>Horário</th><th>Retirou</th><th class="n">Tempo</th></tr></thead><tbody>${c.visitas.map(v => html`<tr><td>${dia(v.entrada_em)}</td><td class="num">${hora(v.entrada_em)}–${v.saida_em ? hora(v.saida_em) : 'agora'}</td><td>${v.retirou_nome || '–'}</td><td class="n">${v.saida_em ? duracao((new Date(v.saida_em) - new Date(v.entrada_em)) / 6e4) : '–'}</td></tr>`)}</tbody></table></details>` : ''}
    <footer><button class="btn" data-editar>Editar cadastro</button>${dentro ? '' : html`<button class="btn principal" data-entrar>Dar entrada</button>`}</footer>
    ${eu.papel === 'gestor' && c.historico ? html`<button class="texto-btn apagar" data-apagar>Apagar cadastro e fotos</button>` : ''}`);
  avisoTermo($('[data-termo]', d), {...c, termo: !!c.termo});
  $('[data-editar]', d).onclick = () => { if (!c.historico) return avisar('Editar cadastro precisa de internet. Entrada, saída e cadastro novo funcionam sem.', 'erro'); d.close(); formCrianca(c, {}); };
  $$('[data-irmao]', d).forEach(b => b.onclick = () => { d.close(); ficha(b.dataset.irmao); });
  const en = $('[data-entrar]', d); if (en) en.onclick = () => { d.close(); confirmarEntrada(criancaLocal(id) || c); };
  const ap = $('[data-apagar]', d); if (ap) ap.onclick = async () => { if (await confirmar('Apagar este cadastro?', `Nome, fotos, responsáveis e termo de ${c.nome} são apagados e não voltam. As visitas continuam contando nos relatórios, sem identificação.`, 'Apagar para sempre')) comBotao(ap, async () => { await api('/api/criancas/' + id, 'DELETE'); d.close(); avisar('Cadastro apagado.'); await sincronizar(); if (atual === 'relatorios') abrir(atual); }); };
}

/* Família: quem é o responsável, quem mais busca e os filhos. No balcão bastam nome, telefone e, da criança, nome e nascimento.
 * c = editar uma criança; de = criança que já existe, para cadastrar um irmão com os mesmos responsáveis. */
function formCrianca(c, {nome = '', entrar = false, de = null} = {}) {
  // f.nova: undefined = não mexeu, Blob = nova, null = tirar. f.atual = a que já está guardada.
  const resp = (c || de) ? (c || de).responsaveis.map(r => ({...r, f: {atual: r.foto}})) : [{f: {}}];
  const filhos = c ? [{...c, f: {atual: c.foto}}] : [{nome, f: {}}];
  const d = janela(c ? 'Editar cadastro' : de ? 'Cadastrar irmão' : 'Cadastrar família', html`<form novalidate>
    <div data-resp style="display:grid;gap:12px"></div><button type="button" class="texto-btn" data-mais-resp style="justify-self:start">+ Quem mais traz ou busca</button>
    <div data-filhos style="display:grid;gap:12px"></div>${c ? '' : html`<button type="button" class="texto-btn" data-mais-filho style="justify-self:start">+ Outro filho</button>`}
    <label class="marcar" data-aut hidden><input type="checkbox" name="autorizou" ${(c || de) && (c || de).autorizou_foto ? new Seguro('checked') : ''}><span>O responsável autorizou guardar as fotos para identificar a criança e quem pode buscá-la.</span></label>
    <footer>${c ? html`<button class="btn principal grande" value="salvar">Salvar</button>` : html`<button class="btn grande" value="salvar">Só cadastrar</button><button class="btn principal grande" value="entrar">Cadastrar e dar entrada</button>`}</footer></form>`, {larga: true});
  const f = $('form', d), area = $('[data-resp]', d), berco = $('[data-filhos]', d);
  const urls = new Map(), verBlob = b => { if (!urls.has(b)) urls.set(b, URL.createObjectURL(b)); return urls.get(b); };
  d.addEventListener('close', () => urls.forEach(u => URL.revokeObjectURL(u)));
  const imagem = o => o.nova ? verBlob(o.nova) : o.nova === null ? null : o.atual;
  const temFoto = () => [...filhos, ...resp].some(x => imagem(x.f));
  const botaoFoto = (b, o, rot) => { const v = imagem(o); por(b, html`${v ? html`<img class="rosto maior" src="${v}" alt="">` : html`<span class="vaga">${ic('camera')}</span>`}<span>${v ? 'Trocar foto' : 'Foto (opcional)'}</span>`); b.setAttribute('aria-label', `${v ? 'Trocar' : 'Tirar'} foto ${rot}`); $('[data-aut]', d).hidden = !temFoto() && !(c && c.autorizou_foto); };
  const pedirFoto = async (b, o, rot) => {
    if (imagem(o)) { const tirar = await new Promise(ok => { let r = null; const j = janela('Foto ' + rot, html`<footer><button class="btn" data-x="remover">Remover foto</button><button class="btn principal" data-x="nova">Tirar outra</button></footer>`, {aoFechar: () => ok(r)}); $$('[data-x]', j).forEach(x => x.onclick = () => { r = x.dataset.x; j.close(); }); }); if (!tirar) return; if (tirar === 'remover') { o.nova = null; return botaoFoto(b, o, rot); } }
    const blob = await tirarFoto('Foto ' + rot); if (blob) { o.nova = blob; botaoFoto(b, o, rot); }
  };
  const comFoto = (e, o, rot) => { const b = $('.foto-btn', e); botaoFoto(b, o, rot); b.onclick = () => pedirFoto(b, o, rot); };
  const ler = () => {
    $$('[data-r]', area).forEach((e, i) => ['nome', 'telefone', 'parentesco', 'cpfNovo'].forEach(k => resp[i][k] = $(`[data-k=${k}]`, e).value));
    $$('[data-filho-i]', berco).forEach((e, i) => ['nome', 'nascimento', 'alerta', 'nao_pode_buscar'].forEach(k => filhos[i][k] = $(`[name=${k}]`, e).value));
  };

  /* ── Quem traz e busca ── */
  const cpfInteiro = r => r.cpf && !r.cpf.includes('*');
  const desenhar = foco => {
    por(area, resp.map((r, i) => html`<div class="bloco com-foto" data-r><button type="button" class="foto-btn"></button><div style="display:grid;gap:14px"><label class="campo">${i ? 'Nome de quem mais traz ou busca' : 'Nome completo do responsável'}<input data-k="nome" maxlength="120" value="${r.nome || ''}" autocomplete="off" autocapitalize="words" ${i || c || de ? '' : new Seguro('autofocus')}></label>
      <label class="campo">Telefone (WhatsApp)<input data-k="telefone" type="tel" inputmode="tel" maxlength="20" value="${r.telefone ? (/^\d{10,11}$/.test(r.telefone) ? tel(r.telefone) : r.telefone) : ''}" placeholder="(28) 99999-0000" autocomplete="off"></label><div data-achado></div>
      <div class="dois"><label class="campo">Parentesco <small>(opcional)</small><select data-k="parentesco">${opcoesParentesco(r.parentesco)}</select></label><label class="campo">CPF ${eu.modo === 'completo' && !i ? '' : html`<small>(opcional)</small>`}<input data-k="cpfNovo" inputmode="numeric" maxlength="14" value="${r.cpfNovo ?? (cpfInteiro(r) ? fmtCpf(r.cpf) : '')}" placeholder="${r.cpf || '000.000.000-00'}" autocomplete="off"></label></div>${resp.length > 1 ? html`<button type="button" class="texto-btn apagar" data-tirar style="justify-self:start">Tirar esta pessoa</button>` : ''}</div></div>`));
    $$('[data-r]', area).forEach((e, i) => {
      const t = $('[data-k=telefone]', e), k = $('[data-k=cpfNovo]', e), x = $('[data-tirar]', e);
      comFoto(e, resp[i].f, i ? 'da outra pessoa' : 'do responsável');
      if (x) x.onclick = () => { ler(); resp.splice(i, 1); desenhar(); };
      t.oninput = () => { mascararTel(t); conhecido(e, i); }; k.oninput = () => { mascararCpf(k); conhecido(e, i); };
    });
    if (foco != null) $$('[data-k=nome]', area)[foco].focus();
  };
  // Telefone ou CPF já cadastrado = a pessoa já é responsável aqui. Oferece usar o mesmo cadastro.
  const conhecido = (e, i) => {
    const alvo = $('[data-achado]', e), n = soTel($('[data-k=telefone]', e).value), k = $('[data-k=cpfNovo]', e).value, miolo = cpfValido(k) && ocultaCpf(k.replace(/\D/g, ''));
    if (resp[i].id) return;
    const achados = new Map();
    for (const x of vista().criancas) for (const z of x.responsaveis) if (n.length >= 10 && z.telefone === n || miolo && z.cpf === miolo) { const a = achados.get(z.id) || {...z, criancas: []}; a.criancas.push(x.nome); achados.set(z.id, a); }
    const livres = [...achados.values()].filter(a => !resp.some(x => x.id === a.id));
    por(alvo, livres.map(a => html`<div class="atencao"><b>${a.nome}</b> já tem cadastro, responsável por ${juntar(a.criancas)}.<br><button type="button" class="texto-btn" data-usar="${a.id}">Usar este cadastro</button></div>`));
    $$('[data-usar]', alvo).forEach(b => b.onclick = () => { ler(); const a = livres.find(z => String(z.id) === b.dataset.usar); Object.assign(resp[i], {id: a.id, nome: a.nome, telefone: a.telefone, cpf: a.cpf || resp[i].cpf, cpfNovo: a.cpf ? undefined : resp[i].cpfNovo}); if (a.foto && !resp[i].f.nova) resp[i].f = {atual: a.foto}; desenhar(); });
  };

  /* ── Filhos ── */
  const desenharFilhos = foco => {
    por(berco, filhos.map((x, i) => html`<div class="bloco com-foto" data-filho-i><button type="button" class="foto-btn" data-foto-c></button><div style="display:grid;gap:14px"><label class="campo">Nome completo da criança<input name="nome" maxlength="120" value="${x.nome || ''}" autocomplete="off" autocapitalize="words" ${de && !i ? new Seguro('autofocus') : ''}></label><label class="campo">Nascimento<input type="date" name="nascimento" max="${isoDia(new Date())}" value="${x.nascimento || ''}"></label><div data-idade></div><div data-igual></div>
      <details ${x.alerta || x.nao_pode_buscar ? new Seguro('open') : ''}><summary>${ic('abre')} Mais informações (opcional)</summary><div style="display:grid;gap:14px"><label class="campo">Cuidado especial<input name="alerta" maxlength="200" value="${x.alerta || ''}" placeholder="Ex.: alergia a amendoim" autocomplete="off"></label><label class="campo">Quem não pode buscar<input name="nao_pode_buscar" maxlength="200" value="${x.nao_pode_buscar || ''}" placeholder="Aparece em vermelho na saída" autocomplete="off"></label></div></details>${filhos.length > 1 ? html`<button type="button" class="texto-btn apagar" data-tirar-filho style="justify-self:start">Tirar esta criança</button>` : ''}</div></div>`));
    $$('[data-filho-i]', berco).forEach((e, i) => {
      comFoto(e, filhos[i].f, 'da criança'); const x = $('[data-tirar-filho]', e), n = $('[name=nome]', e);
      if (x) x.onclick = () => { ler(); filhos.splice(i, 1); desenharFilhos(); };
      const nasc = $('[name=nascimento]', e), ver = () => { por($('[data-idade]', e), avisoIdade({nome: n.value.trim(), nascimento: nasc.value})); igual(e, n.value, nasc.value); }; n.oninput = nasc.oninput = ver; ver();
    });
    if (foco != null) $$('[name=nome]', berco)[foco].focus();
  };
  // A mãe cadastrou ontem e o pai chega hoje: a criança é a mesma, só falta incluir quem trouxe.
  // Avisa pelo nome completo ou, se escreveram diferente, pelo primeiro nome com o mesmo nascimento.
  const igual = (e, v, nasc) => {
    const um = semAcento(primeiro(v)), cs = c || !um ? [] : vista().criancas;
    const x = cs.find(z => mesmoNome(z.nome, v) && (nasc ? z.nascimento === nasc : v.trim().includes(' '))) || cs.find(z => nasc && z.nascimento === nasc && semAcento(primeiro(z.nome)) === um), alvo = $('[data-igual]', e);
    por(alvo, x ? html`<div class="atencao"><b>${x.nome}</b> já tem cadastro com ${juntar(x.responsaveis.map(r => r.nome))}.${x.dentro ? ' Está na área kids agora.' : html`<br><button type="button" class="texto-btn" data-mesma>É a mesma criança</button>`}</div>` : '');
    const b = $('[data-mesma]', alvo); if (b) b.onclick = () => { ler(); const r = resp[0], ja = r.nome.trim() && x.responsaveis.some(z => z.id === r.id || mesmoNome(z.nome, r.nome) && z.telefone === soTel(r.telefone)); d.close(); confirmarEntrada(criancaLocal(x.id), [], r.nome.trim() && !ja ? r : null); };
  };
  desenhar(); desenharFilhos();
  $('[data-mais-resp]', d).onclick = () => { ler(); if (resp.length >= 6) return avisar('São no máximo 6 pessoas por criança.', 'erro'); resp.push({f: {}}); desenhar(resp.length - 1); };
  const mf = $('[data-mais-filho]', d); if (mf) mf.onclick = () => { ler(); if (filhos.length >= 6) return avisar('Cadastre 6 de cada vez.', 'erro'); filhos.push({f: {}}); desenharFilhos(filhos.length - 1); };

  /* As mesmas regras do servidor: sem internet, um cadastro errado só seria recusado horas depois. */
  const problema = () => {
    for (const r of resp) { const p = problemaPessoa(r); if (p) return p; if (r.cpfNovo && !cpfValido(r.cpfNovo)) return 'CPF inválido. Confira os números ou deixe em branco.'; }
    for (const x of filhos) {
      if (x.nome.trim().length < 2) return 'Preencha o nome da criança.';
      if (!x.nascimento) return `Informe o nascimento de ${primeiro(x.nome)}.`;
      if ((x.nascimento > isoDia(new Date()) || new Date().getFullYear() - +x.nascimento.slice(0, 4) > 18)) return 'Confira a data de nascimento.';
    }
    if (temFoto() && !f.autorizou.checked) return 'Marque a autorização do responsável ou remova as fotos.';
  };
  const limpo = v => (v || '').trim().replace(/\s+/g, ' ');
  const dadosDe = x => ({nome: limpo(x.nome), nascimento: x.nascimento || null, alerta: limpo(x.alerta) || null, nao_pode_buscar: limpo(x.nao_pode_buscar) || null, autorizou_foto: f.autorizou.checked,
    // cpf: null = deixa como está (quem não é gestor não vê o CPF inteiro); '' = o gestor apagou.
    responsaveis: resp.map(r => ({id: r.id || null, nome: limpo(r.nome), telefone: soTel(r.telefone), parentesco: r.parentesco || null, cpf: r.cpfNovo.replace(/\D/g, '') || (cpfInteiro(r) ? '' : null)}))});
  f.onsubmit = e => { e.preventDefault(); const bt = e.submitter || $('.principal', f); ler(); const p = problema(); if (p) return avisar(p, 'erro');
    comBotao(bt, async () => {
      if (eu.modo === 'completo' && !resp.some(r => r.cpf || r.cpfNovo) && !await confirmar('Cadastrar sem CPF?', 'O cadastro fica marcado como incompleto até alguém preencher. A criança pode entrar normalmente.', 'Continuar sem CPF', false)) return;
      if (c) {
        const r = await api('/api/criancas/' + c.id, 'PUT', dadosDe(filhos[0]));
        r.responsaveis.forEach((id, i) => resp[i].id = id);
        for (const [o, rota] of [[filhos[0].f, `/api/fotos/crianca/${c.id}`], ...resp.map((x, i) => [x.f, `/api/fotos/responsavel/${r.responsaveis[i]}`])]) {
          if (o.nova) { const z = await api(rota, 'PUT', o.nova, 30000); o.atual = z.foto; delete o.nova; } else if (o.nova === null) { await api(rota, 'DELETE'); delete o.nova; o.atual = null; }
        }
        d.close(); avisar('Cadastro salvo.'); await sincronizar(); if (atual === 'relatorios') abrir(atual);
        return;
      }
      let ultimo;
      for (const x of filhos) {
        if (x.salvo) continue;              // o anterior entrou e este foi recusado: não repete o que já foi
        const {op} = ultimo = await fazer('crianca', dadosDe(x), {nome: limpo(x.nome)});
        x.salvo = op.res ? op.res.crianca_id : 'op:' + op.id;
        resp.forEach((r, i) => r.id = op.res ? op.res.responsaveis[i] : r.id || `op:${op.id}:${i}`);   // os irmãos usam os mesmos
      }
      const fotos = [...filhos.map(x => [x.f, 'crianca', x.salvo]), ...resp.map(r => [r.f, 'responsavel', r.id])].filter(([o]) => o.nova);
      for (const [o, tipo, dono] of fotos) await enfileirar('foto', {de: tipo, dono}, {nome: limpo(filhos[0].nome)}, null, {blob: o.nova});
      d.close(); recado('Cadastro salvo.', ultimo || {}); redesenhar(); if (fotos.length) sincronizar();
      if (bt.value === 'entrar') confirmarEntrada(criancaLocal(filhos[0].salvo), filhos.slice(1).map(x => x.salvo));
    }); };
}

/* ───────── Mais ───────── */
async function telaMais(tela) {
  por(tela, html`<h1>${eu.academia || NOME}</h1><p class="fraco">Você entrou como ${eu.nome} (${{gestor: 'gestor', monitor: 'colaborador', plataforma: 'administrador'}[eu.papel]}).</p>
    ${eu.papel === 'gestor' ? html`<section class="secao"><header><h2>Equipe</h2><button class="btn pequeno" data-novo>${ic('entrar')} Novo colaborador</button></header><ul class="lista" data-equipe></ul></section>
    <section class="secao"><header><h2>Ajustes da área kids</h2></header><form class="bloco" data-ajustes><label class="campo">Nome da academia<input name="nome" value="${eu.academia}" maxlength="120" required></label>${camposLimite(eu.idade_min_meses, eu.limite_min)}<div data-horarios></div><label class="campo">Lotação<input name="capacidade" type="number" inputmode="numeric" min="1" max="500" value="${eu.capacidade ?? ''}"><small>Avisa quando encher, sem bloquear. Em branco: sem lotação.</small></label><button class="btn escuro" style="justify-self:start">Salvar ajustes</button></form></section>
    <section class="secao" data-sec-termo><header><h2>Cadastros, QR code e termo</h2></header><p class="fraco">Carregando…</p></section>` : eu.papel === 'monitor' && eu.termo_ativo ? html`<section class="secao"><header><h2>QR code</h2></header><ul class="lista"><li><button class="linha" data-ver-qr>${ic('qr')}<span class="meio"><b>Mostrar o QR code do cadastro</b><span>O responsável lê com o celular dele</span></span>${ic('vai')}</button></li></ul></section>` : ''}
    <section class="secao"><header><h2>Meu acesso</h2></header><ul class="lista"><li><button class="linha" data-senha><span class="meio"><b>Trocar minha senha</b></span>${ic('vai')}</button></li><li hidden data-li-instalar><button class="linha" data-instalar><span class="meio"><b>Instalar o app neste aparelho</b><span>Fica com ícone na tela inicial</span></span>${ic('vai')}</button></li><li><button class="linha" data-sair><span class="meio"><b>Sair</b></span></button></li></ul></section>`);
  $('[data-senha]', tela).onclick = () => janelaSenha(false);
  $('[data-sair]', tela).onclick = e => comBotao(e.currentTarget, async () => {
    const n = eu.academia_id ? minhas('pendente').length : 0;
    if (n && !await confirmar('Sair com registros guardados?', `${pl(n, 'registro ainda não subiu', 'registros ainda não subiram')}. Eles continuam neste aparelho e sobem quando alguém da academia entrar aqui com internet.`, 'Sair mesmo assim')) return;
    await api('/api/sair', 'POST', {}); await limparAparelho(); location.replace('/login'); });
  $('[data-li-instalar]', tela).hidden = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  $('[data-instalar]', tela).onclick = async () => { if (convite) { convite.prompt(); convite = null; } else janela('Instalar o app', html`<p><b>iPhone ou iPad (Safari):</b> toque em Compartilhar e em “Adicionar à Tela de Início”.</p><p><b>Android ou PC (Chrome):</b> abra o menu ⋮ e toque em “Instalar app” ou “Adicionar à tela inicial”.</p>`); };
  const vq = $('[data-ver-qr]', tela); if (vq) vq.onclick = mostrarQr;
  if (eu.papel !== 'gestor') return;
  secaoTermo().catch(e => { const s = $('[data-sec-termo] p'); if (s) s.textContent = e.message; });
  $('[data-novo]', tela).onclick = () => janelaColaborador(null);
  const horarios = camposHorario($('[data-horarios]', tela), eu.horarios);
  $('[data-ajustes]', tela).onsubmit = e => { e.preventDefault(); const f = e.target; comBotao($('.escuro', f), async () => { await api('/api/academia', 'PUT', {nome: f.nome.value, horarios: horarios(), limite_min: f.limite_min.value, idade_min_meses: f.idade_min_meses.value, capacidade: f.capacidade.value}); await relerEu(); avisar('Ajustes salvos.'); }); };
  await listarEquipe();
}
const relerEu = async () => { eu = await api('/api/eu'); await cofre.guardar('eu', eu).catch(() => {}); };
const mostrarQr = () => janela('Cadastro pelo celular', html`<p>O responsável aponta a câmera do celular, preenche o cadastro e aceita o termo. Depois é só dar a entrada aqui.</p><div class="qr"><img src="/api/qr.svg" alt="QR code do cadastro"></div>`);
async function secaoTermo() {
  const t = await api('/api/termo'), s = $('[data-sec-termo]'); if (!s) return;
  const ligado = t.modo !== 'simples';
  por(s, html`<header><h2>Cadastros, QR code e termo</h2></header><form class="bloco">${opcoesModo(t.modo)}
    <div data-ligado ${ligado ? '' : new Seguro('hidden')} style="display:grid;gap:14px">${ligado ? html`<p>${num(t.aceitos)} de ${pl(t.total, 'criança', 'crianças')} com o termo aceito.</p><div style="display:flex;gap:8px;flex-wrap:wrap"><a class="btn" target="_blank" href="/cartaz">${ic('qr')} Cartaz para imprimir</a><button type="button" class="btn" data-qr>Mostrar na tela</button></div>` : html`<p class="atencao">Antes de ligar, peça para o advogado da academia revisar o texto do termo, logo abaixo.</p>`}
    <details><summary>${ic('abre')} Texto do termo</summary><p class="fraco pequeno" style="margin:4px 0 8px">Modelo pronto para adaptar. Peça para o advogado da academia revisar antes de usar. Onde está {academia} entra o nome da academia; onde está {regras}, a idade mínima, o tempo máximo e o horário de funcionamento dos ajustes. Quem já aceitou continua com o texto que leu.</p><textarea class="termo-texto" name="texto" maxlength="12000" aria-label="Texto do termo">${t.texto}</textarea><button type="button" class="texto-btn" data-padrao>Voltar ao modelo</button></details>
    ${ligado ? html`<button type="button" class="texto-btn apagar" data-trocar-qr style="justify-self:start">Trocar o QR code</button>` : ''}</div><button class="btn escuro" style="justify-self:start">Salvar</button></form>`);
  const f = $('form', s);
  $$('[name=modo]', f).forEach(x => x.onchange = () => { $('[data-ligado]', s).hidden = f.modo.value === 'simples'; });
  $('[data-padrao]', s).onclick = () => { f.texto.value = t.padrao; };
  const q = $('[data-qr]', s); if (q) q.onclick = mostrarQr;
  const tq = $('[data-trocar-qr]', s); if (tq) tq.onclick = async () => { if (await confirmar('Trocar o QR code?', 'O cartaz que está na porta para de funcionar e precisa ser impresso de novo.', 'Trocar')) comBotao(tq, async () => { await api('/api/termo/novo-codigo', 'POST', {}); avisar('QR code trocado. Imprima o cartaz novo.'); }); };
  f.onsubmit = e => { e.preventDefault(); comBotao($('.escuro', f), async () => { await api('/api/termo', 'PUT', {modo: f.modo.value, texto: f.texto.value}); await relerEu(); avisar('Salvo.'); await secaoTermo(); }); };
}
async function listarEquipe() {
  const {equipe} = await api('/api/equipe'), ul = $('[data-equipe]'); if (!ul) return;
  por(ul, equipe.map(u => html`<li><button class="linha" data-u="${u.id}">${rosto(u.nome, null, 'mini')}<span class="meio"><b>${u.nome}</b><span>${u.login} · ${u.papel === 'gestor' ? 'gestor' : 'colaborador'}${u.ultimo_acesso ? ` · entrou ${haQuanto(u.ultimo_acesso)}` : ' · ainda não entrou'}</span></span>${u.ativo ? '' : html`<span class="selo">desativado</span>`}${ic('vai')}</button></li>`));
  $$('[data-u]', ul).forEach(b => b.onclick = () => janelaColaborador(equipe.find(u => u.id === +b.dataset.u)));
}
const mostrarSenha = (titulo, r) => janela(titulo, html`<p>Entregue estes dados à pessoa. A senha aparece só agora; no primeiro acesso ela cria a própria.</p><dl class="ficha"><dt>Endereço</dt><dd>${location.origin}</dd><dt>Usuário</dt><dd><b>${r.login}</b></dd></dl><p class="senha">${r.senha}</p><button class="btn principal" data-fechar>Pronto</button>`);
function janelaColaborador(u) {
  const souEu = u && u.id === eu.id;
  const d = janela(u ? 'Colaborador' : 'Novo colaborador', html`<form><label class="campo">Nome completo<input name="nome" maxlength="120" value="${u ? u.nome : ''}" required autocomplete="off"></label>
    ${u ? html`<p class="fraco">Usuário: <b>${u.login}</b></p>` : html`<label class="campo">Usuário para entrar<input name="login" maxlength="80" required autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="Ex.: maria.silva"><small>Sem acento e sem espaço. Pode ser o e-mail.</small></label>`}
    <fieldset class="opcoes" ${souEu ? new Seguro('disabled') : ''}><legend>O que pode fazer</legend>${[['monitor', 'Colaborador', 'Entrada, saída e cadastro das crianças'], ['gestor', 'Gestor', 'Tudo, mais relatórios, equipe e ajustes']].map(([v, t, s]) => html`<label class="opcao"><input type="radio" name="papel" value="${v}" ${(u ? u.papel : 'monitor') === v ? new Seguro('checked') : ''}><span class="t"><b>${t}</b><small>${s}</small></span></label>`)}</fieldset>
    ${u && !souEu ? html`<label class="marcar"><input type="checkbox" name="ativo" ${u.ativo ? new Seguro('checked') : ''}><span>Pode entrar no sistema</span></label>` : ''}<button class="btn principal">${u ? 'Salvar' : 'Criar acesso'}</button></form>${u && !souEu ? html`<button class="texto-btn" data-nova-senha>Gerar nova senha</button>` : ''}`);
  const f = $('form', d);
  f.onsubmit = e => { e.preventDefault(); comBotao($('.principal', f), async () => { const papel = $('[name=papel]:checked', f).value;
    const r = u ? await api('/api/equipe/' + u.id, 'PUT', {nome: f.nome.value, papel, ativo: souEu || f.ativo.checked}) : await api('/api/equipe', 'POST', {nome: f.nome.value, login: f.login.value, papel});
    d.close(); u ? avisar('Colaborador salvo.') : mostrarSenha('Acesso criado', r); await listarEquipe(); }); };
  const n = $('[data-nova-senha]', d); if (n) n.onclick = async () => { if (await confirmar('Gerar nova senha?', `A senha atual de ${u.nome} deixa de funcionar agora.`, 'Gerar senha', false)) comBotao(n, async () => { const r = await api(`/api/equipe/${u.id}/senha`, 'POST', {}); d.close(); mostrarSenha('Nova senha', r); }); };
}
function janelaSenha(obrigatoria) {
  const d = janela(obrigatoria ? 'Crie sua senha' : 'Trocar minha senha', html`<form>${obrigatoria ? html`<p>É o seu primeiro acesso. Escolha uma senha só sua.</p>` : ''}<input class="escondido" name="usuario" autocomplete="username" value="${eu ? eu.login : ''}" tabindex="-1" aria-hidden="true" readonly>
    ${obrigatoria ? '' : html`<label class="campo">Senha atual<input type="password" name="atual" autocomplete="current-password" required></label>`}<label class="campo">Nova senha <small>(8 letras ou números, no mínimo)</small><input type="password" name="nova" minlength="8" autocomplete="new-password" required></label><label class="campo">Repita a nova senha<input type="password" name="de_novo" autocomplete="new-password" required></label><button class="btn principal">Salvar senha</button></form>`);
  if (obrigatoria) { $('[data-fechar]', d).remove(); d.addEventListener('cancel', e => e.preventDefault()); }
  $('form', d).onsubmit = e => { e.preventDefault(); const f = e.target; if (f.nova.value !== f.de_novo.value) return avisar('As duas senhas não estão iguais.', 'erro');
    comBotao($('.principal', d), async () => { await api('/api/senha', 'POST', {atual: f.atual ? f.atual.value : '', nova: f.nova.value}); d.close(); avisar('Senha salva.'); if (obrigatoria) iniciar(); }); };
}
window.telaSenhaObrigatoria = () => { if (!$('dialog')) janelaSenha(true); };

/* ───────── Academias (plataforma) ───────── */
async function telaAcademias(tela) {
  const {academias} = await api('/api/plataforma/academias'), ativas = academias.filter(a => a.ativa && !a.demo).length;
  por(tela, html`<div class="secao" style="margin:0"><header><div><h1>Academias</h1><p class="fraco">${pl(ativas, 'ativa', 'ativas')}, sem contar a demonstração</p></div><button class="btn principal" data-nova>${ic('entrar')} Nova academia</button></header></div>
    <ul class="lista">${academias.length ? academias.map(a => html`<li><button class="linha" data-a="${a.id}" aria-expanded="false"><span class="meio"><b>${a.nome}</b><span>${pl(a.criancas, 'criança', 'crianças')} · ${pl(a.visitas_30d, 'visita', 'visitas')} em 30 dias · última ${a.ultima ? haQuanto(a.ultima) : '–'}</span></span>${a.demo ? html`<span class="selo">demonstração</span>` : ''}${a.ativa ? '' : html`<span class="selo passou">suspensa</span>`}${ic('abre')}</button>
      <div class="dentro-linha" hidden><p class="fraco pequeno">Cliente desde ${diaAno(a.criado_em)} · cadastro ${MODOS.find(m => m[0] === a.modo)[1].toLowerCase()}</p>${a.gestores.map(g => html`<p>${g.nome} (${g.login}) <button class="texto-btn" data-senha-g="${g.id}">Gerar nova senha</button></p>`)}<button class="btn pequeno" data-situacao>${a.ativa ? 'Suspender acesso' : 'Reativar acesso'}</button></div></li>`) : html`<li class="vazio"><b>Nenhuma academia ainda</b>Crie a primeira: o gestor já sai com usuário e senha.</li>`}</ul>`);
  $$('[data-a]', tela).forEach(b => { const a = academias.find(x => x.id === +b.dataset.a), li = b.closest('li');
    b.onclick = () => { const ab = b.getAttribute('aria-expanded') !== 'true'; b.setAttribute('aria-expanded', ab); $('.dentro-linha', li).hidden = !ab; };
    $('[data-situacao]', li).onclick = async () => { if (!a.ativa || await confirmar('Suspender o acesso?', `Ninguém da ${a.nome} consegue usar o sistema até você reativar. Nada é apagado.`, 'Suspender')) comBotao(null, async () => { await api('/api/plataforma/academias/' + a.id, 'PUT', {ativa: !a.ativa}); avisar(a.ativa ? 'Acesso suspenso.' : 'Acesso reativado.'); abrir('academias'); }); };
    $$('[data-senha-g]', li).forEach(g => g.onclick = async () => { if (await confirmar('Gerar nova senha?', 'A senha atual deste gestor deixa de funcionar agora.', 'Gerar senha', false)) comBotao(g, async () => mostrarSenha('Nova senha', await api(`/api/plataforma/academias/${a.id}/gestores/${g.dataset.senhaG}/senha`, 'POST', {}))); }); });
  $('[data-nova]', tela).onclick = () => { const d = janela('Nova academia', html`<form><label class="campo">Nome da academia<input name="nome" maxlength="120" required autocomplete="off"></label><label class="campo">Nome do gestor<input name="gestor" maxlength="120" required autocomplete="off"></label><label class="campo">Usuário do gestor<input name="login" maxlength="80" required autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="E-mail ou nome.sobrenome"></label>${camposLimite(24, 120)}<div data-horarios></div>${opcoesModo('simples')}<p class="fraco pequeno">O gestor pode mudar depois, em Mais. Com QR code, o advogado da academia precisa revisar o termo antes.</p><button class="btn principal">Criar academia</button></form>`);
    const horarios = camposHorario($('[data-horarios]', d), SEMANA);
    $('form', d).onsubmit = e => { e.preventDefault(); const f = e.target; comBotao($('.principal', d), async () => { const r = await api('/api/plataforma/academias', 'POST', {nome: f.nome.value, horarios: horarios(), gestor: f.gestor.value, login: f.login.value, modo: f.modo.value, limite_min: f.limite_min.value, idade_min_meses: f.idade_min_meses.value}); d.close(); mostrarSenha('Academia criada', r); abrir('academias'); }); }; };
}

/* ───────── Início ───────── */
let convite = null;
addEventListener('beforeinstallprompt', e => { e.preventDefault(); convite = e; });
async function iniciar() {
  const guardado = await cofre.ler('eu').catch(() => null);
  try {
    eu = await api('/api/eu', 'GET', undefined, 6000);
    // Outra academia neste aparelho: os nomes da anterior não podem aparecer.
    if (guardado && guardado.academia_id !== eu.academia_id) await limparAparelho();
    await cofre.guardar('eu', eu).catch(() => {});
  } catch (e) {
    const contato = await cofre.ler('contato').catch(() => 0);
    if (e.d && e.d.rede && guardado && guardado.academia_id && !guardado.trocar_senha && Date.now() - contato < DIAS_SEM_CONTATO * 864e5) eu = guardado;
    else return por($('#tela'), html`<div class="vazio"><b>${e.d && e.d.suspensa ? 'Acesso suspenso' : 'Não deu para abrir'}</b>${e.message}<br><br><button class="btn" data-recarregar>Tentar de novo</button> <button class="btn" data-trocar>Entrar com outro usuário</button></div>`),
      $('[data-recarregar]').onclick = () => location.reload(), $('[data-trocar]').onclick = async () => { await api('/api/sair', 'POST', {}).catch(() => {}); location.replace('/login'); };
  }
  if (eu.academia_id) { await carregarCopia().catch(e => console.error(e)); if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {}); }
  if (eu.trocar_senha) return window.telaSenhaObrigatoria();
  mostrarSituacao();
  // Primeira vez neste aparelho: espera a lista chegar, para não abrir dizendo que não há ninguém.
  if (eu.academia_id && !base.versao) await sincronizar();
  abrir(location.hash.slice(1) || minhasTelas()[0]);
}
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(e => console.warn('PWA:', e));
iniciar();
