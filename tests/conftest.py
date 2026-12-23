"""Os testes criam e apagam um banco próprio (joga_kids_teste) no Postgres do ambiente."""
import os
import uuid

BANCO = os.environ["DB_NAME"] = os.getenv("BANCO_TESTE", "joga_kids_teste")      # outro nome = rodar partes ao mesmo tempo
os.environ["FLASK_ENV"] = "testing"
os.environ.setdefault("SECRET_KEY", "teste")

import psycopg
import pytest
from werkzeug.security import generate_password_hash

from app import auth, config, criar_app, db, termo
from app.esquema import DDL

SENHA = "senha-de-teste"
_HASH = generate_password_hash(SENHA, "pbkdf2:sha256:1000")     # rápido: aqui não protege nada


def _admin(sql):
    with psycopg.connect(**{**config.conexao(), "dbname": "postgres"}, autocommit=True) as c:
        c.execute(sql)


@pytest.fixture(scope="session")
def app():
    _admin(f"DROP DATABASE IF EXISTS {BANCO} WITH (FORCE)")
    _admin(f"CREATE DATABASE {BANCO}")
    with db.conexao() as c:
        c.execute(DDL)
        c.execute(DDL)      # rodar de novo não pode quebrar
    yield criar_app()
    db.fechar()
    _admin(f"DROP DATABASE IF EXISTS {BANCO} WITH (FORCE)")


@pytest.fixture(autouse=True)
def limpo(app):
    auth._falhas_ip.clear()
    termo._envios.clear()
    with db.conexao() as c:
        c.execute("TRUNCATE academia, usuario, registro, foto RESTART IDENTITY CASCADE")
        for aid, nome in ((1, "Alfa"), (2, "Beta")):
            c.execute("INSERT INTO academia (nome, codigo) VALUES (%s, %s)", (nome, f"cod-{nome}"))
            for papel in ("gestor", "monitor"):
                c.execute("INSERT INTO usuario (academia_id, nome, login, senha_hash, papel, trocar_senha) "
                          "VALUES (%s,%s,%s,%s,%s,false)", (aid, f"{papel} {nome}", f"{papel}{aid}", _HASH, papel))
        c.execute("INSERT INTO usuario (nome, login, senha_hash, papel, trocar_senha) "
                  "VALUES ('Dono', 'dono', %s, 'plataforma', false)", (_HASH,))


@pytest.fixture
def entrar(app):
    def f(login, senha=SENHA):
        c = app.test_client()
        r = c.post("/api/login", json={"login": login, "senha": senha})
        assert r.status_code == 200, r.json
        return c
    return f


@pytest.fixture
def monitor(entrar):
    return entrar("monitor1")


@pytest.fixture
def gestor(entrar):
    return entrar("gestor1")


NASC = "2020-05-05"


def op(cliente, tipo, dados, **k):
    """Um registro feito no aparelho, como a tela manda."""
    if tipo == "crianca":
        dados = {"nascimento": NASC, **dados}
    r = cliente.post("/api/lote", json={"ops": [{"id": str(uuid.uuid4()), "tipo": tipo, "dados": dados, **k}]})
    assert r.status_code == 200, r.json
    return r.json["resultados"][0]


@pytest.fixture
def nova():
    def f(cliente, nome="João Pedro Lima", tel="(28) 99999-0001", resp="Marcos Lima", **mais):
        r = op(cliente, "crianca", {"nome": nome, "responsaveis": [{"nome": resp, "telefone": tel}], **mais})
        assert r["ok"], r
        return r["crianca_id"], r["responsaveis"][0]
    return f
