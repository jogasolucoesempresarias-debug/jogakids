"""Equipe e ajustes da academia (gestor) e as academias contratantes (plataforma)."""
from flask import Blueprint, g, jsonify
from psycopg import errors
from psycopg.types.json import Jsonb
from werkzeug.security import generate_password_hash

from app import db
from app.auth import corpo, exige, normalizar_login, registrar
from app.util import Erro, codigo_qr, horarios, inteiro, modo_academia, senha_provisoria, texto

bp = Blueprint("gestao", __name__)


def criar_usuario(conn, academia_id, nome, login, papel):
    """Cria com senha provisória, devolvida uma única vez para ser entregue à pessoa."""
    senha = senha_provisoria()
    try:
        with conn.transaction():
            uid = db.um(conn, "INSERT INTO usuario (academia_id, nome, login, senha_hash, papel) "
                              "VALUES (%s,%s,%s,%s,%s) RETURNING id",
                        (academia_id, nome, login, generate_password_hash(senha), papel))["id"]
    except errors.UniqueViolation:
        raise Erro(f"O usuário “{login}” já existe. Tente com o sobrenome ou o e-mail.", 409) from None
    return uid, senha


def _papel(v):
    if v not in ("gestor", "monitor"):
        raise Erro("Escolha o tipo de acesso.")
    return v


def _limites(d):
    """Tempo máximo, idade mínima e horário. Os dois primeiros alertam a equipe, nunca impedem a entrada; os três vão ao termo."""
    h = horarios(d.get("horarios"))
    return (inteiro(d.get("limite_min"), "Tempo máximo (minutos)", False, 10, 720),
            inteiro(d.get("idade_min_meses"), "Idade mínima", False, 1, 180), h and Jsonb(h))


# ── Equipe ──

@bp.get("/api/equipe")
@exige("gestor")
def equipe():
    with db.conexao() as conn:
        linhas = db.todos(conn, "SELECT id, nome, login, papel, ativo, trocar_senha, ultimo_acesso FROM usuario "
                                "WHERE academia_id = %s ORDER BY ativo DESC, nome", (g.usuario["academia_id"],))
    return jsonify(ok=True, equipe=[{**u, "ultimo_acesso": u["ultimo_acesso"].isoformat()
                                     if u["ultimo_acesso"] else None} for u in linhas])


@bp.post("/api/equipe")
@exige("gestor")
def novo_colaborador():
    d = corpo()
    with db.conexao() as conn:
        login = normalizar_login(d.get("login"))
        uid, senha = criar_usuario(conn, g.usuario["academia_id"], texto(d.get("nome"), "o nome"), login,
                                   _papel(d.get("papel")))
        registrar(conn, "colaborador_criado", uid)
    return jsonify(ok=True, id=uid, login=login, senha=senha), 201


@bp.put("/api/equipe/<int:uid>")
@exige("gestor")
def editar_colaborador(uid):
    d = corpo()
    ativo = d.get("ativo") is True
    papel = _papel(d.get("papel"))
    if uid == g.usuario["id"] and (not ativo or papel != "gestor"):
        raise Erro("Você não pode tirar o seu próprio acesso de gestor.")
    with db.conexao() as conn:
        ok = db.um(conn, """UPDATE usuario SET nome = %s, papel = %s, ativo = %s,
                              versao = versao + CASE WHEN ativo AND NOT %s THEN 1 ELSE 0 END
                             WHERE id = %s AND academia_id = %s RETURNING id""",
                   (texto(d.get("nome"), "o nome"), papel, ativo, ativo, uid, g.usuario["academia_id"]))
        if not ok:
            raise Erro("Colaborador não encontrado.", 404)
        registrar(conn, "colaborador_editado", uid, papel=papel, ativo=ativo)
    return jsonify(ok=True)


def _nova_senha(conn, uid, academia_id):
    senha = senha_provisoria()
    u = db.um(conn, """UPDATE usuario SET senha_hash = %s, trocar_senha = true, versao = versao + 1, tentativas = 0,
                         bloqueios = 0, bloqueado_ate = NULL WHERE id = %s AND academia_id = %s RETURNING login""",
              (generate_password_hash(senha), uid, academia_id))
    if not u:
        raise Erro("Usuário não encontrado.", 404)
    registrar(conn, "senha_redefinida", uid)
    return jsonify(ok=True, login=u["login"], senha=senha)


@bp.post("/api/equipe/<int:uid>/senha")
@exige("gestor")
def redefinir_senha(uid):
    if uid == g.usuario["id"]:
        raise Erro("Para a sua própria senha, use “Trocar minha senha”.")
    with db.conexao() as conn:
        return _nova_senha(conn, uid, g.usuario["academia_id"])


@bp.put("/api/academia")
@exige("gestor")
def ajustar_academia():
    d = corpo()
    with db.conexao() as conn:
        conn.execute("UPDATE academia SET nome = %s, limite_min = %s, idade_min_meses = %s, horarios = %s, capacidade = %s WHERE id = %s",
                     (texto(d.get("nome"), "o nome da academia"), *_limites(d),
                      inteiro(d.get("capacidade"), "Capacidade", False, 1, 500), g.usuario["academia_id"]))
        registrar(conn, "academia_ajustada")
    return jsonify(ok=True)


# ── Plataforma: cria e suspende academias. Vê só contagens, nunca dado de criança. ──

@bp.get("/api/plataforma/academias")
@exige("plataforma")
def academias():
    with db.conexao() as conn:
        linhas = db.todos(conn, """
            SELECT a.id, a.nome, a.ativa, a.demo, a.modo, a.criado_em,
                   (SELECT count(*) FROM crianca c WHERE c.academia_id = a.id AND c.apagada_em IS NULL) AS criancas,
                   (SELECT count(*) FROM visita v WHERE v.academia_id = a.id AND v.cancelada_em IS NULL
                       AND v.entrada_em >= now() - interval '30 days') AS visitas_30d,
                   (SELECT max(v.entrada_em) FROM visita v WHERE v.academia_id = a.id) AS ultima
              FROM academia a ORDER BY a.ativa DESC, a.nome""")
        gestores = db.todos(conn, "SELECT id, academia_id, nome, login, ativo FROM usuario "
                                  "WHERE papel = 'gestor' ORDER BY nome")
    for a in linhas:
        a["criado_em"] = a["criado_em"].isoformat()
        a["ultima"] = a["ultima"].isoformat() if a["ultima"] else None
        a["gestores"] = [u for u in gestores if u["academia_id"] == a["id"]]
    return jsonify(ok=True, academias=linhas)


@bp.post("/api/plataforma/academias")
@exige("plataforma")
def nova_academia():
    d = corpo()
    login = normalizar_login(d.get("login"))
    with db.conexao() as conn:
        aid = db.um(conn, "INSERT INTO academia (nome, codigo, modo, limite_min, idade_min_meses, horarios) "
                          "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                    (texto(d.get("nome"), "o nome da academia"), codigo_qr(), modo_academia(d.get("modo") or "simples"), *_limites(d)))["id"]
        _, senha = criar_usuario(conn, aid, texto(d.get("gestor"), "o nome do gestor"), login, "gestor")
        registrar(conn, "academia_criada", aid)
    return jsonify(ok=True, id=aid, login=login, senha=senha), 201


@bp.put("/api/plataforma/academias/<int:aid>")
@exige("plataforma")
def situacao_academia(aid):
    ativa = corpo().get("ativa") is True
    with db.conexao() as conn:
        if not db.um(conn, "UPDATE academia SET ativa = %s WHERE id = %s RETURNING id", (ativa, aid)):
            raise Erro("Academia não encontrada.", 404)
        registrar(conn, "academia_reativada" if ativa else "academia_suspensa", aid)
    return jsonify(ok=True)


@bp.post("/api/plataforma/academias/<int:aid>/gestores/<int:uid>/senha")
@exige("plataforma")
def senha_gestor(aid, uid):
    with db.conexao() as conn:
        if not db.um(conn, "SELECT 1 AS x FROM usuario WHERE id = %s AND academia_id = %s AND papel = 'gestor'",
                     (uid, aid)):
            raise Erro("Gestor não encontrado.", 404)
        return _nova_senha(conn, uid, aid)
