# JOGA Kids

Entrada e saída da área kids de academias, no lugar do papel e caneta. PWA para celular, tablet e PC.

**Stack:** Flask + Waitress, PostgreSQL (psycopg 3), HTML/CSS/JS sem framework. Uma instalação atende várias academias.

## Quem vê o quê

| Acesso | Telas |
|---|---|
| Colaborador (`monitor`) | Agora, Famílias |
| Gestor (`gestor`) | + Relatórios, Equipe, Ajustes, QR code e termo, apagar cadastro, corrigir horário |
| Plataforma (`plataforma`) | Academias: criar, suspender, nova senha do gestor. **Não vê dado de criança**, só contagem |

## Os três modos (a academia escolhe em Mais; você marca o inicial ao criar)

| Modo | QR code e termo | Balcão |
|---|---|---|
| Simples (padrão) | não tem | responsável, telefone, nome e nascimento da criança |
| Híbrido | completo, com CPF e termo | igual ao Simples |
| Completo | completo, com CPF e termo | também pede CPF e termo |

No Completo, o que faltar fica marcado como "incompleto", mas **nunca impede a entrada**. Trocar de modo não apaga nada.

## Regras

- Obrigatório sempre: nome e **nascimento** da criança, nome e telefone de um responsável.
- O cadastro começa pelo responsável, com vários filhos. Uma criança pode ter até 6 pessoas que trazem ou buscam.
- **A criança é uma só**, mesmo que pai e mãe se cadastrem separados: vale nome completo + nascimento.
  No balcão o app avisa e a equipe decide; pelo QR code ele junta sozinho e a pessoa aparece como "novo no cadastro"
  até a equipe vê-la com a criança. Não junta cadastros já duplicados.
- "Outra pessoa trouxe": a equipe inclui a pessoa na hora da entrada, sem esperar aceite de ninguém.
- Idade mínima e tempo máximo (em Mais, ou ao criar a academia) **avisam** a equipe e entram no termo; não bloqueiam.
  Quem passa do tempo gera aviso com som e um número no menu, em qualquer tela.
- Horário de funcionamento por dia, com até dois turnos, nas mesmas telas; entra no termo. Não bloqueia nem avisa na entrada.
- Irmãos entram e saem juntos, mas cada um tem a sua visita e o seu tempo.
- "Quem não pode buscar" aparece em vermelho na saída da criança e dos irmãos. É aviso: não bloqueia.
- CPF não se repete na academia. Só o gestor vê inteiro; o aparelho guarda só o miolo (`***.456.789-**`).
- A mesma criança não entra duas vezes (trava no banco, vale com vários aparelhos).
- Saída pede quem está levando. Pessoa fora do cadastro é permitida, com aviso, e fica marcada no relatório.
- Entrada e saída aceitam horário informado (esqueceram de lançar): entrada até 24 h atrás.
- "Chamar" traz motivos prontos (água, banheiro, fralda, fome...) e texto livre. Abre o WhatsApp com a mensagem
  escrita; quem envia é a pessoa. Os textos ficam em `CHAMADAS`, no `static/app.js`.
- Foto só com a autorização do responsável marcada; tirou a autorização, a foto é apagada. Fica no Postgres, sai só com login.
- Apagar cadastro (LGPD) apaga nome, fotos, telefone e cuidados; a visita fica sem identificação.
- Relatório: as réguas de cada número estão no topo de `app/relatorio.py`.

## Sem internet

Entrada, saída, cadastro novo (com foto) e busca funcionam. Todo registro é gravado primeiro no aparelho e depois
sobe por `POST /api/lote`; cada um tem um código próprio, então reenviar não duplica.

- A fila sobe com o app aberto. Fechou sem internet: sobe na próxima abertura.
- Dois aparelhos sem internet registraram a mesma visita: o servidor junta em uma só.
- Registro que o servidor não aceita vira uma faixa vermelha com a lista, para alguém resolver.
- Precisam de internet: login, editar cadastro, relatórios, equipe, ajustes e o cadastro pelo QR code.
- O aparelho abre sem internet por até 3 dias desde o último contato; registro de entrada sobe com até 7 dias.
- Sair apaga nomes e fotos do aparelho; registro que ainda não subiu continua guardado.

## QR code e termo (modos Híbrido e Completo)

O responsável lê o código na porta, cadastra os filhos com CPF e aceita o termo. A criança aparece em "Cadastros novos pelo
QR code" e a equipe confere os dados na primeira entrada. Desligado, nada disso aparece.

- Sem termo aceito o app avisa e oferece o link por WhatsApp, mas **não bloqueia** a entrada.
- A página pública não mostra nem altera cadastro existente: em criança repetida, só acrescenta a pessoa e o aceite.
- CPF: obrigatório para quem preenche; para quem mais busca, pode ficar em branco.
- No texto do termo, `{academia}` vira o nome e `{regras}` vira idade mínima, tempo máximo e horário.
- O aceite guarda o texto lido, nome, telefone, data, IP e aparelho; há comprovante para imprimir.
- O texto padrão (`TEXTO_PADRAO`, em `app/termo.py`) é um modelo: **o advogado da academia precisa revisar**.
- O QR aponta para o endereço em que o app está aberto; gerado em `localhost`, não abre em outro celular.

## Rodar no PC

1. Copiar `.env.example` para `.env`; preencher `DB_PASSWORD` e `ADMIN_LOGIN`.
2. `.venv\Scripts\python.exe -X utf8 init_db.py` (cria o banco, as tabelas e o seu acesso)
3. `.venv\Scripts\python.exe -X utf8 seed_demo.py` (academia de demonstração, gente inventada)
4. `.venv\Scripts\python.exe -X utf8 server.py` e abrir http://localhost:5095

A câmera do navegador só funciona em `localhost` ou em HTTPS.

## Testes

`.venv\Scripts\python.exe -m pytest` cria e apaga o banco `joga_kids_teste`. Telas: `ferramentas/qa_*.mjs`
(`telas`, `gestao`, `offline`, `termo`, `familia`; o cabeçalho de cada um diz como rodar). Rodar contra a demonstração e refazê-la depois.

## Produção

Endereço: https://jogakids.jogasolucoes.com.br. Push na `main` roda os testes e gera a imagem no GHCR;
`docker/compose.prod.yml` vai para o Portainer.

1. No Postgres compartilhado, usuário e banco próprios:
   `CREATE ROLE joga_kids LOGIN PASSWORD '...'` e `CREATE DATABASE joga_kids OWNER joga_kids`.
2. Subir a stack com `SECRET_KEY`, `DB_PASSWORD` e `ADMIN_LOGIN`.
3. No contêiner: `python -X utf8 init_db.py` (cria as tabelas e mostra a senha provisória do administrador uma vez).
4. Demonstração, se quiser: `python -X utf8 seed_demo.py`. Rodar de novo no dia da apresentação renova os horários.

O app aplica o `app/esquema.py` ao subir: versão nova atualiza o banco sozinha. Coluna nova em tabela que já existe
precisa de um `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` lá.

**Academia nova:** entrar com o seu acesso, Academias, Nova academia. Sai com usuário e senha do gestor.
