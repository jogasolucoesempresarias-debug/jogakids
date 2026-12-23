// Derruba a internet no meio do uso. QA_OUT, QA_SENHA, QA_FOTO; ver qa_telas.mjs.
import {vigiar} from './_vigia.mjs';
export default async function run(page) {
  const out = process.env.QA_OUT, base = 'http://localhost:5095', erros = [], res = {}, ctx = page.context();
  await vigiar(page, erros);
  page.setDefaultTimeout(9000);
  const foto = async n => { await page.waitForTimeout(350); await page.screenshot({path: `${out}/${n}.png`}); };
  const n = () => page.locator('.placar b').innerText().then(Number), faixa = () => page.locator('#situacao').innerText();
  const servidor = () => page.evaluate(async () => { const q = await (await fetch('/api/agora')).json(); return {dentro: q.presentes.map(p => p.nome), fotos: q.presentes.filter(p => p.foto).map(p => p.nome), sairam: q.sairam.map(p => [p.nome, p.retirou_nome])}; });
  const some = () => page.waitForSelector('dialog', {state: 'detached'});
  await page.setViewportSize({width: 390, height: 844});
  await page.fill('[name=login]', 'demo.equipe'); await page.fill('[name=senha]', process.env.QA_SENHA); await page.click('button'); await page.waitForSelector('.presente');
  await page.evaluate(() => navigator.serviceWorker.ready); await page.waitForTimeout(1500); await foto('30_agora_qr');
  const antes = await n();
  await ctx.setOffline(true);
  // 1. entrada de quem já tem cadastro
  await page.click('[data-entrada]'); await page.locator('dialog [data-c]:not([disabled])').nth(3).click(); await page.waitForSelector('[name=trouxe]'); const nome = await page.locator('dialog .resumo b').innerText();
  let t0 = Date.now(); await page.click('dialog .principal'); await some(); res.entrada_ms = Date.now() - t0;
  // 2. criança nova com foto, e entrada
  await page.click('[data-entrada]'); await page.fill('dialog input[type=search]', 'Nina Offline'); await page.click('dialog [data-nova]'); await page.fill('dialog [name=nascimento]', '2021-03-04'); await page.fill('[data-k=nome]', 'Téo Offline'); await page.fill('[data-k=telefone]', '28900007777');
  await page.click('[data-foto-c]'); await page.locator('.visor').locator('xpath=..').locator('input[type=file]').setInputFiles(process.env.QA_FOTO); await page.waitForSelector('.visor', {state: 'detached'}); await page.check('[name=autorizou]');
  await page.click('dialog button[value=entrar]'); await page.waitForSelector('[name=trouxe]'); await page.click('dialog .principal'); await some(); await foto('31_offline');
  // 2b. irmão da criança que ainda nem subiu: o telefone acha o responsável
  await page.click('[data-ir=criancas]'); await page.click('#tela [data-nova]'); await page.fill('dialog [name=nome]', 'Davi Offline'); await page.fill('dialog [name=nascimento]', '2021-03-04'); await page.fill('[data-k=telefone]', '28900007777'); await page.click('[data-usar]'); res.irmao = await page.inputValue('[data-k=nome]'); await page.click('dialog button[value=salvar]'); await some(); await page.click('[data-ir=agora]'); await page.waitForSelector('.placar b');
  res.faixa = await faixa(); res.contou = (await n()) - antes;
  // 3. saída de quem estava lá
  const sai = await page.locator('.presente .quem b').first().innerText(); await page.locator('[data-saida]').first().click(); await page.check('[name=leva][value=outra]'); await page.fill('[name=outra]', 'Tio Sem Rede'); await page.click('dialog .principal'); await some();
  // 4. fecha e abre o app, ainda sem internet
  await page.reload(); await page.waitForSelector('.presente'); res.reabriu = {dentro: await n(), nina: await page.locator('.presente', {hasText: 'Nina Offline'}).locator('img.rosto').count(), fila: await faixa()}; await foto('32_reaberto_offline');
  // 5. a criança nova também sai, sem nunca ter chegado ao servidor
  await page.locator('.presente', {hasText: 'Nina Offline'}).locator('[data-saida]').click(); await page.click('dialog .principal'); await some();
  await page.click('[data-ir=criancas]'); await page.fill('#tela input', 'nina'); res.achou = await page.locator('#tela [data-ficha]').count(); await page.click('#tela [data-ficha]'); await page.waitForSelector('dialog .resumo'); await foto('33_ficha_offline'); await page.click('dialog [data-fechar]'); await page.click('[data-ir=agora]');
  // 6. voltou
  await ctx.setOffline(false); await page.waitForFunction(() => document.querySelector('#situacao').hidden, null, {timeout: 25000});
  let s = await servidor(); res.subiu = {entrou: s.dentro.includes(nome), saiu: s.sairam.some(x => x[0] === sai && x[1] === 'Tio Sem Rede'), nina: s.sairam.filter(x => x[0] === 'Nina Offline').length, igual: s.dentro.length === await n()};
  res.fila = await page.evaluate(() => cofre.fila().then(f => f.length)); res.nina_foto = await page.evaluate(() => base.criancas.filter(c => c.nome === 'Nina Offline').map(c => !!c.foto));
  res.mesmo_responsavel = await page.evaluate(() => { const r = base.criancas.filter(c => / Offline$/.test(c.nome)).map(c => c.responsaveis[0].id); return [r.length, new Set(r).size]; });
  // 7. o servidor grava, mas a resposta se perde; depois o wi-fi fica pendurado
  let modo = 'perde'; await page.route('**/api/lote', async r => { if (modo === 'perde') { await r.fetch(); await r.abort(); } else if (modo === 'trava') { await new Promise(ok => setTimeout(ok, 13000)); await r.abort().catch(() => {}); } else await r.continue(); });
  const entra = async i => { await page.click('[data-entrada]'); await page.locator('dialog [data-c]:not([disabled])').nth(i).click(); const q = await page.locator('dialog .resumo b').innerText(), t = Date.now(); await page.click('dialog .principal'); await some(); return [q, Date.now() - t]; };
  const [a] = await entra(4); modo = 'trava'; await page.evaluate(() => { semRede = false; }); const [b, ms] = await entra(5); res.travado_ms = ms; modo = 'ok';
  await page.waitForFunction(() => document.querySelector('#situacao').hidden && !fila.length, null, {timeout: 40000});
  s = await servidor(); res.sem_repetir = [a, b].map(q => s.dentro.filter(x => x === q).length);
  // 8. dois aparelhos: outro já deu a entrada desta criança; aqui a recusa aparece na hora
  await page.unroute('**/api/lote'); await page.click('[data-entrada]'); await page.locator('dialog [data-c]:not([disabled])').nth(2).click();
  await page.evaluate(async () => { const c = vista().criancas.find(x => x.nome === document.querySelector('dialog .resumo b').innerText); await fetch('/api/lote', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ops: [{id: novoId(), tipo: 'entrada', dados: {crianca_id: c.id, trouxe_id: c.responsaveis[0].id}}]})}); });
  await page.click('dialog .principal'); await page.waitForSelector('.aviso.erro'); res.recusa = await page.innerText('.aviso.erro'); await page.click('dialog [data-fechar]');
  // 9. sair apaga os nomes do aparelho
  await page.click('[data-ir=mais]'); await page.click('[data-sair]'); await page.waitForURL('**/login');
  res.depois_de_sair = await page.evaluate(() => new Promise(ok => { const p = indexedDB.open('joga-kids'); p.onsuccess = () => { const r = p.result.transaction('copia').objectStore('copia').getAllKeys(); r.onsuccess = async () => ok({copia: r.result, fotos: await caches.has('kids-fotos')}); }; }));
  return {res, erros};
}
