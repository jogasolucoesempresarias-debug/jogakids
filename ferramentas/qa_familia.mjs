// Família: irmãos juntos, outra pessoa trouxe, mesma criança cadastrada por pai e mãe, quem não pode buscar, os três modos. QA_OUT, QA_SENHA.
import {vigiar} from './_vigia.mjs';
export default async function run(page) {
  const out = process.env.QA_OUT, erros = [], res = {};
  await vigiar(page, erros); page.setDefaultTimeout(9000);
  const foto = async (n, fullPage = false) => { await page.waitForTimeout(300); await page.screenshot({path: `${out}/${n}.png`, fullPage}); };
  const some = () => page.waitForSelector('dialog', {state: 'detached'}), dentro = () => page.locator('.presente .quem b').allInnerTexts();
  const sobra = async n => { const s = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth); if (s > 0) erros.push(`${n}: rolagem lateral de ${s}px`); };
  await page.setViewportSize({width: 390, height: 844});
  await page.fill('[name=login]', 'demo.gestor'); await page.fill('[name=senha]', process.env.QA_SENHA); await page.click('button'); await page.waitForSelector('.presente');
  // 1. pai com dois filhos, cadastro simples, entram juntos
  await page.click('[data-ir=criancas]'); await page.waitForSelector('.familia'); await foto('50_familias'); await sobra('famílias');
  await page.click('#tela [data-nova]'); await page.fill('[data-k=nome]', 'Rui Família'); await page.fill('[data-k=telefone]', '28900005551'); await page.fill('dialog [name=nome]', 'Lia Família');
  await page.click('dialog button[value=entrar]'); await page.waitForSelector('.aviso.erro'); res.sem_nascimento = await page.innerText('.aviso.erro');
  await page.fill('dialog [name=nascimento]', '2021-03-04'); await page.click('[data-mais-filho]'); await page.locator('dialog [name=nome]').nth(1).fill('Ivo Família'); await page.locator('dialog [name=nascimento]').nth(1).fill('2019-08-10'); await foto('51_cadastro');
  await page.click('dialog button[value=entrar]'); await page.waitForSelector('[name=junto]'); await foto('52_entrada_irmaos'); res.botao = await page.innerText('dialog .principal'); await page.click('dialog .principal'); await some(); res.entraram = (await dentro()).filter(x => /Família/.test(x));
  // 2. saída de um só, depois do outro
  await page.locator('.presente', {hasText: 'Lia Família'}).locator('[data-saida]').click(); await page.check('dialog [name=junto]'); await foto('53_saida_irmaos'); await page.click('dialog .principal'); await some(); res.sairam = (await dentro()).filter(x => /Família/.test(x)).length;
  // 3. no dia seguinte vem a mãe e a equipe cadastra a mesma criança: o app reconhece e aproveita o que foi digitado
  await page.click('[data-ir=criancas]'); await page.click('#tela [data-nova]'); await page.fill('[data-k=nome]', 'Sara Família'); await page.fill('[data-k=telefone]', '28900005552'); await page.selectOption('[data-k=parentesco]', 'Mãe'); await page.fill('dialog [name=nome]', 'lia familia'); await page.fill('dialog [name=nascimento]', '2020-01-01'); res.outro_nascimento = await page.locator('[data-mesma]').count(); await page.fill('dialog [name=nascimento]', '2021-03-04'); await page.waitForSelector('[data-mesma]'); await foto('54_mesma_crianca');
  await page.click('[data-mesma]'); await page.waitForSelector('[name=o_nome]'); res.veio_digitado = [await page.inputValue('[name=o_nome]'), await page.inputValue('[name=o_telefone]'), await page.inputValue('[name=o_parentesco]')]; await foto('55_outra_trouxe'); await page.click('dialog .principal'); await some();
  res.ligada = await page.evaluate(() => sincronizar().then(() => vista().criancas.filter(c => /Família/.test(c.nome)).map(c => [c.nome, c.responsaveis.map(r => r.nome + '/' + r.parentesco)])));
  // 4. CPF: inválido recusa; na busca, acha pelo número inteiro
  await page.click('[data-ir=criancas]'); await page.fill('#tela input', 'lia fam'); await page.waitForFunction(() => document.querySelectorAll('.familia').length === 1); await page.click('#tela [data-ficha]'); await page.waitForSelector('dialog .resumo'); await foto('56_ficha'); await page.click('[data-editar]');
  await page.locator('[data-k=cpfNovo]').first().fill('529.982.247-26'); await page.locator('dialog summary').click(); await page.fill('[name=nao_pode_buscar]', 'Beto, tio'); await page.click('dialog .principal'); await page.waitForSelector('.aviso.erro'); res.cpf_errado = await page.innerText('.aviso.erro');
  await page.locator('[data-k=cpfNovo]').first().fill('123.456.789-09'); await page.click('dialog .principal'); await some(); await page.evaluate(() => sincronizar()); await page.fill('#tela input', '123.456.789-09'); res.por_cpf = await page.locator('.familia [data-ficha] b').allInnerTexts();
  // 5. não pode buscar aparece na saída
  await page.click('[data-ir=agora]'); await page.locator('.presente', {hasText: 'Lia Família'}).locator('[data-saida]').click(); res.perigo = await page.innerText('.nao-pode'); await foto('57_nao_pode'); await page.click('dialog .principal'); await some();
  // 5b. idade mínima e tempo máximo avisam, sem bloquear
  await page.click('[data-ir=criancas]'); await page.click('#tela [data-nova]'); await page.fill('[data-k=nome]', 'Rita Bebê'); await page.fill('[data-k=telefone]', '28900005554'); await page.fill('dialog [name=nome]', 'Gui Bebê');
  await page.fill('dialog [name=nascimento]', new Date(Date.now() - 400 * 864e5).toISOString().slice(0, 10)); res.idade = await page.innerText('[data-idade]'); await page.click('dialog button[value=entrar]'); await page.waitForSelector('[name=trouxe]'); await foto('62_idade'); await page.click('dialog .principal'); await some(); res.bebe_entrou = (await dentro()).includes('Gui Bebê');
  await page.click('[data-ir=criancas]'); await page.waitForSelector('.familia'); await page.waitForTimeout(4500);
  res.tempo = await page.evaluate(() => { const p = vista().presentes.map(minutosDentro).filter(m => m > 12).sort((a, b) => a - b)[1]; eu.limite_min = Math.floor(p) - 1; vigiarTempo(); return [document.querySelector('.aviso.erro')?.innerText, document.querySelector('.conta').innerText]; }); await foto('63_tempo'); await page.evaluate(() => relerEu());
  // 6. modos
  const modo = async m => { await page.click('[data-ir=mais]'); await page.waitForSelector('[name=modo]'); await page.check(`[name=modo][value=${m}]`); await page.click('[data-sec-termo] .escuro'); await page.waitForFunction(x => eu.modo === x, m); };
  await modo('completo'); await page.locator('[data-sec-termo]').scrollIntoViewIfNeeded(); await foto('58_modos');
  await page.click('[data-ir=criancas]'); await page.click('#tela [data-nova]'); await page.fill('[data-k=nome]', 'Avó Sem Cpf'); await page.fill('[data-k=telefone]', '28900005553'); await page.fill('dialog [name=nome]', 'Noa Completo'); await page.fill('dialog [name=nascimento]', '2022-02-02'); await page.click('dialog button[value=entrar]');
  await page.waitForFunction(() => document.querySelectorAll('dialog').length === 2); await foto('59_sem_cpf'); await page.click('[data-sim]'); await page.waitForSelector('[name=trouxe]'); await page.waitForSelector('[data-t] a'); res.incompleto = await page.innerText('[data-termo] b'); await foto('60_incompleto'); await page.click('dialog .principal'); await some(); res.entrou_incompleto = (await dentro()).includes('Noa Completo');
  await modo('simples'); res.qr_desligado = await page.evaluate(async () => (await fetch('/api/publico/q/' + (await (await fetch('/api/termo')).json()).url.split('/q/')[1])).status);
  await page.click('[data-ir=criancas]'); await page.waitForSelector('.familia'); res.selo_no_simples = await page.locator('.familia .selo:not(.dentro):not(.alerta)').count(); await modo('hibrido');
  await page.setViewportSize({width: 1366, height: 900}); await page.click('[data-ir=criancas]'); await page.waitForSelector('.familia'); await foto('61_familias_pc'); await sobra('famílias pc');
  return {res, erros};
}
