"""Recebe os registros feitos nos aparelhos: cadastro novo, pessoa nova, entrada, saída e cancelamento.

Todo registro passa por aqui, com ou sem internet, para existir um caminho só. O aparelho grava o
registro nele mesmo e manda para cá; se a internet cair, manda depois, com `offline: true`.

A diferença entre os dois modos:
- na hora, um registro que não faz sentido é RECUSADO, e a pessoa vê o motivo na tela;
- offline, o fato já aconteceu (a criança entrou, a criança saiu). Se dois aparelhos registraram a mesma
  visita, os registros são JUNTADOS em uma visita só, em vez de um deles ser perdido.
"""
import uuid
from datetime import timedelta

import psycopg
from flask import Blueprint, current_app, g, jsonify
from psycopg.types.json import Jsonb
from psycopg_pool import PoolTimeout

from app import cadastro, db
from app.auth import EQUIPE, corpo, exige, registrar
from app.util import Erro, agora, inteiro, momento, texto
from app.visitas import sem_choque

bp = Blueprint("lote", __name__)
MAX_OPS = 50


@bp.post("/api/lote")
@exige(*EQUIPE)
def receber():
    ops = corpo().get("ops")
    if not isinstance(ops, list) or not 1 <= len(ops) <= MAX_OPS or not all(isinstance(o, dict) for o in ops):
        raise Erro("Pedido inválido.")
    saida = []
    for op in ops:
        r = {"id": op.get("id")}
        try:
            with db.conexao() as conn:      # uma transação por registro: um com problema não segura os outros
                r.update(ok=True, **_executar(conn, op))
        except Erro as e:
            r.update(ok=False, erro=e.mensagem, status=e.status)
        except psycopg.errors.UniqueViolation as e:
            r.update(ok=False, status=409, erro="Este CPF já está em outro cadastro." if "cpf" in (e.diag.constraint_name or "")
                     else "Esta criança já está na área kids.")
        except (psycopg.OperationalError, PoolTimeout):
            raise                           # banco fora do ar: o aparelho guarda tudo e tenta depois
        except Exception:
            current_app.logger.exception("Falha no registro %s", op.get("tipo"))
            r.update(ok=False, erro="Algo deu errado neste registro.", status=500)
        saida.append(r)
    return jsonify(ok=True, resultados=saida)


def _executar(conn, op):
    ac = g.usuario["academia_id"]
    fazer = {"crianca": _crianca, "vincular": _vincular, "entrada": _entrada, "saida": _saida, "cancelar": _cancelar}.get(op.get("tipo"))
    d = op.get("dados")
    try:
        oid = uuid.UUID(op["id"])
    except (KeyError, ValueError, TypeError, AttributeError):
        raise Erro("Registro sem código.") from None
    if not fazer or not isinstance(d, dict):
        raise Erro("Registro inválido.")
    # Quem fez pode não ser quem está enviando: outro colaborador entrou no aparelho antes de subir.
    autor = db.um(conn, "SELECT id FROM usuario WHERE id = %s AND academia_id = %s",
                  (inteiro(op.get("por"), "quem registrou", obrigatorio=False), ac))
    autor = autor["id"] if autor else g.usuario["id"]
    if not db.um(conn, "INSERT INTO operacao (id, academia_id, usuario_id, tipo) VALUES (%s,%s,%s,%s) "
                       "ON CONFLICT DO NOTHING RETURNING id", (oid, ac, autor, op["tipo"])):
        r = db.um(conn, "SELECT resultado FROM operacao WHERE id = %s AND academia_id = %s", (oid, ac))
        if not r:
            raise Erro("Registro inválido.")
        return r["resultado"]
    r = fazer(conn, d, autor, _quando(op), op.get("offline") is True)
    conn.execute("UPDATE operacao SET resultado = %s WHERE id = %s", (Jsonb(r), oid))
    return r


def _quando(op):
    em, ag = momento(op.get("em"), "Horário"), agora()
    if not em:
        return ag
    if em > ag:
        if op.get("informado") and em > ag + timedelta(minutes=1):
            raise Erro("O horário está no futuro.")
        return ag                           # relógio do aparelho adiantado
    atraso = timedelta(days=7) if op.get("offline") is True else timedelta(hours=24)
    if op.get("tipo") == "entrada" and em < ag - atraso:
        raise Erro("A entrada pode ser lançada com até 24 horas de atraso." if atraso.days == 1 else
                   "Este registro tem mais de 7 dias e não foi aceito.")
    return em


def _resolver(conn, v, campo, rotulo):
    """Aceita o código do banco (123) ou de um registro ainda no aparelho ('op:<código>' ou 'op:<código>:1')."""
    if not (isinstance(v, str) and v.startswith("op:")):
        return inteiro(v, rotulo)
    try:
        _, oid, *i = v.split(":")
        r = db.um(conn, "SELECT resultado FROM operacao WHERE id = %s AND academia_id = %s",
                  (uuid.UUID(oid), g.usuario["academia_id"]))
        return r["resultado"]["responsaveis"][int(i[0])] if i else r["resultado"][campo]
    except (ValueError, KeyError, IndexError, TypeError):
        raise Erro("O registro de que este depende não foi aceito.", 409) from None


def _responsavel(conn, crianca_id, resp_id):
    return db.um(conn, "SELECT r.id, r.nome FROM vinculo v JOIN responsavel r ON r.id = v.responsavel_id "
                       "WHERE v.crianca_id = %s AND r.id = %s", (crianca_id, resp_id))


def _visita(conn, d):
    v = db.um(conn, "SELECT * FROM visita WHERE id = %s AND academia_id = %s FOR UPDATE",
              (_resolver(conn, d.get("visita_id"), "visita_id", "a visita"), g.usuario["academia_id"]))
    if not v:
        raise Erro("Visita não encontrada.", 404)
    return v


def _crianca(conn, d, autor, em, offline):
    for r in d.get("responsaveis") if isinstance(d.get("responsaveis"), list) else []:
        if isinstance(r, dict) and r.get("id"):      # irmão: o responsável pode ter sido cadastrado na mesma fila
            r["id"] = _resolver(conn, r["id"], "", "o responsável")
    cid, ids = cadastro.criar(conn, d, g.usuario["academia_id"], autor, em)
    registrar(conn, "crianca_cadastrada", cid)
    return {"crianca_id": cid, "responsaveis": ids}


def _vincular(conn, d, autor, em, offline):
    """"Outra pessoa trouxe": entra no cadastro da criança (e dos irmãos que vieram junto)."""
    cs, r = d.get("criancas"), d.get("responsavel")
    if not isinstance(cs, list) or not 1 <= len(cs) <= 10 or not isinstance(r, dict):
        raise Erro("Pedido inválido.")
    cs = sorted({_resolver(conn, c, "crianca_id", "a criança") for c in cs})
    rid = cadastro.incluir_pessoa(conn, g.usuario["academia_id"], cs, {**r, "id": None})
    registrar(conn, "pessoa_incluida", rid, criancas=cs, offline=offline)
    return {"responsaveis": [rid]}


def _visto(conn, crianca_id, r):
    """A equipe viu esta pessoa com a criança: deixa de ser "nova no cadastro"."""
    if r and conn.execute("UPDATE vinculo SET novo = false WHERE crianca_id = %s AND responsavel_id = %s AND novo",
                          (crianca_id, r["id"])).rowcount:
        cadastro.mudou_base(conn, g.usuario["academia_id"])


def _entrada(conn, d, autor, em, offline):
    ac = g.usuario["academia_id"]
    c = cadastro.achar_crianca(conn, _resolver(conn, d.get("crianca_id"), "crianca_id", "a criança"), travar=True)
    try:
        r = _responsavel(conn, c["id"], _resolver(conn, d.get("trouxe_id"), "", "quem trouxe"))
    except Erro:
        if not offline:
            raise
        r = None                            # a pessoa não foi aceita, mas a criança entrou: vale o nome
    _visto(conn, c["id"], r)
    fim = None
    if offline:
        # A saída já está na fila do aparelho: a visita nasce encerrada e não atropela uma visita mais nova.
        fim = momento(d.get("saida_prevista"), "Saída")
        fim = max(em, min(fim, agora())) if fim else None
        nome = r["nome"] if r else texto(d.get("trouxe_nome"), "quem trouxe", obrigatorio=False)
        mesma = db.um(conn, """SELECT * FROM visita WHERE crianca_id = %s AND cancelada_em IS NULL
              AND entrada_em < coalesce(%s, 'infinity'::timestamptz) AND coalesce(saida_em, 'infinity') > %s
              ORDER BY entrada_em LIMIT 1""", (c["id"], fim, em))
        if mesma:
            if mesma["entrada_em"].date() != em.date():
                raise Erro(f"{c['nome']} tem uma visita de {mesma['entrada_em']:%d/%m} sem saída. "
                           "Registre aquela saída e lance esta entrada com o horário certo.", 409)
            if timedelta(0) < mesma["entrada_em"] - em <= timedelta(minutes=30):
                conn.execute("UPDATE visita SET entrada_em = %s WHERE id = %s", (em, mesma["id"]))
            registrar(conn, "entrada_juntada", mesma["id"], offline=True)
            return {"visita_id": mesma["id"], "crianca_id": c["id"]}
    else:
        if db.um(conn, "SELECT 1 AS x FROM visita WHERE crianca_id = %s AND saida_em IS NULL AND cancelada_em IS NULL",
                 (c["id"],)):
            raise Erro(f"{c['nome']} já está na área kids.", 409)
        sem_choque(conn, c["id"], em, agora() + timedelta(minutes=2))
        if not r:
            raise Erro("Este responsável não está no cadastro da criança.")
        nome = r["nome"]
    vid = db.um(conn, """INSERT INTO visita (academia_id, crianca_id, entrada_em, entrada_por, trouxe_id, trouxe_nome,
                obs, saida_em) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (ac, c["id"], em, autor, r["id"] if r else None, nome,
                 texto(d.get("obs"), "a observação", 200, obrigatorio=False), fim))["id"]
    if not c["conferido_em"]:               # veio pelo QR code: a primeira entrada é a conferência
        conn.execute("UPDATE crianca SET conferido_em = now() WHERE id = %s", (c["id"],))
        cadastro.mudou_base(conn, ac)
    registrar(conn, "entrada", vid, horario=em.isoformat(), offline=offline)
    return {"visita_id": vid, "crianca_id": c["id"]}


def _saida(conn, d, autor, em, offline):
    v = _visita(conn, d)
    ja_fechada = v["cancelada_em"] or (v["saida_em"] and (v["retirou_nome"] or not offline))
    if ja_fechada:
        if offline:                         # outro aparelho já registrou esta saída: vale a primeira
            registrar(conn, "saida_repetida", v["id"], offline=True)
            return {"visita_id": v["id"], "minutos": None}
        raise Erro("A saída desta criança já foi registrada.", 409)
    if em < v["entrada_em"]:
        # O campo da tela não tem segundos: 18:05 digitado para quem entrou 18:05:40 é o mesmo minuto.
        if not offline and em < v["entrada_em"].replace(second=0, microsecond=0):
            raise Erro("A saída não pode ser antes da entrada.")
        em = v["entrada_em"]
    r = None
    if d.get("retirou_id"):
        r = _responsavel(conn, v["crianca_id"], _resolver(conn, d["retirou_id"], "", "quem retirou"))
        if not r and not offline:
            raise Erro("Este responsável não está no cadastro da criança.")
    _visto(conn, v["crianca_id"], r)
    nome = r["nome"] if r else texto(d.get("retirou_nome"), "o nome de quem está retirando")
    conn.execute("""UPDATE visita SET saida_em = %s, saida_por = %s, retirou_id = %s, retirou_nome = %s,
                    retirou_autorizado = %s WHERE id = %s""",
                 (em, autor, r["id"] if r else None, nome, bool(r), v["id"]))
    registrar(conn, "saida", v["id"], autorizado=bool(r), horario=em.isoformat(), offline=offline)
    return {"visita_id": v["id"], "minutos": int((em - v["entrada_em"]).total_seconds() // 60)}


def _cancelar(conn, d, autor, em, offline):
    """Entrada feita por engano. Depois de encerrada, só o gestor cancela, pelo relatório."""
    v = _visita(conn, d)
    if v["cancelada_em"] or (v["saida_em"] and offline):
        return {"visita_id": v["id"]}
    if v["saida_em"]:
        raise Erro("Esta visita já foi encerrada. Só o gestor pode cancelar, pelo relatório.", 403)
    conn.execute("UPDATE visita SET cancelada_em = now(), cancelada_por = %s WHERE id = %s", (autor, v["id"]))
    registrar(conn, "visita_cancelada", v["id"], offline=offline)
    return {"visita_id": v["id"]}
