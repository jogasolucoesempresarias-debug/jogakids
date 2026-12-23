/* Tela de relatórios: um período só para tudo que está na página. */
'use strict';
const rel = {atalho: 'd30', de: null, ate: null, pagina: 1};
const ATALHOS = {hoje: 'Hoje', d7: '7 dias', d30: '30 dias', mes: 'Este mês', passado: 'Mês passado', outro: 'Escolher'};

function periodoDe(atalho) {
  const hoje = dataPura(isoDia(new Date())), menos = n => isoDia(new Date(hoje - n * 864e5));
  const [a, m] = isoDia(hoje).split('-').map(Number), p2 = n => String(n).padStart(2, '0');
  if (atalho === 'hoje') return [menos(0), menos(0)];
  if (atalho === 'd7') return [menos(6), menos(0)];
  if (atalho === 'mes') return [`${a}-${p2(m)}-01`, menos(0)];
  if (atalho === 'passado') { const pa = m === 1 ? a - 1 : a, pm = m === 1 ? 12 : m - 1; return [`${pa}-${p2(pm)}-01`, `${pa}-${p2(pm)}-${new Date(pa, pm, 0).getDate()}`]; }
  return [menos(29), menos(0)];
}

async function telaRelatorios(tela) {
  if (!rel.de) [rel.de, rel.ate] = periodoDe(rel.atalho);
  por(tela, html`<h1>Relatórios</h1><div class="filtros"><div class="pilulas" role="group" aria-label="Período">${Object.entries(ATALHOS).map(([k, t]) =>
      html`<button data-atalho="${k}" aria-pressed="${k === rel.atalho}">${t}</button>`)}</div>
    <form class="datas" ${rel.atalho === 'outro' ? '' : new Seguro('hidden')}><input type="date" name="de" value="${rel.de}" max="${isoDia(new Date())}" aria-label="De" required> a
      <input type="date" name="ate" value="${rel.ate}" max="${isoDia(new Date())}" aria-label="Até" required><button class="btn escuro">Ver</button></form>
    <a class="btn" data-planilha download>${ic('baixar')} Excel</a></div><div id="rel" aria-live="polite"><p class="fraco">Carregando…</p></div>`);
  $$('[data-atalho]', tela).forEach(b => b.onclick = () => {
    rel.atalho = b.dataset.atalho;
    $$('[data-atalho]', tela).forEach(x => x.setAttribute('aria-pressed', x === b));
    $('.datas', tela).hidden = rel.atalho !== 'outro';
    if (rel.atalho !== 'outro') { [rel.de, rel.ate] = periodoDe(rel.atalho); $('.datas', tela).de.value = rel.de; $('.datas', tela).ate.value = rel.ate; carregarRelatorio(); }
  });
  $('.datas', tela).onsubmit = e => { e.preventDefault(); rel.de = e.target.de.value; rel.ate = e.target.ate.value; carregarRelatorio(); };
  await carregarRelatorio();
}

let pedidoRel = 0;
async function carregarRelatorio() {
  const alvo = $('#rel'); if (!alvo) return; const n = ++pedidoRel, q = `de=${rel.de}&ate=${rel.ate}`;
  $('[data-planilha]').href = '/api/relatorio.xlsx?' + q;
  alvo.classList.add('carregando');
  try {
    const r = await api('/api/relatorio?' + q);
    if (n !== pedidoRel || !alvo.isConnected) return;      // chegou depois de trocar o período
    desenharRelatorio(alvo, r);
  } catch (e) { if (n === pedidoRel) por(alvo, html`<div class="lista vazio"><b>Relatório não carregou</b>${e.message}</div>`); }
  finally { alvo.classList.remove('carregando'); }
}

function comparar(atual, antes, r) {
  if (!r.anterior || antes == null || atual == null) return '';
  const d = atual - antes;
  if (!d) return 'igual ao período anterior';
  if (!antes) return `antes: 0`;
  return `${d > 0 ? '+' : '−'}${Math.abs(Math.round(d / antes * 100))}% (antes: ${num(antes)})`;
}

function desenharRelatorio(alvo, r) {
  const k = r.kpis, a = r.anterior;
  const titulo = r.de === r.ate ? fSemana.format(dataPura(r.de)) : `${fDiaAno.format(dataPura(r.de))} a ${fDiaAno.format(dataPura(r.ate))}`;
  const base = a ? ` · comparado a ${a.de === a.ate ? fDia.format(dataPura(a.de)) : fDia.format(dataPura(a.de)) + '–' + fDia.format(dataPura(a.ate))}${a.mesma_hora ? ', até esta mesma hora' : ''}` : '';
  const caixa = (t, v, s) => html`<div><span>${t}</span><strong>${v}</strong><small>${s}</small></div>`;
  const cabecalho = html`<p class="fraco" style="margin-bottom:10px">${titulo}${base}</p>`;
  if (!k.visitas) { por(alvo, html`${cabecalho}<div class="lista vazio"><b>Nenhuma visita neste período</b>Escolha outro período ou registre a primeira entrada na tela Agora.</div>${sumiram(r)}`); return; }
  const umDia = r.serie.length === 1;
  por(alvo, html`${cabecalho}
    <div class="indicadores">
      ${caixa('Visitas', num(k.visitas), comparar(k.visitas, a && a.visitas, r) || (k.dias_com_movimento > 1 ? `${num(Math.round(k.visitas / k.dias_com_movimento))} por dia de movimento` : ''))}
      ${caixa('Crianças diferentes', num(k.criancas), pl(r.novas, 'cadastro novo', 'cadastros novos'))}
      ${caixa('Tempo médio', duracao(k.media_min), a && a.media_min != null && k.media_min != null ? `antes: ${duracao(a.media_min)}` : '')}
      ${caixa('Pico ao mesmo tempo', num(k.pico.criancas), k.pico.quando ? `${umDia ? '' : dia(k.pico.quando) + ' '}às ${hora(k.pico.quando)}` : '')}
      ${r.limite_min ? caixa(`Acima de ${duracao(r.limite_min)}`, num(k.acima_limite), a && a.acima_limite != null ? `antes: ${num(a.acima_limite)}` : 'visitas') : caixa('Dias com movimento', num(k.dias_com_movimento), '')}
    </div>
    ${r.leitura.length ? html`<ul class="leitura">${r.leitura.map(f => html`<li>${f}</li>`)}</ul>` : ''}
    <div class="graficos">
      ${umDia ? '' : html`<section class="grafico inteiro"><h3>Visitas por ${{dia: 'dia', semana: 'semana', mes: 'mês'}[r.passo]}</h3><p>${r.passo === 'semana' ? 'Cada barra começa na segunda-feira indicada' : 'Conta o dia da entrada'}</p><div data-serie></div>${tabelaSerie(r)}</section>`}
      <section class="grafico inteiro"><h3>${umDia ? 'Movimento por hora' : 'Horários de movimento'}</h3><p>${umDia ? 'Crianças que passaram por cada hora' : 'Crianças que passaram por cada hora, na média dos dias com movimento'}</p>${mapa(r, umDia)}</section>
      <section class="grafico"><h3>Quanto tempo ficam</h3><p>Visitas com saída registrada</p>${barras(r.tempos.map(t => [t.rotulo, t.visitas]))}</section>
      <section class="grafico"><h3>Idade das crianças</h3><p>${r.sem_idade ? `${num(r.sem_idade)} de ${pl(k.criancas, 'criança', 'crianças')} sem data de nascimento no cadastro` : 'Todas com data de nascimento no cadastro'}</p>${r.sem_idade === k.criancas ? html`<p class="fraco">Preencha o nascimento no cadastro para ver este gráfico.</p>` : barras(r.idades.map(t => [t.rotulo, t.criancas]))}</section>
    </div>
    <section class="secao"><header><h2>Quem mais veio</h2></header><ul class="lista" data-criancas></ul></section>
    ${sumiram(r)}
    <section class="secao"><header><h2>Ficha de visitas</h2><span class="fraco">${pl(k.visitas, 'visita', 'visitas')}</span></header><ul class="lista" data-visitas></ul><button class="btn" data-mais-visitas style="margin-top:12px" hidden>Mostrar mais</button></section>`);
  if (!umDia) { const s = $('[data-serie]', alvo); colunas(s, r); }
  listaCriancas($('[data-criancas]', alvo), r.criancas, 8);
  rel.pagina = 0; maisVisitas(alvo);
  $('[data-mais-visitas]', alvo).onclick = e => comBotao(e.currentTarget, () => maisVisitas(alvo));
}

const nomePasso = (r, d) => r.passo === 'mes' ? _f({month: 'long', year: 'numeric'}).format(dataPura(d)) : r.passo === 'semana' ? `Semana de ${fDia.format(dataPura(d))}` : _f({weekday: 'short', day: '2-digit', month: '2-digit'}).format(dataPura(d));

const tabelaSerie = r => html`<details><summary>${ic('abre')} Ver em tabela</summary><table class="tabela"><thead><tr><th>Período</th><th class="n">Visitas</th><th class="n">Tempo médio</th></tr></thead><tbody>${r.serie.map(s => html`<tr><td>${nomePasso(r, s.dia)}</td><td class="n">${num(s.visitas)}</td><td class="n">${duracao(s.media_min)}</td></tr>`)}</tbody></table></details>`;

function escala(maior) {
  const bruto = Math.max(1, maior / 4), p = 10 ** Math.floor(Math.log10(bruto));
  const passo = Math.max(1, [1, 2, 5, 10].map(m => m * p).find(x => x >= bruto));
  return {passo, topo: Math.ceil(maior / passo) * passo || 1};
}
function colunas(alvo, r) {
  const L = Math.max(280, alvo.clientWidth), A = 210, esq = 32, base = A - 24, topo = 20, n = r.serie.length;
  const e = escala(Math.max(...r.serie.map(s => s.visitas))), faixa = (L - esq) / n, larg = Math.max(2, Math.min(24, faixa - 2));
  const y = v => base - v / e.topo * (base - topo), cada = Math.ceil(n / Math.floor((L - esq) / (r.passo === 'mes' ? 60 : 48)));
  const melhor = r.serie.reduce((m, s, i) => s.visitas > r.serie[m].visitas ? i : m, 0);
  const grades = []; for (let v = 0; v <= e.topo; v += e.passo) grades.push(v);
  por(alvo, html`<svg viewBox="0 0 ${L} ${A}" height="${A}" role="group" aria-label="Visitas por período">
    ${grades.map(v => html`<line x1="${esq}" x2="${L}" y1="${y(v)}" y2="${y(v)}" stroke="#E9E3D8"/><text x="${esq - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`)}
    ${r.serie.map((s, i) => { const x = esq + i * faixa, alt = base - y(s.visitas), rx = Math.min(4, larg / 2, alt), bx = x + (faixa - larg) / 2;
      const rot = r.passo === 'mes' ? _f({month: 'short'}).format(dataPura(s.dia)).replace('.', '') : fDia.format(dataPura(s.dia));
      return html`<g class="coluna" tabindex="0" role="img" aria-label="${nomePasso(r, s.dia)}: ${pl(s.visitas, 'visita', 'visitas')}" data-b="${pl(s.visitas, 'visita', 'visitas')}" data-t="${nomePasso(r, s.dia)}${s.media_min != null ? ' · ' + duracao(s.media_min) + ' em média' : ''}">
        <rect x="${x}" y="${topo}" width="${faixa}" height="${base - topo}" fill="transparent"/>
        ${alt > 0 ? html`<path class="b" d="M${bx} ${base}V${base - alt + rx}q0 ${-rx} ${rx} ${-rx}h${larg - 2 * rx}q${rx} 0 ${rx} ${rx}V${base}z" fill="#00806B"/>` : ''}
        ${i === melhor && s.visitas ? html`<text class="valor" x="${bx + larg / 2}" y="${y(s.visitas) - 6}" text-anchor="middle">${s.visitas}</text>` : ''}
        ${i % cada === 0 ? html`<text x="${x + faixa / 2}" y="${A - 6}" text-anchor="middle">${rot}</text>` : ''}</g>`; })}</svg>`);
}
function barras(itens) {
  const maior = Math.max(1, ...itens.map(i => i[1]));
  return html`<div class="barras">${itens.map(([t, n]) => html`<span>${t}</span><span class="trilho"><i class="${n ? '' : 'zero'}" style="width:${n / maior * 80}%"></i><span class="num">${num(n)}</span></span>`)}</div>`;
}
function mapa(r, umDia) {
  const m = r.mapa;
  if (!m.horas.length) return html`<p class="fraco">Sem horários para mostrar.</p>`;
  const linhas = m.linhas.filter(l => l.dias), maior = Math.max(...linhas.flatMap(l => l.valores));
  if (umDia) return barras(m.horas.map((h, i) => [`${h}h`, linhas.reduce((s, l) => s + (l.valores[i] || 0), 0)]));
  // Uma cor só, do claro ao escuro; o número está sempre escrito na célula.
  const cor = v => { if (!v) return 'background:#F3EFE7;color:#686E79'; const t = v / maior, mix = (a, b) => Math.round(a + (b - a) * t); return `background:rgb(${mix(222, 0)},${mix(241, 105)},${mix(236, 88)});color:${t > .55 ? '#fff' : '#13171E'}`; };
  return html`<div class="mapa-rola"><table class="mapa"><thead><tr><td></td>${m.horas.map(h => html`<th scope="col">${h}h</th>`)}</tr></thead><tbody>${linhas.map(l => html`<tr><th scope="row">${l.dia}</th>${l.valores.map((v, i) => html`<td style="${cor(v)}" data-b="${num(v)} ${v === 1 ? 'criança' : 'crianças'} em média" data-t="${l.dia}, das ${m.horas[i]}h às ${m.horas[i] + 1}h · ${pl(l.dias, 'dia', 'dias')} no período">${v ? num(v) : '·'}</td>`)}</tr>`)}</tbody></table></div>`;
}
function listaCriancas(ul, cs, ate) {
  por(ul, html`${cs.slice(0, ate).map(c => html`<li><button class="linha" ${c.id ? new Seguro(`data-ficha="${+c.id}"`) : new Seguro('disabled')}>${rosto(c.nome, null, 'mini')}<span class="meio"><b>${c.nome}</b><span>última vez ${haQuanto(c.ultima)}</span></span><span class="fim"><b>${pl(c.visitas, 'visita', 'visitas')}</b><br><span class="fraco pequeno">${duracao(c.media_min)} em média</span></span></button></li>`)}
    ${cs.length > ate ? html`<li><button class="linha" data-todas><span class="meio"><b>Mostrar ${cs.length >= 100 ? 'as 100 primeiras' : 'todas as ' + cs.length}</b></span>${ic('abre')}</button></li>` : ''}`);
  const t = $('[data-todas]', ul); if (t) t.onclick = () => listaCriancas(ul, cs, cs.length);
}
const sumiram = r => r.sumiram.length ? html`<section class="secao"><header><h2>Vinham e pararam de vir</h2></header><p class="fraco" style="margin-bottom:10px">Três visitas ou mais nos últimos 120 dias e nenhuma nos últimos ${r.sumiu_dias}. Vale para hoje, em qualquer período escolhido.</p>
  <ul class="lista">${r.sumiram.map(c => html`<li class="linha"><span class="meio"><b>${c.nome}</b><span>${pl(c.visitas, 'visita', 'visitas')} · última ${haQuanto(c.ultima)}</span></span>${c.responsavel ? html`<a class="btn pequeno" target="_blank" rel="noopener" href="${zapUrl(c.responsavel.telefone, `Olá, ${primeiro(c.responsavel.nome)}! Aqui é ${primeiro(eu.nome)}, da área kids da ${eu.academia}. Sentimos falta de ${primeiro(c.nome)} por aqui!`)}">${ic('zap')} ${primeiro(c.responsavel.nome)}</a>` : ''}</li>`)}</ul></section>` : '';

async function maisVisitas(alvo) {
  const r = await api(`/api/relatorio/visitas?de=${rel.de}&ate=${rel.ate}&pagina=${rel.pagina + 1}`).catch(e => avisar(e.message, 'erro'));
  if (!r || !alvo.isConnected) return;
  rel.pagina++;
  const ul = $('[data-visitas]', alvo), tmp = document.createElement('ul');
  por(tmp, r.visitas.map(v => html`<li data-v="${v.id}"><button class="linha" data-abrir aria-expanded="false"><span class="meio"><b>${v.nome}</b><span>${dia(v.entrada_em)} · ${hora(v.entrada_em)} às ${v.saida_em ? hora(v.saida_em) : '…'}</span></span><span class="fim">${v.saida_em ? duracao((new Date(v.saida_em) - new Date(v.entrada_em)) / 6e4) : isoDia(new Date(v.entrada_em)) === isoDia(new Date()) ? html`<span class="selo dentro">na área kids</span>` : html`<span class="selo alerta">sem saída</span>`}${v.retirou_autorizado === false ? html`<br><span class="selo passou">fora do cadastro</span>` : ''}</span>${ic('abre')}</button>
    <div class="dentro-linha" hidden><dl class="ficha"><dt>Trouxe</dt><dd>${v.trouxe_nome || '–'}</dd><dt>Retirou</dt><dd>${v.retirou_nome || '–'}${v.retirou_autorizado === false ? ' (não estava no cadastro)' : ''}</dd><dt>Registraram</dt><dd>${v.entrada_por || '–'} (entrada)${v.saida_por ? `, ${v.saida_por} (saída)` : ''}</dd>${v.obs ? html`<dt>Observação</dt><dd>${v.obs}</dd>` : ''}${v.corrigida ? html`<dt>Horário</dt><dd>corrigido pelo gestor</dd>` : ''}</dl>
    ${v.saida_em ? html`<button class="texto-btn" data-corrigir>Corrigir horário</button> ` : ''}<button class="texto-btn apagar" data-cancelar>Cancelar visita</button></div></li>`));
  $$('li', tmp).forEach((li, i) => {
    const v = r.visitas[i], b = $('[data-abrir]', li);
    b.onclick = () => { const ab = b.getAttribute('aria-expanded') !== 'true'; b.setAttribute('aria-expanded', ab); $('.dentro-linha', li).hidden = !ab; };
    const c = $('[data-corrigir]', li); if (c) c.onclick = () => corrigirVisita(v);
    $('[data-cancelar]', li).onclick = async () => { if (await confirmar('Cancelar esta visita?', `A visita de ${v.nome} em ${dia(v.entrada_em)} sai dos relatórios.`, 'Cancelar visita')) comBotao(null, async () => { await api(`/api/visitas/${v.id}/cancelar`, 'POST', {}); avisar('Visita cancelada.'); sincronizar(); carregarRelatorio(); }); };
  });
  ul.append(...tmp.children);
  $('[data-mais-visitas]', alvo).hidden = !r.tem_mais;
}
function corrigirVisita(v) {
  const d = janela('Corrigir horário', html`<p><b>${v.nome}</b></p><form><label class="campo">Entrada<input type="datetime-local" name="entrada_em" value="${paraCampo(v.entrada_em)}" required></label><label class="campo">Saída<input type="datetime-local" name="saida_em" value="${paraCampo(v.saida_em)}" required></label><button class="btn principal">Salvar horário</button></form>`);
  $('form', d).onsubmit = e => { e.preventDefault(); comBotao($('.principal', d), async () => { await api('/api/visitas/' + v.id, 'PUT', {entrada_em: e.target.entrada_em.value, saida_em: e.target.saida_em.value}); d.close(); avisar('Horário corrigido.'); carregarRelatorio(); }); };
}

/* Dica ao passar o mouse, tocar ou chegar pelo teclado */
function mostrarDica(e) {
  const alvo = e.target.closest && e.target.closest('[data-b]'), d = $('#dica');
  if (!d) return;
  if (!alvo) { d.hidden = true; return; }
  por(d, html`<b>${alvo.dataset.b}</b>${alvo.dataset.t}`); d.hidden = false;
  const c = alvo.getBoundingClientRect(), x = e.clientX || c.left + c.width / 2, y = e.clientX ? e.clientY : c.top;
  d.style.left = Math.max(8, Math.min(innerWidth - d.offsetWidth - 8, x - d.offsetWidth / 2)) + 'px';
  d.style.top = Math.max(8, y - d.offsetHeight - 14) + 'px';
}
document.addEventListener('pointermove', mostrarDica); document.addEventListener('pointerdown', mostrarDica); document.addEventListener('focusin', mostrarDica);
document.addEventListener('scroll', () => { const d = $('#dica'); if (d) d.hidden = true; }, true);
