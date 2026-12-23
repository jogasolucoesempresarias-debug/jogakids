// Passa por todas as telas como uma pessoa faria e guarda os prints.
// QA_OUT=<pasta> QA_SENHA=<senha da demo> node <skill>/browser.mjs http://localhost:5095/login --script ferramentas/qa_telas.mjs
import {vigiar} from './_vigia.mjs';
export default async function run(page) {
  const out = process.env.QA_OUT, base = 'http://localhost:5095', erros = [], res = {};
  await vigiar(page, erros); page.setDefaultTimeout(9000);
  const foto = async n => { await page.waitForTimeout(350); await page.screenshot({path: `${out}/${n}.png`}); };
  const sobra = async n => { const s = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth); if (s > 0) erros.push(`${n}: rolagem lateral de ${s}px`); };
  const tam = (w, h) => page.setViewportSize({width: w, height: h});
  await tam(390, 844); await foto('01_login');
  await page.fill('[name=login]', 'demo.gestor'); await page.fill('[name=senha]', process.env.QA_SENHA);
  await page.click('button'); await page.waitForSelector('.presente'); await foto('02_agora_cel'); await sobra('agora');
  // Cadastro novo + entrada
  await page.click('[data-entrada]'); await page.waitForSelector('dialog [data-c]'); await foto('03_entrada_cel');
  await page.fill('dialog input[type=search]', 'Tomás <b>Teste</b>'); await page.waitForSelector('dialog .vazio');
  await page.click('dialog [data-nova]'); await page.fill('dialog [name=nascimento]', '2021-03-04'); await page.fill('[data-k=nome]', 'Rosa Teste');
  await page.click('dialog button[value=entrar]'); await page.waitForSelector('.aviso.erro'); await foto('04_cadastro_erro_cel');
  await page.locator('[data-k=telefone]').pressSequentially('28900009999'); res.mascara = await page.inputValue('[data-k=telefone]');
  await page.click('dialog button[value=entrar]'); await page.waitForSelector('[name=trouxe]'); await foto('05_confirmar_entrada');
  await page.click('dialog .principal'); await page.waitForSelector('dialog', {state: 'detached'});
  await page.waitForFunction(() => document.body.innerText.includes('Tomás <b>Teste</b>')); res.escapou = await page.locator('.presente b b').count() === 0;
  // Saída com pessoa de fora
  await page.locator('.presente', {hasText: 'Tomás'}).locator('[data-saida]').click(); await page.waitForSelector('[name=leva]'); await foto('06_saida_cel');
  await page.check('[name=leva][value=outra]'); await foto('07_saida_outra'); await page.fill('[name=outra]', 'Vizinha Teste');
  await page.click('dialog .principal'); await page.waitForSelector('#sairam summary'); res.saiu = await page.innerText('#sairam');
  // Irmão pelo telefone
  await page.click('[data-ir=criancas]'); await page.waitForSelector('[data-ficha]'); await foto('08_criancas_cel'); await sobra('criancas');
  await page.click('[data-nova]'); await page.fill('[data-k=telefone]', '28900009999'); await page.waitForSelector('[data-usar]'); await page.click('[data-usar]');
  res.irmao = await page.inputValue('[data-k=nome]'); await page.click('dialog [data-fechar]');
  await page.locator('[data-ficha]').first().click(); await page.waitForSelector('dialog .resumo'); await foto('09_ficha_cel'); await page.click('dialog [data-fechar]');
  await page.click('[data-ir=relatorios]'); await page.waitForSelector('.mapa'); await page.waitForSelector('[data-abrir]'); await sobra('relatorios');
  await page.screenshot({path: `${out}/10_relatorio_cel.png`, fullPage: true});
  await page.click('[data-ir=mais]'); await page.waitForSelector('[data-u]'); await foto('11_mais_cel'); await sobra('mais');
  // Tablet e PC
  await tam(820, 1180); await page.click('[data-ir=agora]'); await page.waitForSelector('.presente'); await foto('12_agora_tablet'); await sobra('tablet');
  await tam(1366, 900); await page.reload(); await page.waitForSelector('.presente'); await foto('13_agora_pc');
  await page.click('[data-ir=relatorios]'); await page.waitForSelector('[data-abrir]'); await page.waitForTimeout(400);
  await page.screenshot({path: `${out}/14_relatorio_pc.png`, fullPage: true}); await sobra('rel pc');
  await page.locator('[data-abrir]').first().click(); res.abriu = await page.locator('.dentro-linha:visible').count();
  await page.click('[data-atalho=hoje]'); await page.waitForFunction(() => document.querySelector('#rel h3')?.innerText.includes('por hora')); await page.waitForTimeout(300);
  await page.screenshot({path: `${out}/15_relatorio_hoje_pc.png`});
  const [dl] = await Promise.all([page.waitForEvent('download'), page.click('[data-planilha]')]); res.planilha = dl.suggestedFilename();
  res.sw = await page.evaluate(async () => { const r = await navigator.serviceWorker.ready; const c = await caches.open((await caches.keys()).find(k => k !== 'kids-fotos')); return {ativo: !!r.active, guardado: (await c.keys()).map(k => new URL(k.url).pathname)}; });
  await page.context().setOffline(true); await page.reload().catch(e => erros.push('offline ' + e.message)); await page.waitForTimeout(600); await foto('16_sem_rede'); await page.context().setOffline(false);
  return {res, erros};
}
