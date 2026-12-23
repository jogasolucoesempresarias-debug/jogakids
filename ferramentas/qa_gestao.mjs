// Fotos, primeiro acesso, criação de academia, correção de horário.
// QA_OUT=<pasta> QA_DONO=<usuário> QA_DONO_SENHA=<senha> QA_FOTO=<jpg> node <skill>/browser.mjs http://localhost:5095/login --script ...
import {vigiar} from './_vigia.mjs';
export default async function run(page) {
  const out = process.env.QA_OUT, erros = [], res = {}, u = 'qa' + Date.now().toString(36);
  await vigiar(page, erros);
  const foto = async n => { await page.waitForTimeout(350); await page.screenshot({path: `${out}/${n}.png`}); };
  const entrar = async (l, s) => { await page.waitForSelector('#form-login'); await page.fill('[name=login]', l); await page.fill('[name=senha]', s); await page.click('#form-login button'); };
  const sair = async () => { await page.click('[data-ir=mais]'); await page.click('[data-sair]'); await page.waitForURL('**/login'); };
  const primeira = async (nova, espera = '#placar .placar') => { await page.waitForSelector('[name=nova]'); await page.fill('[name=nova]', nova); await page.fill('[name=de_novo]', nova); await page.click('dialog .principal'); await page.waitForSelector(espera); };
  page.setDefaultTimeout(8000);
  await page.setViewportSize({width: 820, height: 1180});
  await entrar(process.env.QA_DONO, process.env.QA_DONO_SENHA); await page.waitForSelector('[data-nova], [name=nova]');
  if (await page.locator('[name=nova]').count()) await primeira(process.env.QA_DONO_SENHA + '-nova', '[data-nova]');
  await page.click('[data-nova]'); await page.fill('dialog [name=nome]', 'Academia ' + u); await page.fill('[name=gestor]', 'Gestor QA'); await page.fill('dialog [name=login]', u);
  // horário: já vem de segunda a sexta, 8h às 22h, um turno; o segundo é opcional e dá para repetir nos outros dias
  const ler = () => page.$$eval('dialog [data-h]', l => l.map(x => x.value).join(' ')); res.padrao = await ler(); await page.locator('dialog .horarios').scrollIntoViewIfNeeded(); await foto('18_horario_padrao');
  await page.fill('[data-h="0,0,0"]', '07:00'); await page.fill('[data-h="0,0,1"]', '11:00'); await page.click('[data-turno="0"]'); await page.fill('[data-h="0,1,0"]', '17:00'); await page.fill('[data-h="0,1,1"]', '21:00');
  await page.click('dialog [data-repetir]'); await page.click('dialog [data-dia="5"]'); res.sabado = await page.$$eval('[data-h^="5,"]', l => l.map(x => x.value)); await page.fill('[data-h="5,0,1"]', '12:00');
  res.sexta = await page.$$eval('[data-h^="4,"]', l => l.map(x => x.value)); await page.locator('dialog .horarios').scrollIntoViewIfNeeded(); await foto('19_horarios');
  await page.click('dialog .principal'); const senha = await page.innerText('.senha'); await foto('20_academia_criada');
  await page.click('dialog .principal'); await page.waitForSelector('dialog', {state: 'detached'}); await foto('21_academias'); await sair();
  await entrar(u, senha); await page.waitForSelector('[name=nova]'); await foto('22_primeiro_acesso'); await primeira('gestor-qa-2026'); await foto('23_vazia');
  // Colaborador pelo gestor
  await page.click('[data-ir=mais]'); await page.click('[data-novo]'); await page.fill('dialog [name=nome]', 'Colaboradora QA'); await page.fill('dialog [name=login]', u + '.m'); await page.click('dialog .principal');
  const sm = await page.innerText('.senha'); await page.click('dialog .principal'); await sair();
  await entrar(u + '.m', sm); await primeira('monitora-qa-2026'); res.abas = await page.locator('#nav button').allInnerTexts();
  // Cadastro com foto da criança e do responsável
  const porFoto = async sel => { await page.click(sel); await page.waitForSelector('.visor'); await page.locator('.visor').locator('xpath=..').locator('input[type=file]').setInputFiles(process.env.QA_FOTO); await page.waitForSelector('.visor', {state: 'detached'}); };
  await page.click('[data-entrada]'); await page.click('dialog [data-nova]'); await page.fill('dialog [name=nome]', 'Criança Com Foto'); await page.fill('dialog [name=nascimento]', '2021-03-04'); await page.fill('[data-k=nome]', 'Mãe Com Foto'); await page.fill('[data-k=telefone]', '28900008888');
  await porFoto('[data-foto-c]'); await porFoto('[data-r] .foto-btn'); await page.click('dialog button[value=entrar]'); await page.waitForSelector('.aviso.erro'); res.pediu = await page.innerText('.aviso.erro');
  await page.check('[name=autorizou]'); await foto('24_cadastro_foto'); await page.click('dialog button[value=entrar]'); await page.waitForSelector('[name=trouxe]');
  await page.click('dialog .principal'); await page.waitForSelector('.presente img.rosto'); res.foto = await page.evaluate(() => document.querySelector('.presente img').naturalWidth); await foto('25_agora_foto');
  await page.click('[data-saida]'); await page.click('dialog .principal'); await page.waitForSelector('#sairam summary'); await sair();
  // Gestor corrige o horário e olha o dia
  await entrar(u, 'gestor-qa-2026'); await page.waitForSelector('#placar .placar'); await page.click('[data-ir=relatorios]'); await page.click('[data-abrir]'); await page.click('[data-corrigir]');
  const v = await page.inputValue('[name=entrada_em]'); const d = new Date(new Date(v + 'Z') - 45 * 6e4).toISOString().slice(0, 16); await page.fill('[name=entrada_em]', d); await page.click('dialog .principal'); await page.waitForSelector('dialog', {state: 'detached'});
  await page.waitForFunction(() => document.querySelector('.indicadores')?.innerText.includes('45 min')); res.corrigiu = true;
  return {res, erros};
}
