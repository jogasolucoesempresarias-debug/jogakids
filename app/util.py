"""Validações e formatos usados em todas as rotas."""
import re
import secrets
import unicodedata
from datetime import date, datetime

from app.config import FUSO


class Erro(Exception):
    """Erro para mostrar ao usuário. Vira JSON {ok: false, erro: ...}."""

    def __init__(self, mensagem, status=400, **extra):
        super().__init__(mensagem)
        self.mensagem, self.status, self.extra = mensagem, status, extra


def agora() -> datetime:
    return datetime.now(FUSO)


def texto(v, rotulo, maximo=120, obrigatorio=True, minimo=2):
    if v is not None and not isinstance(v, str):
        raise Erro(f"{rotulo}: valor inválido.")
    v = re.sub(r"\s+", " ", (v or "").replace("\x00", "")).strip()
    if not v:
        if obrigatorio:
            raise Erro(f"Preencha {rotulo}.")
        return None
    if len(v) < minimo:
        raise Erro(f"Preencha {rotulo} por completo.")
    if len(v) > maximo:
        raise Erro(f"{rotulo}: no máximo {maximo} letras.")
    return v


def inteiro(v, rotulo, obrigatorio=True, minimo=1, maximo=2_147_483_647):
    if v is None or v == "":
        if obrigatorio:
            raise Erro(f"Informe {rotulo}.")
        return None
    try:
        if isinstance(v, (bool, float)):
            raise ValueError
        n = int(v)
    except (TypeError, ValueError):
        raise Erro(f"{rotulo}: número inválido.") from None
    if not minimo <= n <= maximo:
        raise Erro(f"{rotulo}: use um número de {minimo} a {maximo}.")
    return n


def telefone(v) -> str:
    """Guarda só DDD + número. Aceita com máscara, espaços e +55."""
    d = re.sub(r"\D", "", v if isinstance(v, str) else "")
    if len(d) in (12, 13) and d.startswith("55"):
        d = d[2:]
    if len(d) not in (10, 11) or d[0] == "0":
        raise Erro("Telefone inválido. Use DDD + número, por exemplo (28) 99999-0000.")
    return d


def cpf(v, obrigatorio=False):
    """Guarda só os 11 números. Confere os dois dígitos do fim, que pegam erro de digitação."""
    d = re.sub(r"\D", "", v if isinstance(v, str) else "")
    if not d and not v:
        if obrigatorio:
            raise Erro("Informe o CPF.")
        return None
    conta = lambda n: sum(int(x) * (n + 1 - i) for i, x in enumerate(d[:n])) * 10 % 11 % 10
    if len(d) != 11 or len(set(d)) == 1 or conta(9) != int(d[9]) or conta(10) != int(d[10]):
        raise Erro("CPF inválido. Confira os números.")
    return d


def cpf_oculto(c):
    return f"***.{c[3:6]}.{c[6:9]}-**" if c else None


def mesmo_nome(a, b) -> bool:
    return sem_acento(a).split() == sem_acento(b).split()


def data(v, rotulo, obrigatorio=False):
    if not v:
        if obrigatorio:
            raise Erro(f"Informe {rotulo}.")
        return None
    try:
        return date.fromisoformat(v)
    except (TypeError, ValueError):
        raise Erro(f"{rotulo}: data inválida.") from None


def momento(v, rotulo):
    """Horário digitado na tela ('2026-12-23T18:05'), sempre no horário de Brasília."""
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(v)
    except (TypeError, ValueError):
        raise Erro(f"{rotulo}: horário inválido.") from None
    return dt.replace(tzinfo=FUSO) if dt.tzinfo is None else dt.astimezone(FUSO)


def sem_acento(s) -> str:
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def modo_academia(v) -> str:
    if v not in ("simples", "hibrido", "completo"):
        raise Erro("Escolha como a academia vai fazer os cadastros.")
    return v


def codigo_qr() -> str:
    return secrets.token_urlsafe(9)


def senha_provisoria() -> str:
    """Fácil de ditar no balcão: sem 0/O, 1/l/i."""
    letras = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(letras) for _ in range(4)) for _ in range(2))
