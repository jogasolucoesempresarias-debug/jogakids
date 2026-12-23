"""Configuração lida do ambiente (.env no local, variáveis da stack em produção)."""
import os
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

EM_PRODUCAO = os.getenv("FLASK_ENV", "").lower() == "production"
APP_NOME = os.getenv("APP_NOME", "JOGA Kids")
FUSO_NOME = "America/Sao_Paulo"
FUSO = ZoneInfo(FUSO_NOME)


def secret_key() -> str:
    """Sem chave em produção o app não sobe: com uma chave conhecida, qualquer um forjaria
    o cookie de login de um gestor."""
    chave = os.getenv("SECRET_KEY", "")
    if chave:
        return chave
    if EM_PRODUCAO:
        raise RuntimeError("SECRET_KEY não definida. Em produção ela é obrigatória.")
    print("[AVISO] SECRET_KEY ausente: usando chave de desenvolvimento. NUNCA em produção.")
    return "somente-desenvolvimento"


def conexao() -> dict:
    return {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": os.getenv("DB_PORT", "5432"),
        "dbname": os.getenv("DB_NAME", "joga_kids"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD", ""),
        "connect_timeout": 10,
        # Todo horário sai do banco já no horário de Brasília, em qualquer servidor.
        "options": f"-c timezone={FUSO_NOME}",
    }
