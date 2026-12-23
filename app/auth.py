"""Login, sessão e permissão.

O usuário é relido do banco a cada chamada: desativar um colaborador, trocar a senha dele ou
suspender a academia vale na hora, sem esperar a sessão vencer.
"""
import functools
import re
import time
from collections import defaultdict
from datetime import timedelta

from flask import Blueprint, g, jsonify, request, session
from psycopg.types.json import Jsonb
from werkzeug.security import check_password_hash, generate_password_hash

from app import db
from app.util import Erro, agora

bp = Blueprint("auth", __name__)

MAX_TENTATIVAS = 5
BLOQUEIO_MIN = 15
MAX_POR_IP = 50
SENHA_MIN = 8
_ISCA = generate_password_hash("senha-que-ninguem-usa")
_falhas_ip = defaultdict(list)


def carregar_usuario():
    g.usuario = None
    uid = session.get("uid")
    if not uid:
        return
    with db.conexao() as conn:
        u = db.um(conn, """
            SELECT u.id, u.nome, u.login, u.papel, u.academia_id, u.trocar_senha, u.versao, u.ativo,
                   a.nome AS academia, a.ativa AS academia_ativa, a.limite_min, a.idade_min_meses, a.horarios, a.capacidade, a.demo,
                   a.termo_ativo, a.modo
              FROM usuario u LEFT JOIN academia a ON a.id = u.academia_id
             WHERE u.id = %s""", (uid,))
    if not u or not u["ativo"] or u["versao"] != session.get("versao"):
        session.clear()
        return
    g.usuario = u


def exige(*papeis, senha_provisoria_ok=False):
    """Rota só para quem está logado com um destes papéis."""
    def fora(f):
        @functools.wraps(f)
        def dentro(*a, **k):
            u = g.usuario
            if not u:
                raise Erro("Sua sessão terminou. Entre de novo.", 401)
            if u["academia_id"] and not u["academia_ativa"]:
                raise Erro("O acesso da academia está suspenso. Fale com o suporte.", 403, suspensa=True)
            if u["trocar_senha"] and not senha_provisoria_ok:
                raise Erro("Crie sua senha para continuar.", 403, trocar_senha=True)
            if u["papel"] not in papeis:
                raise Erro("Seu acesso não permite esta ação.", 403)
            return f(*a, **k)
        return dentro
    return fora


EQUIPE = ("gestor", "monitor")
TODOS = ("gestor", "monitor", "plataforma")


def registrar(conn, acao, alvo_id=None, **detalhe):
    u = getattr(g, "usuario", None) or {}
    conn.execute(
        "INSERT INTO registro (academia_id, usuario_id, acao, alvo_id, detalhe, ip) VALUES (%s,%s,%s,%s,%s,%s)",
        (u.get("academia_id"), u.get("id"), acao, alvo_id, Jsonb(detalhe) if detalhe else None,
         request.remote_addr))


def corpo() -> dict:
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        raise Erro("Pedido inválido.")
    return d


def normalizar_login(v) -> str:
    v = (v if isinstance(v, str) else "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._@+-]{2,79}", v):
        raise Erro("Usuário: use de 3 a 80 letras sem acento, números, ponto ou e-mail, sem espaço.")
    return v


def _ip_excedeu(ip):
    corte = time.time() - BLOQUEIO_MIN * 60
    _falhas_ip[ip] = [t for t in _falhas_ip[ip] if t > corte]
    if not _falhas_ip[ip]:
        del _falhas_ip[ip]
        return False
    return len(_falhas_ip[ip]) >= MAX_POR_IP


def _msg_bloqueio(segundos):
    m = max(1, round(segundos / 60))
    return f"Muitas tentativas. Tente de novo em {m} minuto{'s' if m > 1 else ''}."


@bp.post("/api/login")
def login():
    d = corpo()
    usuario = str(d.get("login") or "").strip().lower()[:80]
    senha = str(d.get("senha") or "")[:200]
    if not usuario or not senha:
        raise Erro("Preencha usuário e senha.")
    ip = request.remote_addr or "?"
    if _ip_excedeu(ip):
        raise Erro(_msg_bloqueio(BLOQUEIO_MIN * 60), 429)

    erro = None
    with db.conexao() as conn:
        # FOR UPDATE: tentativas simultâneas contam uma a uma.
        u = db.um(conn, "SELECT * FROM usuario WHERE login = %s FOR UPDATE", (usuario,))
        if not u:
            check_password_hash(_ISCA, senha)   # mesmo tempo de resposta de um usuário que existe
            erro = Erro("Usuário ou senha incorretos.", 401)
        elif u["bloqueado_ate"] and u["bloqueado_ate"] > agora():
            raise Erro(_msg_bloqueio((u["bloqueado_ate"] - agora()).total_seconds()), 429)
        elif not check_password_hash(u["senha_hash"], senha):
            n = u["tentativas"] + 1
            if n >= MAX_TENTATIVAS:
                minutos = BLOQUEIO_MIN * 4 ** min(u["bloqueios"], 2)     # 15 min, 1 h, 4 h
                conn.execute("UPDATE usuario SET tentativas = 0, bloqueios = bloqueios + 1, bloqueado_ate = %s "
                             "WHERE id = %s", (agora() + timedelta(minutes=minutos), u["id"]))
                erro = Erro(_msg_bloqueio(minutos * 60), 429)
            else:
                conn.execute("UPDATE usuario SET tentativas = %s WHERE id = %s", (n, u["id"]))
                erro = Erro("Usuário ou senha incorretos.", 401)
        elif not u["ativo"]:
            raise Erro("Este usuário está desativado. Fale com o gestor da academia.", 403)
        else:
            conn.execute("UPDATE usuario SET tentativas = 0, bloqueios = 0, bloqueado_ate = NULL, "
                         "ultimo_acesso = now() WHERE id = %s", (u["id"],))
    if erro:      # fora do bloco: o contador de tentativas precisa ficar gravado
        _falhas_ip[ip].append(time.time())
        raise erro
    _falhas_ip.pop(ip, None)
    session.clear()
    session.permanent = True
    session["uid"], session["versao"] = u["id"], u["versao"]
    return jsonify(ok=True)


@bp.post("/api/sair")
def sair():
    session.clear()
    return jsonify(ok=True)


@bp.get("/api/eu")
@exige(*TODOS, senha_provisoria_ok=True)
def eu():
    u = g.usuario
    return jsonify(ok=True, id=u["id"], nome=u["nome"], login=u["login"], papel=u["papel"],
                   trocar_senha=u["trocar_senha"], academia=u["academia"], academia_id=u["academia_id"],
                   termo_ativo=bool(u["termo_ativo"]), modo=u["modo"], demo=bool(u["demo"]),
                   limite_min=u["limite_min"], idade_min_meses=u["idade_min_meses"], horarios=u["horarios"], capacidade=u["capacidade"])


@bp.post("/api/senha")
@exige(*TODOS, senha_provisoria_ok=True)
def trocar_senha():
    d, u = corpo(), g.usuario
    nova = d.get("nova") if isinstance(d.get("nova"), str) else ""
    if not SENHA_MIN <= len(nova) <= 200:
        raise Erro(f"A senha precisa ter pelo menos {SENHA_MIN} letras ou números.")
    with db.conexao() as conn:
        atual = db.um(conn, "SELECT senha_hash FROM usuario WHERE id = %s", (u["id"],))["senha_hash"]
        if not u["trocar_senha"] and not check_password_hash(atual, str(d.get("atual") or "")):
            raise Erro("A senha atual não confere.")
        if check_password_hash(atual, nova):
            raise Erro("Escolha uma senha diferente da atual.")
        v = db.um(conn, "UPDATE usuario SET senha_hash = %s, trocar_senha = false, versao = versao + 1 "
                        "WHERE id = %s RETURNING versao", (generate_password_hash(nova), u["id"]))["versao"]
        registrar(conn, "senha_trocada", u["id"])
    session["versao"] = v       # os outros aparelhos deste usuário saem; este continua
    return jsonify(ok=True)
