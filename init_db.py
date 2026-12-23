"""Cria o banco (se faltar), as tabelas e o seu acesso. Pode rodar de novo sem estragar nada.
    python -X utf8 init_db.py"""
import os
import sys

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from werkzeug.security import generate_password_hash

from app import config
from app.auth import normalizar_login
from app.esquema import DDL
from app.util import Erro, senha_provisoria


def criar_banco():
    c = config.conexao()
    try:
        psycopg.connect(**c).close()
    except psycopg.OperationalError as e:
        if "does not exist" not in str(e) and "não existe" not in str(e):
            sys.exit(f"[ERRO] Não conectei no Postgres: {e}")
        with psycopg.connect(**{**c, "dbname": "postgres"}, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(c["dbname"])))
        print(f"[OK] Banco {c['dbname']} criado.")


def main():
    criar_banco()
    with psycopg.connect(**config.conexao(), row_factory=dict_row) as conn:
        conn.execute("SET lock_timeout = '10s'")
        conn.execute(DDL)
        print("[OK] Tabelas prontas.")
        if conn.execute("SELECT 1 FROM usuario WHERE papel = 'plataforma'").fetchone():
            return
        try:
            login = normalizar_login(os.getenv("ADMIN_LOGIN", ""))
        except Erro:
            sys.exit("[FALTA] Defina ADMIN_LOGIN no .env (seu usuário) e rode de novo.")
        senha = os.getenv("ADMIN_SENHA") or senha_provisoria()
        conn.execute("INSERT INTO usuario (nome, login, senha_hash, papel) VALUES ('Administrador', %s, %s, 'plataforma')",
                     (login, generate_password_hash(senha)))
    print(f"[OK] Seu acesso: {login}")
    if not os.getenv("ADMIN_SENHA"):
        print(f"     Senha provisória (aparece só agora): {senha}")


if __name__ == "__main__":
    main()
