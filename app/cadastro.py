"""Cadastro da criança, dos responsáveis e as fotos (opcionais)."""
import io

from flask import Blueprint, Response, g, jsonify, request
from PIL import Image, ImageOps

from app import db
from app.auth import EQUIPE, corpo, exige, registrar
from app.util import Erro, agora, cpf, cpf_oculto, data, inteiro, mesmo_nome, telefone, texto

bp = Blueprint("cadastro", __name__)
MAX_RESPONSAVEIS = 6
FOTO_LADO = 480


def url_foto(tipo, dono_id, atualizada_em):
    return f"/fotos/{tipo}/{dono_id}?v={int(atualizada_em.timestamp())}" if atualizada_em else None


def responsaveis_de(conn, academia_id, criancas, cpf_inteiro=False) -> dict:
    """{crianca_id: [responsáveis em ordem]}: o primeiro é o principal. O CPF inteiro é só para o gestor."""
    saida = {c: [] for c in criancas}
    if not criancas:
        return saida
    for r in db.todos(conn, """
            SELECT v.crianca_id, r.id, r.nome, r.telefone, r.cpf, v.parentesco, v.novo, f.atualizada_em
              FROM vinculo v JOIN responsavel r ON r.id = v.responsavel_id
              LEFT JOIN foto f ON f.tipo = 'responsavel' AND f.dono_id = r.id
             WHERE v.academia_id = %s AND v.crianca_id = ANY(%s)
             ORDER BY v.crianca_id, v.ordem, r.id""", (academia_id, list(criancas))):
        saida[r["crianca_id"]].append({
            "id": r["id"], "nome": r["nome"], "telefone": r["telefone"], "parentesco": r["parentesco"],
            "cpf": r["cpf"] if cpf_inteiro else cpf_oculto(r["cpf"]), "novo": r["novo"],
            "foto": url_foto("responsavel", r["id"], r["atualizada_em"])})
    return saida


def achar_crianca(conn, crianca_id, travar=False):
    c = db.um(conn, "SELECT * FROM crianca WHERE id = %s AND academia_id = %s AND apagada_em IS NULL"
              + (" FOR UPDATE" if travar else ""), (crianca_id, g.usuario["academia_id"]))
    if not c:
        raise Erro("Criança não encontrada.", 404)
    return c


def mudou_base(conn, academia_id):
    conn.execute("UPDATE academia SET versao_base = versao_base + 1 WHERE id = %s", (academia_id,))


def _limpar_orfaos(conn, ids):
    """Responsável que não ficou ligado a nenhuma criança sai do banco, com a foto."""
    fora = [r["id"] for r in db.todos(conn, """
        DELETE FROM responsavel r WHERE r.id = ANY(%s)
           AND NOT EXISTS (SELECT 1 FROM vinculo v WHERE v.responsavel_id = r.id) RETURNING r.id""", (list(ids),))]
    if fora:
        conn.execute("DELETE FROM foto WHERE tipo = 'responsavel' AND dono_id = ANY(%s)", (fora,))


def _ler_responsaveis(lista):
    if not isinstance(lista, list) or not lista:
        raise Erro("Informe pelo menos um responsável, com nome e telefone.")
    if len(lista) > MAX_RESPONSAVEIS:
        raise Erro(f"São no máximo {MAX_RESPONSAVEIS} responsáveis por criança.")
    saida = []
    for r in lista:
        if not isinstance(r, dict):
            raise Erro("Responsável inválido.")
        saida.append({"id": inteiro(r.get("id"), "o responsável", obrigatorio=False),
                      "nome": texto(r.get("nome"), "o nome do responsável"),
                      "telefone": telefone(r.get("telefone")),
                      # Sem CPF no pedido = não mexe no que já tem; vazio ("") = tirar.
                      "cpf": cpf(r.get("cpf")), "tirar_cpf": r.get("cpf") == "",
                      "parentesco": texto(r.get("parentesco"), "o parentesco", 30, obrigatorio=False)})
    ids = [r["id"] for r in saida if r["id"]]
    if len(ids) != len(set(ids)):
        raise Erro("O mesmo responsável foi informado duas vezes.")
    return saida


def _gravar_responsavel(conn, ac, r):
    """Cria ou atualiza um responsável e devolve o id. O CPF não se repete dentro da academia."""
    outro = r["cpf"] and db.um(conn, "SELECT id, nome FROM responsavel WHERE academia_id = %s AND cpf = %s "
                                     "AND id IS DISTINCT FROM %s", (ac, r["cpf"], r["id"]))
    if outro:
        if r["id"] or not mesmo_nome(outro["nome"].split()[0], r["nome"].split()[0]):
            raise Erro(f"Este CPF já está no cadastro de {outro['nome']}.", 409)
        r["id"] = outro["id"]               # a mesma pessoa, digitada de novo
        if mesmo_nome(outro["nome"], r["nome"]):
            r["nome"] = outro["nome"]
    if not r["id"]:
        return db.um(conn, "INSERT INTO responsavel (academia_id, nome, telefone, cpf) VALUES (%s,%s,%s,%s) "
                           "RETURNING id", (ac, r["nome"], r["telefone"], r["cpf"]))["id"]
    if not db.um(conn, "UPDATE responsavel SET nome = %s, telefone = %s, "
                       "cpf = CASE WHEN %s THEN NULL ELSE coalesce(%s, cpf) END "
                       "WHERE id = %s AND academia_id = %s RETURNING id",
                 (r["nome"], r["telefone"], r["tirar_cpf"], r["cpf"], r["id"], ac)):
        raise Erro("Responsável não encontrado.", 404)
    return r["id"]


def ligar(conn, ac, crianca_id, responsavel_id, parentesco, novo=False) -> bool:
    """Acrescenta uma pessoa à criança, no fim da lista. False = a lista já está cheia."""
    v = db.um(conn, "SELECT count(*) AS n, coalesce(max(ordem), -1) + 1 AS ordem, "
                    "coalesce(bool_or(responsavel_id = %s), false) AS ja FROM vinculo WHERE crianca_id = %s",
              (responsavel_id, crianca_id))
    if v["ja"]:
        return True
    if v["n"] >= MAX_RESPONSAVEIS:
        return False
    conn.execute("INSERT INTO vinculo (academia_id, crianca_id, responsavel_id, parentesco, ordem, novo) "
                 "VALUES (%s,%s,%s,%s,%s,%s)", (ac, crianca_id, responsavel_id, parentesco, v["ordem"], novo))
    return True


def incluir_pessoa(conn, ac, criancas, dados):
    """"Outra pessoa trouxe": a equipe inclui a pessoa na hora. Se ela já é responsável aqui, usa o mesmo cadastro."""
    r = _ler_responsaveis([dados])[0]
    if not r["id"] and not r["cpf"]:
        x = next((x for x in db.todos(
            conn, "SELECT id, nome FROM responsavel WHERE academia_id = %s AND telefone = %s ORDER BY id",
            (ac, r["telefone"])) if mesmo_nome(x["nome"], r["nome"])), None)
        if x:
            r.update(id=x["id"], nome=x["nome"])    # "sara prado" não estraga o "Sara Prado" que já está lá
    rid = _gravar_responsavel(conn, ac, r)
    for cid in criancas:
        c = achar_crianca(conn, cid, travar=True)
        if not ligar(conn, ac, cid, rid, r["parentesco"]):
            raise Erro(f"{c['nome']} já tem {MAX_RESPONSAVEIS} responsáveis. Edite o cadastro antes.")
    mudou_base(conn, ac)
    return rid


def gravar(conn, crianca_id, d, ac, autor_id):
    """Grava os dados comuns ao cadastro novo e à edição. Devolve os ids dos responsáveis."""
    responsaveis = _ler_responsaveis(d.get("responsaveis"))
    antes = {r["responsavel_id"]: r["novo"] for r in
             db.todos(conn, "SELECT responsavel_id, novo FROM vinculo WHERE crianca_id = %s", (crianca_id,))}
    ids = []
    for r in responsaveis:
        r["id"] = _gravar_responsavel(conn, ac, r)
        if r["id"] in ids:
            raise Erro("O mesmo responsável foi informado duas vezes.")
        ids.append(r["id"])
    conn.execute("DELETE FROM vinculo WHERE crianca_id = %s", (crianca_id,))
    for i, r in enumerate(responsaveis):
        conn.execute("INSERT INTO vinculo (academia_id, crianca_id, responsavel_id, parentesco, ordem, novo) "
                     "VALUES (%s,%s,%s,%s,%s,%s)", (ac, crianca_id, r["id"], r["parentesco"], i, antes.get(r["id"], False)))
    _limpar_orfaos(conn, set(antes) - set(ids))

    autorizou = d.get("autorizou_foto") is True
    conn.execute("""UPDATE crianca SET
            autorizou_foto_em  = CASE WHEN %(s)s THEN coalesce(autorizou_foto_em, now()) END,
            autorizou_foto_reg = CASE WHEN %(s)s THEN coalesce(autorizou_foto_reg, %(u)s) END
          WHERE id = %(c)s""", {"s": autorizou, "u": autor_id, "c": crianca_id})
    if not autorizou:       # autorização retirada: a foto da criança sai junto
        conn.execute("DELETE FROM foto WHERE tipo = 'crianca' AND dono_id = %s", (crianca_id,))
        conn.execute("""DELETE FROM foto f WHERE f.tipo = 'responsavel' AND f.dono_id = ANY(%s)
             AND NOT EXISTS (SELECT 1 FROM vinculo v JOIN crianca c ON c.id = v.crianca_id
                              WHERE v.responsavel_id = f.dono_id AND c.autorizou_foto_em IS NOT NULL)""", (ids,))
    mudou_base(conn, ac)
    return ids


def _dados_crianca(d):
    """O nascimento é sempre obrigatório: com o nome, é o que diz se duas crianças são a mesma."""
    nome, nasc = texto(d.get("nome"), "o nome da criança"), data(d.get("nascimento"), "o nascimento da criança", True)
    if not (agora().year - 18 <= nasc.year and nasc <= agora().date()):
        raise Erro("Confira a data de nascimento.")
    return (nome, nasc,
            texto(d.get("alerta"), "o cuidado especial", 200, obrigatorio=False),
            texto(d.get("nao_pode_buscar"), "quem não pode buscar", 200, obrigatorio=False))


@bp.get("/api/base")
@exige(*EQUIPE)
def base():
    """Todas as crianças da academia, para o aparelho achar e dar entrada mesmo sem internet."""
    ac = g.usuario["academia_id"]
    with db.conexao() as conn:
        versao = db.um(conn, "SELECT versao_base FROM academia WHERE id = %s", (ac,))["versao_base"]
        linhas = db.todos(conn, """
            SELECT c.id, c.nome, c.nascimento, c.alerta, c.nao_pode_buscar, c.conferido_em, c.autorizou_foto_em, f.atualizada_em,
                   ult.em AS ultima, ult.n AS visitas,
                   EXISTS (SELECT 1 FROM aceite t WHERE t.crianca_id = c.id) AS termo
              FROM crianca c
              LEFT JOIN foto f ON f.tipo = 'crianca' AND f.dono_id = c.id
              LEFT JOIN (SELECT crianca_id, max(entrada_em) AS em, count(*) AS n FROM visita
                          WHERE academia_id = %s AND cancelada_em IS NULL GROUP BY crianca_id) ult ON ult.crianca_id = c.id
             WHERE c.academia_id = %s AND c.apagada_em IS NULL ORDER BY c.nome""", (ac, ac))
        resp = responsaveis_de(conn, ac, [c["id"] for c in linhas])
    return jsonify(ok=True, versao=versao, criancas=[{
        "id": c["id"], "nome": c["nome"], "nascimento": c["nascimento"].isoformat() if c["nascimento"] else None,
        "alerta": c["alerta"], "nao_pode_buscar": c["nao_pode_buscar"], "foto": url_foto("crianca", c["id"], c["atualizada_em"]),
        "autorizou_foto": bool(c["autorizou_foto_em"]), "visitas": c["visitas"] or 0,
        "ultima": c["ultima"].isoformat() if c["ultima"] else None, "termo": c["termo"],
        "conferir": c["conferido_em"] is None, "responsaveis": resp[c["id"]]} for c in linhas])


@bp.get("/api/criancas/<int:cid>")
@exige(*EQUIPE)
def ver(cid):
    ac = g.usuario["academia_id"]
    with db.conexao() as conn:
        c = achar_crianca(conn, cid)
        foto = db.um(conn, "SELECT atualizada_em FROM foto WHERE tipo = 'crianca' AND dono_id = %s", (cid,))
        resp = responsaveis_de(conn, ac, [cid], cpf_inteiro=g.usuario["papel"] == "gestor")[cid]
        visitas = db.todos(conn, """
            SELECT id, entrada_em, saida_em, trouxe_nome, retirou_nome, retirou_autorizado, obs FROM visita
             WHERE crianca_id = %s AND cancelada_em IS NULL ORDER BY entrada_em DESC LIMIT 15""", (cid,))
        termo = db.um(conn, "SELECT nome, em, origem FROM aceite WHERE crianca_id = %s ORDER BY em DESC LIMIT 1", (cid,))
        res = db.um(conn, """
            SELECT count(*) AS n, round(avg(extract(epoch FROM saida_em - entrada_em) / 60))::int AS media
              FROM visita WHERE crianca_id = %s AND cancelada_em IS NULL""", (cid,))
    return jsonify(ok=True, crianca={
        "id": cid, "nome": c["nome"], "nascimento": c["nascimento"].isoformat() if c["nascimento"] else None,
        "alerta": c["alerta"], "nao_pode_buscar": c["nao_pode_buscar"], "autorizou_foto": bool(c["autorizou_foto_em"]),
        "foto": url_foto("crianca", cid, foto["atualizada_em"]) if foto else None, "responsaveis": resp,
        "criado_em": c["criado_em"].isoformat(), "conferir": c["conferido_em"] is None,
        "termo": {**termo, "em": termo["em"].isoformat()} if termo else None, "total_visitas": res["n"], "media_min": res["media"],
        "visitas": [{**v, "entrada_em": v["entrada_em"].isoformat(),
                     "saida_em": v["saida_em"].isoformat() if v["saida_em"] else None} for v in visitas]})


def criar(conn, d, academia_id, autor_id, em=None, origem="balcao"):
    """Usado pela equipe (via /api/lote) e pelo QR code. Quem cadastra no balcão já conferiu a pessoa."""
    cid = db.um(conn, """INSERT INTO crianca (academia_id, nome, nascimento, alerta, nao_pode_buscar, criado_por,
                criado_em, origem, conferido_em) VALUES (%s,%s,%s,%s,%s,%s,coalesce(%s, now()),%s,%s) RETURNING id""",
                (academia_id, *_dados_crianca(d), autor_id, em, origem, agora() if origem == "balcao" else None))["id"]
    return cid, gravar(conn, cid, d, academia_id, autor_id)


@bp.put("/api/criancas/<int:cid>")
@exige(*EQUIPE)
def editar(cid):
    d = corpo()
    dados = _dados_crianca(d)
    with db.conexao() as conn:
        achar_crianca(conn, cid, travar=True)
        conn.execute("UPDATE crianca SET nome = %s, nascimento = %s, alerta = %s, nao_pode_buscar = %s WHERE id = %s",
                     (*dados, cid))
        ids = gravar(conn, cid, d, g.usuario["academia_id"], g.usuario["id"])
        registrar(conn, "crianca_editada", cid)
    return jsonify(ok=True, id=cid, responsaveis=ids)


@bp.delete("/api/criancas/<int:cid>")
@exige("gestor")
def apagar(cid):
    """Pedido da família (LGPD): apaga nome, fotos, cuidados e responsáveis de verdade. As visitas
    ficam sem identificação, para os números do relatório continuarem certos."""
    with db.conexao() as conn:
        achar_crianca(conn, cid, travar=True)
        if db.um(conn, "SELECT 1 AS x FROM visita WHERE crianca_id = %s AND saida_em IS NULL "
                       "AND cancelada_em IS NULL", (cid,)):
            raise Erro("Esta criança está na área kids agora. Registre a saída antes de apagar.", 409)
        ids = {r["responsavel_id"] for r in
               db.todos(conn, "DELETE FROM vinculo WHERE crianca_id = %s RETURNING responsavel_id", (cid,))}
        _limpar_orfaos(conn, ids)
        conn.execute("DELETE FROM foto WHERE tipo = 'crianca' AND dono_id = %s", (cid,))
        conn.execute("DELETE FROM aceite WHERE crianca_id = %s", (cid,))
        conn.execute("UPDATE visita SET trouxe_nome = NULL, retirou_nome = NULL, trouxe_id = NULL, "
                     "retirou_id = NULL, obs = NULL WHERE crianca_id = %s", (cid,))
        conn.execute("UPDATE crianca SET nome = 'Cadastro apagado', nascimento = NULL, alerta = NULL, nao_pode_buscar = NULL, "
                     "autorizou_foto_em = NULL, autorizou_foto_reg = NULL, apagada_em = now() WHERE id = %s", (cid,))
        mudou_base(conn, g.usuario["academia_id"])
        registrar(conn, "crianca_apagada", cid)
    return jsonify(ok=True)


# ── Fotos ──

def _dono_autorizado(conn, tipo, dono_id):
    ac = g.usuario["academia_id"]
    if tipo == "crianca":
        return db.um(conn, "SELECT autorizou_foto_em IS NOT NULL AS ok FROM crianca "
                           "WHERE id = %s AND academia_id = %s AND apagada_em IS NULL", (dono_id, ac))
    if tipo == "responsavel":
        return db.um(conn, """SELECT bool_or(c.autorizou_foto_em IS NOT NULL) AS ok
              FROM responsavel r JOIN vinculo v ON v.responsavel_id = r.id JOIN crianca c ON c.id = v.crianca_id
             WHERE r.id = %s AND r.academia_id = %s GROUP BY r.id""", (dono_id, ac))
    return None


def tratar_foto(bruto: bytes) -> bytes:
    """Refaz a imagem do zero: garante que é foto mesmo, reduz e joga fora os dados escondidos
    (o celular grava o GPS de onde a foto foi tirada)."""
    try:
        img = Image.open(io.BytesIO(bruto), formats=("JPEG", "PNG", "WEBP"))
        if img.width * img.height > 40_000_000:
            raise Erro("Foto grande demais.")
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Erro:
        raise
    except Exception:
        raise Erro("Não consegui ler esta foto. Tente outra.") from None
    saida = io.BytesIO()
    ImageOps.fit(img, (FOTO_LADO, FOTO_LADO)).save(saida, "JPEG", quality=82)
    return saida.getvalue()


@bp.put("/api/fotos/<tipo>/<int:dono_id>")
@exige(*EQUIPE)
def salvar_foto(tipo, dono_id):
    dados = tratar_foto(request.get_data())
    with db.conexao() as conn:
        dono = _dono_autorizado(conn, tipo, dono_id)
        if not dono:
            raise Erro("Cadastro não encontrado.", 404)
        if not dono["ok"]:
            raise Erro("Marque a autorização do responsável antes de guardar a foto.")
        em = db.um(conn, """INSERT INTO foto (tipo, dono_id, academia_id, dados) VALUES (%s,%s,%s,%s)
              ON CONFLICT (tipo, dono_id) DO UPDATE SET dados = excluded.dados, atualizada_em = now()
              RETURNING atualizada_em""", (tipo, dono_id, g.usuario["academia_id"], dados))["atualizada_em"]
        mudou_base(conn, g.usuario["academia_id"])
        registrar(conn, f"foto_{tipo}", dono_id)
    return jsonify(ok=True, foto=url_foto(tipo, dono_id, em))


@bp.delete("/api/fotos/<tipo>/<int:dono_id>")
@exige(*EQUIPE)
def apagar_foto(tipo, dono_id):
    with db.conexao() as conn:
        conn.execute("DELETE FROM foto WHERE tipo = %s AND dono_id = %s AND academia_id = %s",
                     (tipo, dono_id, g.usuario["academia_id"]))
        mudou_base(conn, g.usuario["academia_id"])
        registrar(conn, f"foto_{tipo}_apagada", dono_id)
    return jsonify(ok=True)


@bp.get("/fotos/<tipo>/<int:dono_id>")
@exige(*EQUIPE)
def ver_foto(tipo, dono_id):
    with db.conexao() as conn:
        f = db.um(conn, "SELECT dados FROM foto WHERE tipo = %s AND dono_id = %s AND academia_id = %s",
                  (tipo, dono_id, g.usuario["academia_id"]))
    if not f:
        raise Erro("Foto não encontrada.", 404)
    r = Response(bytes(f["dados"]), mimetype="image/jpeg")
    # Só na memória do próprio navegador, por pouco tempo; nunca em cache compartilhado.
    r.headers["Cache-Control"] = "private, max-age=3600"
    r.headers["Vary"] = "Cookie"
    return r
