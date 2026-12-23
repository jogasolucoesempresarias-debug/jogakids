const form = document.getElementById('form-login'), erro = form.querySelector('.erro'), btn = form.querySelector('button');
form.addEventListener('submit', async ev => {
  ev.preventDefault();
  erro.hidden = true; btn.disabled = true; btn.textContent = 'Entrando…';
  let msg = 'Sem conexão. Confira a internet e tente de novo.';
  try {
    const r = await fetch('/api/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({login: form.login.value, senha: form.senha.value})});
    const j = await r.json();
    if (j.ok) return location.replace('/');
    msg = j.erro;
  } catch (e) { /* fica a mensagem de conexão */ }
  erro.textContent = msg; erro.hidden = false; btn.disabled = false; btn.textContent = 'Entrar';
});
if ('serviceWorker' in navigator) navigator.serviceWorker.getRegistration().then(r => r && r.update());
