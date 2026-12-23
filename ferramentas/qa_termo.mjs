// Chamadas prontas, QR code, página do responsável e termo. QA_OUT, QA_SENHA.
import {vigiar} from './_vigia.mjs';
export default async function run(page) {
  const out = process.env.QA_OUT, base = 'http://localhost:5095', erros = [], res = {};
  const vigia = async p => { p.setDefaultTimeout(9000); await vigiar(p, erros); };
  await vigia(page);
  const foto = async (n, p = page, fullPage = false) => { await p.waitForTimeout(350); await p.screenshot({path: `${out}/${n}.png`, fullPage}); };
  await page.setViewportSize({width: 390, height: 844});
  await page.fill('[name=login]', 'demo.gestor'); await page.fill('[name=senha]', process.env.QA_SENHA); await page.click('button'); await page.waitForSelector('.presente');
  await page.locator('[data-chamar]').first().click(); await page.waitForSelector('.chamada'); res.msgs = await page.locator('.chamada').evaluateAll(as => as.map(a => decodeURIComponent(a.href)));
  await page.fill('[data-livre]', 'quer o brinquedo do carro'); await foto('40_chamar'); res.livre = await page.innerText('[data-previa]'); res.ligar = await page.locator('dialog a[href^=tel]').getAttribute('href'); await page.click('dialog [data-fechar]');
  await page.click('[data-ir=mais]'); await page.waitForSelector('[data-qr]'); await page.locator('[data-sec-termo]').scrollIntoViewIfNeeded(); await foto('41_mais_termo'); await page.click('[data-qr]'); await page.waitForFunction(() => document.querySelector('.qr img')?.naturalWidth > 0); await foto('42_qr'); await page.click('dialog [data-fechar]');
  const url = await page.evaluate(async () => (await (await fetch('/api/termo')).json()).url);
  // Celular do pai: outro navegador, sem login
  const pai = await page.context().browser().newContext({viewport: {width: 390, height: 844}}), p = await pai.newPage(); await vigia(p);
  await p.goto(url); await p.waitForSelector('.termo-leitura'); await foto('43_pai', p, true);
  await p.click('form .principal'); res.sem_aceite = await p.innerText('.aviso.erro');
  await p.fill('[name=nome]', 'Lívia QR'); await p.locator('[name=cpf]').pressSequentially('52998224725'); res.cpf = await p.inputValue('[name=cpf]'); await p.locator('[name=telefone]').pressSequentially('28900006666'); await p.selectOption('[name=parentesco]', 'Mãe'); await p.fill('[data-criancas] [data-k=nome]', 'Malu QR'); await p.fill('[data-criancas] [data-k=nascimento]', '2021-03-04');
  await p.click('[data-mais-c]'); await p.locator('[data-criancas] [data-k=nome]').nth(1).fill('Gil QR'); await p.locator('[data-criancas] [data-k=nascimento]').nth(1).fill('2019-08-10'); await p.click('[data-mais-o]'); await p.fill('[data-outros] [data-k=nome]', 'Vô QR'); await p.locator('[data-outros] [data-k=telefone]').pressSequentially('28900006667'); await p.locator('[data-outros] [data-k=cpf]').pressSequentially('11144477735'); res.cpf_outro = await p.inputValue('[data-outros] [data-k=cpf]');
  await p.check('[name=aceito]'); await p.click('form .principal'); await p.waitForSelector('.pronto'); await foto('44_pai_pronto', p); res.sobra = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  // Balcão: aparece sozinho e a entrada confere
  await page.click('[data-ir=agora]'); await page.waitForFunction(() => document.querySelector('#chegando')?.innerText.includes('Malu QR'), null, {timeout: 20000}).catch(() => erros.push('QR não apareceu sozinho'));
  const id = await page.evaluate(() => vista().criancas.find(c => c.nome === 'Malu QR').id); await page.evaluate(i => confirmarEntrada(criancaLocal(i)), id); await foto('45_conferir'); await page.click('dialog .principal'); await page.waitForSelector('dialog', {state: 'detached'});
  res.conferida = await page.evaluate(() => sincronizar().then(() => vista().criancas.filter(c => / QR$/.test(c.nome)).map(c => [c.nome, c.conferir, c.termo, c.responsaveis.length])));
  // Criança antiga sem termo: link por WhatsApp
  const s = await page.evaluate(() => vista().criancas.find(c => !c.termo && !c.dentro).id); await page.evaluate(i => confirmarEntrada(criancaLocal(i)), s); await page.waitForSelector('[data-t] a'); await foto('46_sem_termo');
  const link = await page.locator('[data-t] a').last().getAttribute('href'); await p.goto(link); await p.waitForSelector('form'); await foto('47_link', p); if (await p.locator('[name=cpf]').count()) await p.fill('[name=cpf]', '111.444.777-35'); await p.check('[name=aceito]'); await p.click('.principal'); await p.waitForSelector('.pronto'); await page.click('dialog [data-fechar]');
  res.agora_tem = await page.evaluate(i => sincronizar().then(() => criancaLocal(i).termo), s);
  await p.setViewportSize({width: 900, height: 1250});
  const q = await page.context().newPage(); await vigia(q); await q.setViewportSize({width: 900, height: 1250}); await q.goto(base + '/cartaz'); await q.waitForFunction(() => document.querySelector('.qr-g img').naturalWidth > 0); await foto('48_cartaz', q); await q.goto(base + '/termo/' + s); await foto('49_comprovante', q, true);
  await pai.close(); return {res, erros};
}
