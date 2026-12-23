"""Pool de conexões (psycopg 3), com a conexão testada antes de ser emprestada.

O `check` evita o erro clássico de sistema parado: o Postgres fecha a conexão ociosa, o pool não
fica sabendo e o primeiro clique da manhã daria tela de erro.
"""
from contextlib import contextmanager

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app import config

_pool = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            kwargs={**config.conexao(), "row_factory": dict_row},
            min_size=1, max_size=8, timeout=15,
            check=ConnectionPool.check_connection, open=True,
        )
    return _pool


def fechar():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def conexao():
    """Uma transação por bloco: dá certo, grava tudo; dá erro, não grava nada."""
    with pool().connection() as conn:
        yield conn


def todos(conn, sql, params=()):
    return conn.execute(sql, params).fetchall()


def um(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()
