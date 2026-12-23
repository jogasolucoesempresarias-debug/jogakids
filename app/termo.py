"""QR code na porta e termo da área kids. Opcional: a academia liga em Mais > QR code e termo.

Dois caminhos para o aceite:
- /q/<código da academia>: QR code na porta. O responsável cadastra a criança e aceita o termo;
- /t/<link assinado>: para quem já é cadastrado. A equipe manda pelo WhatsApp e a pessoa só aceita.

A página do QR é pública, então ela NUNCA mostra nem altera cadastro que já existe. Se alterasse, quem
soubesse o telefone de um pai poderia se incluir como autorizado a buscar a criança.
"""
import hashlib
import io
import re
import time
import uuid
from collections import defaultdict

import segno
from flask import Blueprint, Response, current_app, g, jsonify, redirect, render_template, request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from psycopg.types.json import Jsonb

from app import cadastro, config, db
from app.auth import EQUIPE, corpo, exige, registrar
from app.util import Erro, codigo_qr, cpf, cpf_oculto, data, frase_horarios, mesmo_nome, modo_academia, telefone, texto

bp = Blueprint("termo", __name__)
LINK_DIAS = 7
MAX_POR_HORA_IP = 40        # a academia inteira pode sair pelo mesmo wi-fi
MAX_POR_DIA = 400
_envios = defaultdict(list)

TEXTO_PADRAO = """TERMO DE USO DA ÁREA KIDS

1. Quem assina. Declaro que sou mãe, pai ou responsável legal pela criança cadastrada e que as informações que preenchi são verdadeiras.

2. Permanência. A área kids da {academia} recebe a criança somente enquanto eu estiver na academia. {regras} Vou respeitar o tempo de permanência e os horários definidos pela academia.

3. Contato. Vou manter meu telefone por perto. A equipe pode me chamar pelo WhatsApp ou por ligação quando a criança precisar de mim, e eu vou até a área kids assim que for chamado.

4. Quem pode buscar. A criança só sai com as pessoas informadas no cadastro. Para outra pessoa buscar, eu aviso a equipe antes.

5. Saúde. Informei alergias, restrições e cuidados especiais. Não vou deixar a criança na área kids com febre, doença contagiosa ou mal-estar. A equipe não dá remédio. Em uma emergência, autorizo a equipe a acionar o socorro e a me avisar na mesma hora.

6. Alimentação e higiene. Água, lanche, troca de fralda e ida ao banheiro são combinados com a equipe, que me chama quando for preciso.

7. Pertences. Vou identificar mochila, roupas e brinquedos e evitar deixar objetos de valor.

8. Cuidados da academia. A {academia} mantém a área kids com acompanhamento da equipe durante o horário de funcionamento, registra a entrada e a saída de cada criança e me comunica qualquer ocorrência.

9. Dados pessoais (Lei 13.709/2018, LGPD). Autorizo a {academia} a usar os dados da criança e os meus somente para identificar a criança, controlar entrada e saída, cuidar da segurança dela e falar comigo. Posso pedir para ver, corrigir ou apagar esses dados a qualquer momento, direto na academia.
"""


def _regras(idade, limite, horarios):
    """As frases com o que a academia escolheu: idade, tempo e horário. O que ela não informou some do termo."""
    anos, meses = divmod(idade or 0, 12)
    horas, minutos = divmod(limite or 0, 60)
    junta = lambda *p: " e ".join(f"{n} {um if n == 1 else varios}" for n, um, varios in p if n)
    partes = ([f"a partir de {junta((anos, 'ano', 'anos'), (meses, 'mês', 'meses'))}"] if idade else []) + \
             ([f"por até {junta((horas, 'hora', 'horas'), (minutos, 'minuto', 'minutos'))} de cada vez"] if limite else [])
    return (f"Recebe crianças {', '.join(partes)}. " if partes else "") + \
           (f"Horário de funcionamento: {frase_horarios(horarios)}. " if horarios else "")


def montar(texto_academia, nome, idade=None, limite=None, horarios=None):
    t = re.sub(r"\{regras\} ?", lambda _: _regras(idade, limite, horarios), texto_academia or TEXTO_PADRAO)
    return t.replace("{academia}", nome).strip()


def _marca(t):
    return hashlib.sha256(t.encode()).hexdigest()


def _url(codigo):
    return f"{request.host_url}q/{codigo}"


def _assinador():
    return URLSafeTimedSerializer(current_app.secret_key, salt="termo-area-kids")


# ── Lado da academia ──

@bp.get("/api/termo")
@exige(*EQUIPE)
def ver():
    with db.conexao() as conn:
        a = db.um(conn, """SELECT nome, modo, termo_texto, codigo,
              (SELECT count(*) FROM crianca c WHERE c.academia_id = a.id AND c.apagada_em IS NULL) AS total,
              (SELECT count(DISTINCT t.crianca_id) FROM aceite t WHERE t.academia_id = a.id) AS aceitos
              FROM academia a WHERE id = %s""", (g.usuario["academia_id"],))
    return jsonify(ok=True, modo=a["modo"], texto=a["termo_texto"] or TEXTO_PADRAO.strip(),
                   padrao=TEXTO_PADRAO.strip(), url=_url(a["codigo"]), total=a["total"], aceitos=a["aceitos"])


@bp.put("/api/termo")
@exige("gestor")
def salvar():
    d = corpo()
    t = d.get("texto").replace("\r\n", "\n").replace("\x00", "").strip() if isinstance(d.get("texto"), str) else ""
    if not 100 <= len(t) <= 12_000:
        raise Erro("O termo precisa ter entre 100 e 12.000 letras.")
    with db.conexao() as conn:
        conn.execute("UPDATE academia SET modo = %s, termo_texto = %s WHERE id = %s",
                     (modo_academia(d.get("modo")), None if t == TEXTO_PADRAO.strip() else t, g.usuario["academia_id"]))
        registrar(conn, "termo_ajustado", modo=d["modo"])
    return jsonify(ok=True)


@bp.post("/api/termo/novo-codigo")
@exige("gestor")
def trocar_codigo():
    with db.conexao() as conn:
        conn.execute("UPDATE academia SET codigo = %s WHERE id = %s", (codigo_qr(), g.usuario["academia_id"]))
        registrar(conn, "qr_trocado")
    return jsonify(ok=True)


@bp.get("/api/qr.svg")
@exige(*EQUIPE)
def qr():
    with db.conexao() as conn:
        a = db.um(conn, "SELECT codigo FROM academia WHERE id = %s", (g.usuario["academia_id"],))
    b = io.BytesIO()
    segno.make(_url(a["codigo"]), error="m").save(b, kind="svg", border=2, dark="#13171E", light="#FFFFFF",
                                                   xmldecl=False, omitsize=True)
    return Response(b.getvalue(), mimetype="image/svg+xml")


@bp.get("/api/criancas/<int:cid>/termo-links")
@exige(*EQUIPE)
def links(cid):
    """Um link por responsável, para mandar no WhatsApp dele. Vale 7 dias."""
    ac = g.usuario["academia_id"]
    with db.conexao() as conn:
        cadastro.achar_crianca(conn, cid)
        resp = cadastro.responsaveis_de(conn, ac, [cid])[cid]
    return jsonify(ok=True, links={r["id"]: f"{request.host_url}t/{_assinador().dumps([ac, cid, r['id']])}" for r in resp})


@bp.get("/cartaz")
def cartaz():
    u = g.usuario
    if not u or u["papel"] not in EQUIPE or u["trocar_senha"] or not u["academia_ativa"]:
        return redirect("/")
    return render_template("cartaz.html", academia=u["academia"], app_nome=config.APP_NOME)


@bp.get("/termo/<int:cid>")
def comprovante(cid):
    u = g.usuario
    if not u or u["papel"] not in EQUIPE or u["trocar_senha"] or not u["academia_ativa"]:
        return redirect("/")
    with db.conexao() as conn:
        c = cadastro.achar_crianca(conn, cid)
        t = db.um(conn, "SELECT * FROM aceite WHERE crianca_id = %s ORDER BY em DESC LIMIT 1", (cid,))
    if not t:
        raise Erro("Esta criança ainda não tem termo aceito.", 404)
    numero = t["cpf"] and (f"{t['cpf'][:3]}.{t['cpf'][3:6]}.{t['cpf'][6:9]}-{t['cpf'][9:]}" if u["papel"] == "gestor"
                           else cpf_oculto(t["cpf"]))
    return render_template("termo.html", c=c, t=t, cpf=numero, academia=u["academia"], marca=_marca(t["texto"]),
                           app_nome=config.APP_NOME)


# ── Lado do responsável (sem login) ──

def _freio():
    ip, agora_ = request.remote_addr or "?", time.time()
    _envios[ip] = [t for t in _envios[ip] if t > agora_ - 3600]
    if len(_envios[ip]) >= MAX_POR_HORA_IP:
        raise Erro("Muitos cadastros seguidos por esta conexão. Fale com a equipe da área kids.", 429)
    _envios[ip].append(agora_)


def _academia(conn, codigo):
    a = db.um(conn, "SELECT id, nome, termo_texto, idade_min_meses, limite_min, horarios FROM academia WHERE codigo = %s AND ativa AND termo_ativo", (codigo,))
    if not a:
        raise Erro("O cadastro pelo celular não está disponível. Fale com a equipe da área kids.", 404)
    return a, montar(a["termo_texto"], a["nome"], a["idade_min_meses"], a["limite_min"], a["horarios"])


def _conferir_aceite(d, texto_termo):
    if d.get("aceito") is not True:
        raise Erro("Para continuar, leia e aceite o termo.")
    if d.get("marca") != _marca(texto_termo):
        raise Erro("A academia atualizou o termo agora há pouco. Recarregue a página e leia de novo.", 409)


def _guardar_cpf(conn, ac, rid, numero):
    """Completa quem ainda não tem CPF. Nunca troca um CPF nem repete o de outra pessoa."""
    conn.execute("""UPDATE responsavel SET cpf = %s WHERE id = %s AND cpf IS NULL
                       AND NOT EXISTS (SELECT 1 FROM responsavel x WHERE x.academia_id = %s AND x.cpf = %s)""",
                 (numero, rid, ac, numero))


def _quem_e(conn, ac, r):
    """Acha o responsável que já tem cadastro: pelo CPF; sem ele, por telefone e nome iguais."""
    x = db.um(conn, "SELECT id FROM responsavel WHERE academia_id = %s AND cpf = %s", (ac, r["cpf"]))
    if x:
        return x["id"]
    x = next((x for x in db.todos(conn, "SELECT id, nome FROM responsavel WHERE academia_id = %s AND telefone = %s "
                                        "AND cpf IS NULL ORDER BY id", (ac, r["telefone"])) if mesmo_nome(x["nome"], r["nome"])), None)
    if x:
        _guardar_cpf(conn, ac, x["id"], r["cpf"])
    return x and x["id"]


def _outro(conn, ac, o):
    """Quem mais busca e já tem cadastro com este CPF: usa o cadastro que existe, sem mudar nada nele.
    CPF de alguém com outro nome é engano: a pessoa entra sem CPF, e a página não conta de quem ele é."""
    x = o["cpf"] and db.um(conn, "SELECT id, nome, telefone FROM responsavel WHERE academia_id = %s AND cpf = %s", (ac, o["cpf"]))
    if not x:
        return o
    return {**o, **x} if mesmo_nome(x["nome"].split()[0], o["nome"].split()[0]) else {**o, "cpf": None}


def _crianca_que_ja_existe(conn, ac, nome, nasc, rid):
    """A mãe se cadastra hoje, o pai amanhã: a criança é uma só. Na dúvida (dois iguais), cria outra."""
    iguais = [c for c in db.todos(conn, """SELECT c.id, c.nome, c.nascimento,
              EXISTS (SELECT 1 FROM vinculo v WHERE v.crianca_id = c.id AND v.responsavel_id = %s) AS minha
              FROM crianca c WHERE c.academia_id = %s AND c.apagada_em IS NULL ORDER BY c.id""", (rid, ac))
              if mesmo_nome(c["nome"], nome)]
    minha = next((c["id"] for c in iguais if c["minha"]), None)
    if minha:
        return minha
    achadas = [c["id"] for c in iguais if c["nascimento"] == nasc]
    return achadas[0] if len(achadas) == 1 else None


def _gravar_aceite(conn, ac, cid, nome, tel, numero, parentesco, texto_termo, origem):
    conn.execute("""INSERT INTO aceite (academia_id, crianca_id, nome, telefone, cpf, parentesco, texto, origem, ip, navegador)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                 (ac, cid, nome, tel, numero, parentesco, texto_termo, origem, request.remote_addr,
                  (request.user_agent.string or "")[:300]))


@bp.get("/api/publico/q/<codigo>")
def pagina_qr(codigo):
    with db.conexao() as conn:
        a, t = _academia(conn, codigo)
    return jsonify(ok=True, academia=a["nome"], texto=t, marca=_marca(t), idade_min_meses=a["idade_min_meses"])


@bp.post("/api/publico/q/<codigo>")
def cadastrar(codigo):
    d = corpo()
    if d.get("site"):                       # campo escondido: gente não vê, robô preenche
        return jsonify(ok=True)
    try:
        oid = uuid.UUID(str(d.get("id")))
    except ValueError:
        raise Erro("Pedido inválido.") from None
    criancas, r, outros = d.get("criancas"), d.get("responsavel"), d.get("outros") or []
    if not isinstance(r, dict) or not isinstance(criancas, list) or not isinstance(outros, list) \
            or not 1 <= len(criancas) <= 5 or len(outros) > 4 \
            or not all(isinstance(x, dict) for x in [*criancas, *outros]):
        raise Erro("Pedido inválido.")
    r = {"nome": texto(r.get("nome"), "o seu nome"), "telefone": telefone(r.get("telefone")),
         "cpf": cpf(r.get("cpf"), obrigatorio=True),
         "parentesco": texto(r.get("parentesco"), "o que você é da criança", 30)}
    # Só estes campos: um "id" mandado de fora nunca pode apontar para o cadastro de outra pessoa.
    # CPF em branco é aceito: nem todo mundo sabe o da avó de cabeça, e a equipe completa depois.
    outros = [{"id": None, "nome": texto(o.get("nome"), "o nome de quem mais traz ou busca"), "telefone": telefone(o.get("telefone")),
               "cpf": cpf(o.get("cpf") or None), "parentesco": o.get("parentesco")} for o in outros]
    numeros = [x["cpf"] for x in (r, *outros) if x["cpf"]]
    if len(numeros) != len(set(numeros)):
        raise Erro("O mesmo CPF foi informado para duas pessoas. Confira os números.")
    criancas = [{"nome": texto(c.get("nome"), "o nome da criança"), "alerta": c.get("alerta"),
                 "nascimento": data(c.get("nascimento"), "o nascimento da criança", True)} for c in criancas]
    _freio()
    with db.conexao() as conn:
        a, t = _academia(conn, codigo)
        _conferir_aceite(d, t)
        ac = a["id"]
        if db.um(conn, "SELECT count(*) AS n FROM operacao WHERE academia_id = %s AND tipo = 'qr' "
                       "AND em > now() - interval '1 day'", (ac,))["n"] >= MAX_POR_DIA:
            raise Erro("O cadastro pelo celular está pausado. Fale com a equipe da área kids.", 429)
        if not db.um(conn, "INSERT INTO operacao (id, academia_id, tipo, resultado) VALUES (%s,%s,'qr',%s) "
                           "ON CONFLICT DO NOTHING RETURNING id", (oid, ac, Jsonb({}))):
            return jsonify(ok=True)         # tocou duas vezes em enviar
        eu = _quem_e(conn, ac, r)
        outros = [_outro(conn, ac, o) for o in outros]
        for c in criancas:
            cid = _crianca_que_ja_existe(conn, ac, c["nome"], c["nascimento"], eu)
            if cid:
                # Já existe: a pessoa entra no fim da lista, marcada como nova, e nada do que estava lá muda.
                if not eu:
                    eu = db.um(conn, "INSERT INTO responsavel (academia_id, nome, telefone, cpf) VALUES (%s,%s,%s,%s) RETURNING id",
                               (ac, r["nome"], r["telefone"], r["cpf"]))["id"]
                cadastro.ligar(conn, ac, cid, eu, r["parentesco"], novo=True)
                registrar(conn, "termo_pelo_qr", cid, academia=ac)
            else:
                # Quem já tem cadastro continua com o nome e o telefone que a equipe conhece.
                p = db.um(conn, "SELECT nome, telefone FROM responsavel WHERE id = %s", (eu,)) if eu else {}
                cid, ids = cadastro.criar(conn, {**c, "nascimento": c["nascimento"].isoformat(), "autorizou_foto": d.get("foto") is True,
                                                 "responsaveis": [{**r, **p, "id": eu}, *outros]}, ac, None, origem="qr")
                # Irmãos no mesmo formulário dividem os mesmos responsáveis.
                eu, outros = ids[0], [{**o, "id": i} for o, i in zip(outros, ids[1:])]
                registrar(conn, "crianca_pelo_qr", cid, academia=ac)
            _gravar_aceite(conn, ac, cid, r["nome"], r["telefone"], r["cpf"], r["parentesco"], t, "qr")
        cadastro.mudou_base(conn, ac)
    return jsonify(ok=True), 201


def _abrir_link(conn, token):
    try:
        ac, cid, rid = _assinador().loads(token, max_age=LINK_DIAS * 86400)
    except (BadSignature, ValueError, TypeError):
        raise Erro("Este link venceu. Peça outro para a equipe da área kids.", 404) from None
    l = db.um(conn, """SELECT a.nome AS academia, a.termo_texto, a.idade_min_meses, a.limite_min, a.horarios, c.nome AS crianca, r.id AS rid, r.nome, r.telefone, r.cpf, v.parentesco,
                 EXISTS (SELECT 1 FROM aceite t WHERE t.crianca_id = c.id) AS aceito
              FROM vinculo v JOIN crianca c ON c.id = v.crianca_id JOIN responsavel r ON r.id = v.responsavel_id
              JOIN academia a ON a.id = v.academia_id
             WHERE v.academia_id = %s AND v.crianca_id = %s AND v.responsavel_id = %s AND a.ativa AND a.termo_ativo""",
              (ac, cid, rid))
    if not l:
        raise Erro("Este link não vale mais. Fale com a equipe da área kids.", 404)
    return ac, cid, l, montar(l["termo_texto"], l["academia"], l["idade_min_meses"], l["limite_min"], l["horarios"])


@bp.get("/api/publico/t/<token>")
def pagina_link(token):
    with db.conexao() as conn:
        _, _, l, t = _abrir_link(conn, token)
    return jsonify(ok=True, academia=l["academia"], texto=t, marca=_marca(t), crianca=l["crianca"],
                   responsavel=l["nome"], aceito=l["aceito"], pede_cpf=not l["cpf"])


@bp.post("/api/publico/t/<token>")
def aceitar_link(token):
    d = corpo()
    _freio()
    with db.conexao() as conn:
        ac, cid, l, t = _abrir_link(conn, token)
        if not l["aceito"]:
            _conferir_aceite(d, t)
            numero = l["cpf"] or cpf(d.get("cpf"), obrigatorio=True)
            _guardar_cpf(conn, ac, l["rid"], numero)
            _gravar_aceite(conn, ac, cid, l["nome"], l["telefone"], numero, l["parentesco"], t, "link")
            if d.get("foto") is True:
                conn.execute("UPDATE crianca SET autorizou_foto_em = coalesce(autorizou_foto_em, now()) WHERE id = %s", (cid,))
            cadastro.mudou_base(conn, ac)
    return jsonify(ok=True)
