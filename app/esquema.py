"""Estrutura do banco. O app aplica ao subir (server.py) e o init_db.py também; repetir não muda nada.

Coluna nova em tabela que já existe: ALTER TABLE ... ADD COLUMN IF NOT EXISTS, logo depois da tabela.

Uma instalação atende várias academias. Toda tabela tem `academia_id`, e a ligação entre criança,
responsável e visita usa chave COMPOSTA (academia_id, id): mesmo com um erro no código, o banco
recusa ligar a criança de uma academia ao responsável de outra.
"""

DDL = """
CREATE TABLE IF NOT EXISTS academia (
    id           SERIAL PRIMARY KEY,
    nome         TEXT NOT NULL,
    ativa        BOOLEAN NOT NULL DEFAULT true,
    demo         BOOLEAN NOT NULL DEFAULT false,
    limite_min   INTEGER DEFAULT 120 CHECK (limite_min IS NULL OR limite_min BETWEEN 10 AND 720),
    idade_min_meses INTEGER CHECK (idade_min_meses IS NULL OR idade_min_meses BETWEEN 1 AND 180),
    capacidade   INTEGER CHECK (capacidade IS NULL OR capacidade BETWEEN 1 AND 500),
    -- simples: só balcão, sem termo. hibrido: QR code completo com termo, balcão simples.
    -- completo: o balcão também pede CPF e termo (avisa o que falta, mas nunca impede a entrada).
    modo         TEXT NOT NULL DEFAULT 'simples' CHECK (modo IN ('simples', 'hibrido', 'completo')),
    termo_ativo  BOOLEAN GENERATED ALWAYS AS (modo <> 'simples') STORED,
    termo_texto  TEXT,
    codigo       TEXT NOT NULL UNIQUE,
    -- Sobe a cada mudança de cadastro: é como o aparelho sabe que precisa baixar a lista de novo.
    versao_base  INTEGER NOT NULL DEFAULT 1,
    criado_em    TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Segunda a domingo, cada dia com até dois turnos: [[["07:00","11:00"],["17:00","21:00"]], ..., []]. Vazio = não informado.
ALTER TABLE academia ADD COLUMN IF NOT EXISTS horarios JSONB;

CREATE TABLE IF NOT EXISTS usuario (
    id             SERIAL PRIMARY KEY,
    academia_id    INTEGER REFERENCES academia(id),
    nome           TEXT NOT NULL,
    login          TEXT NOT NULL UNIQUE,
    senha_hash     TEXT NOT NULL,
    papel          TEXT NOT NULL CHECK (papel IN ('plataforma', 'gestor', 'monitor')),
    ativo          BOOLEAN NOT NULL DEFAULT true,
    trocar_senha   BOOLEAN NOT NULL DEFAULT true,
    versao         INTEGER NOT NULL DEFAULT 1,
    tentativas     INTEGER NOT NULL DEFAULT 0,
    bloqueios      INTEGER NOT NULL DEFAULT 0,
    bloqueado_ate  TIMESTAMPTZ,
    ultimo_acesso  TIMESTAMPTZ,
    criado_em      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK ((papel = 'plataforma') = (academia_id IS NULL))
);

CREATE TABLE IF NOT EXISTS responsavel (
    id           SERIAL PRIMARY KEY,
    academia_id  INTEGER NOT NULL REFERENCES academia(id),
    nome         TEXT NOT NULL,
    telefone     TEXT NOT NULL,
    cpf          TEXT CHECK (cpf ~ '^[0-9]{11}$'),      -- opcional no balcão, obrigatório pelo QR code
    criado_em    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (academia_id, id)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_responsavel_cpf ON responsavel (academia_id, cpf) WHERE cpf IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_responsavel_tel ON responsavel (academia_id, telefone);

CREATE TABLE IF NOT EXISTS crianca (
    id                  SERIAL PRIMARY KEY,
    academia_id         INTEGER NOT NULL REFERENCES academia(id),
    nome                TEXT NOT NULL,
    nascimento          DATE,
    alerta              TEXT,
    nao_pode_buscar     TEXT,       -- quem a família avisou que não pode levar; aparece em vermelho na saída
    autorizou_foto_em   TIMESTAMPTZ,
    autorizou_foto_reg  INTEGER REFERENCES usuario(id),
    origem              TEXT NOT NULL DEFAULT 'balcao' CHECK (origem IN ('balcao', 'qr')),
    -- Vazio = veio pelo QR code e a equipe ainda não viu a pessoa. A primeira entrada confere.
    conferido_em        TIMESTAMPTZ,
    apagada_em          TIMESTAMPTZ,
    criado_em           TIMESTAMPTZ NOT NULL DEFAULT now(),
    criado_por          INTEGER REFERENCES usuario(id),
    UNIQUE (academia_id, id)
);
CREATE INDEX IF NOT EXISTS ix_crianca_nome ON crianca (academia_id, nome) WHERE apagada_em IS NULL;

CREATE TABLE IF NOT EXISTS vinculo (
    academia_id     INTEGER NOT NULL,
    crianca_id      INTEGER NOT NULL,
    responsavel_id  INTEGER NOT NULL,
    parentesco      TEXT,
    ordem           SMALLINT NOT NULL DEFAULT 0,
    -- Entrou pelo QR code numa criança que já tinha cadastro, e a equipe ainda não viu a pessoa com ela.
    novo            BOOLEAN NOT NULL DEFAULT false,
    PRIMARY KEY (crianca_id, responsavel_id),
    FOREIGN KEY (academia_id, crianca_id) REFERENCES crianca (academia_id, id) ON DELETE CASCADE,
    FOREIGN KEY (academia_id, responsavel_id) REFERENCES responsavel (academia_id, id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_vinculo_resp ON vinculo (responsavel_id);

-- A foto fica no banco de propósito: entra sozinha no backup diário (pg_dump) e só sai por rota
-- com login. O arquivo é reduzido a 480 px, cerca de 40 KB.
CREATE TABLE IF NOT EXISTS foto (
    tipo           TEXT NOT NULL CHECK (tipo IN ('crianca', 'responsavel')),
    dono_id        INTEGER NOT NULL,
    academia_id    INTEGER NOT NULL REFERENCES academia(id),
    dados          BYTEA NOT NULL,
    atualizada_em  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tipo, dono_id)
);

-- O nome de quem trouxe/retirou é copiado para a visita: se o cadastro mudar depois, o histórico
-- continua dizendo quem foi naquele dia.
CREATE TABLE IF NOT EXISTS visita (
    id                 SERIAL PRIMARY KEY,
    academia_id        INTEGER NOT NULL,
    crianca_id         INTEGER NOT NULL,
    entrada_em         TIMESTAMPTZ NOT NULL,
    entrada_por        INTEGER REFERENCES usuario(id),
    trouxe_id          INTEGER REFERENCES responsavel(id) ON DELETE SET NULL,
    trouxe_nome        TEXT,
    saida_em           TIMESTAMPTZ,
    saida_por          INTEGER REFERENCES usuario(id),
    retirou_id         INTEGER REFERENCES responsavel(id) ON DELETE SET NULL,
    retirou_nome       TEXT,
    retirou_autorizado BOOLEAN,
    obs                TEXT,
    corrigida_em       TIMESTAMPTZ,
    cancelada_em       TIMESTAMPTZ,
    cancelada_por      INTEGER REFERENCES usuario(id),
    FOREIGN KEY (academia_id, crianca_id) REFERENCES crianca (academia_id, id),
    CHECK (saida_em IS NULL OR saida_em >= entrada_em)
);
-- A mesma criança não entra duas vezes, nem com dois aparelhos apertando juntos.
CREATE UNIQUE INDEX IF NOT EXISTS ux_visita_aberta ON visita (crianca_id)
    WHERE saida_em IS NULL AND cancelada_em IS NULL;
CREATE INDEX IF NOT EXISTS ix_visita_periodo ON visita (academia_id, entrada_em);
CREATE INDEX IF NOT EXISTS ix_visita_crianca ON visita (crianca_id, entrada_em DESC);

-- Aceite do termo. Guarda o TEXTO que a pessoa leu: se a academia mudar o termo, a prova não muda.
CREATE TABLE IF NOT EXISTS aceite (
    id           SERIAL PRIMARY KEY,
    academia_id  INTEGER NOT NULL,
    crianca_id   INTEGER NOT NULL,
    nome         TEXT NOT NULL,
    telefone     TEXT NOT NULL,
    cpf          TEXT,
    parentesco   TEXT,
    texto        TEXT NOT NULL,
    origem       TEXT NOT NULL CHECK (origem IN ('qr', 'link')),
    ip           TEXT,
    navegador    TEXT,
    em           TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (academia_id, crianca_id) REFERENCES crianca (academia_id, id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_aceite ON aceite (crianca_id, em DESC);

-- Cada registro feito no aparelho tem um código único. Se a internet cair depois de o servidor gravar
-- e antes de ele responder, o aparelho manda de novo e o servidor devolve o mesmo resultado, sem repetir.
CREATE TABLE IF NOT EXISTS operacao (
    id           UUID PRIMARY KEY,
    academia_id  INTEGER NOT NULL REFERENCES academia(id),
    usuario_id   INTEGER,
    tipo         TEXT NOT NULL,
    resultado    JSONB,
    em           TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Quem fez o quê. Guarda só códigos, nunca nome de criança, para que apagar um cadastro apague mesmo.
CREATE TABLE IF NOT EXISTS registro (
    id           BIGSERIAL PRIMARY KEY,
    academia_id  INTEGER,
    usuario_id   INTEGER,
    acao         TEXT NOT NULL,
    alvo_id      INTEGER,
    detalhe      JSONB,
    ip           TEXT,
    em           TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_registro ON registro (academia_id, em DESC);
"""


def aplicar(conn):
    """Não espera mais de 10 s por uma tabela ocupada: melhor falhar e tentar de novo do que travar todo mundo."""
    conn.execute("SET LOCAL lock_timeout = '10s'")
    conn.execute(DDL)
