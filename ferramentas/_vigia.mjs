// Anota em `erros` toda exceção e todo erro de console da página. page.on('pageerror') não serve: o navegador
// usado nos roteiros (patchright) não repassa esses eventos. Antes de começar, prova que está enxergando.
export async function vigiar(page, erros) {
  const c = await page.context().newCDPSession(page), anota = t => erros.push(String(t).slice(0, 300));
  c.on('Runtime.exceptionThrown', ({exceptionDetails: d}) => anota('EXC ' + (d.exception?.description || d.text)));
  c.on('Runtime.consoleAPICalled', e => e.type === 'error' && anota('console: ' + e.args.map(a => a.value ?? a.description).join(' ')));
  c.on('Log.entryAdded', ({entry: e}) => e.level === 'error' && anota(`${e.text} ${e.url || ''}`));
  await c.send('Runtime.enable'); await c.send('Log.enable');
  await c.send('Runtime.evaluate', {expression: "setTimeout(() => { throw new Error('teste-da-vigia'); })"});
  for (let i = 0; i < 40 && !erros.some(e => e.includes('teste-da-vigia')); i++) await new Promise(r => setTimeout(r, 50));
  const n = erros.findIndex(e => e.includes('teste-da-vigia'));
  if (n < 0) throw new Error('A vigia não está enxergando os erros da página.');
  erros.splice(n, 1);
}
