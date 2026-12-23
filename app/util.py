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


DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")


def horarios(v):
    """Sete dias, de segunda a domingo, cada um com até dois turnos [abre, fecha]. Nenhum dia aberto = não informado."""
    if not v:
        return None
    if not isinstance(v, list) or len(v) != 7 or not all(isinstance(d, list) and len(d) <= 2 for d in v):
        raise Erro("Horário de funcionamento inválido.")
    for nome, turnos in zip(DIAS, v):
        fim = ""
        for t in turnos:
            if not isinstance(t, list) or len(t) != 2 or not all(isinstance(h, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", h) for h in t):
                raise Erro(f"Horário de {nome}: informe a hora de abrir e a de fechar.")
            if t[0] >= t[1]:
                raise Erro(f"Horário de {nome}: a hora de fechar precisa ser depois da de abrir.")
            if t[0] <= fim:
                raise Erro(f"Horário de {nome}: o segundo turno precisa começar depois do primeiro.")
            fim = t[1]
    return v if any(v) else None


def frase_horarios(v) -> str:
    """'segunda a sexta, das 7h às 11h e das 17h às 21h; sábado, das 8h às 12h': dias seguidos e iguais vão juntos."""
    grupos = []
    for i, turnos in enumerate(v or []):
        if turnos and grupos and grupos[-1][1] == i - 1 and grupos[-1][2] == turnos:
            grupos[-1][1] = i
        elif turnos:
            grupos.append([i, i, turnos])
    h = lambda x: f"{int(x[:2])}h{x[3:] if x[3:] != '00' else ''}"
    dias = lambda a, b: DIAS[a] if a == b else f"{DIAS[a]} {'e' if b == a + 1 else 'a'} {DIAS[b]}"
    return "; ".join(f"{dias(a, b)}, " + " e ".join(f"das {h(x)} às {h(y)}" for x, y in t) for a, b, t in grupos)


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
