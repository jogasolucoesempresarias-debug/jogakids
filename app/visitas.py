"""Quadro de quem está na área kids agora, e as correções do gestor. Entrada e saída: app/lote.py."""
from datetime import timedelta

from flask import Blueprint, g, jsonify

from app import db
from app.auth import EQUIPE, corpo, exige, registrar
from app.cadastro import responsaveis_de, url_foto
from app.util import Erro, agora, momento

bp = Blueprint("visitas", __name__)


@bp.get("/api/agora")
@exige(*EQUIPE)
def quadro():
    ac = g.usuario["academia_id"]
    hoje = agora().replace(hour=0, minute=0, second=0, microsecond=0)
    with db.conexao() as conn:
        dentro = db.todos(conn, """
            SELECT v.id, v.crianca_id, v.entrada_em, v.trouxe_id, v.trouxe_nome, v.obs,
                   c.nome, c.nascimento, c.alerta, f.atualizada_em
              FROM visita v JOIN crianca c ON c.id = v.crianca_id
              LEFT JOIN foto f ON f.tipo = 'crianca' AND f.dono_id = c.id
             WHERE v.academia_id = %s AND v.saida_em IS NULL AND v.cancelada_em IS NULL
             ORDER BY v.entrada_em""", (ac,))
        resp = responsaveis_de(conn, ac, [v["crianca_id"] for v in dentro])
        sairam = db.todos(conn, """
            SELECT v.id, v.crianca_id, c.nome, v.entrada_em, v.saida_em, v.retirou_nome, v.retirou_autorizado
              FROM visita v JOIN crianca c ON c.id = v.crianca_id
             WHERE v.academia_id = %s AND v.saida_em >= %s AND v.cancelada_em IS NULL
             ORDER BY v.saida_em DESC LIMIT 200""", (ac, hoje))
        versao = db.um(conn, "SELECT versao_base FROM academia WHERE id = %s", (ac,))["versao_base"]
    return jsonify(ok=True, agora=agora().isoformat(), versao=versao, presentes=[{
        "id": v["id"], "crianca_id": v["crianca_id"], "nome": v["nome"], "alerta": v["alerta"], "obs": v["obs"],
        "nascimento": v["nascimento"].isoformat() if v["nascimento"] else None,
        "foto": url_foto("crianca", v["crianca_id"], v["atualizada_em"]),
        "entrada_em": v["entrada_em"].isoformat(),
        "trouxe_id": v["trouxe_id"], "trouxe_nome": v["trouxe_nome"],
        "responsaveis": resp[v["crianca_id"]]} for v in dentro],
        sairam=[{**v, "entrada_em": v["entrada_em"].isoformat(), "saida_em": v["saida_em"].isoformat()}
                for v in sairam])


def sem_choque(conn, crianca_id, inicio, fim, fora_id=0):
    """Um horário corrigido à mão não pode cair em cima de outra visita da mesma criança."""
    if db.um(conn, """SELECT 1 AS x FROM visita WHERE crianca_id = %s AND id <> %s AND cancelada_em IS NULL
           AND entrada_em < %s AND coalesce(saida_em, 'infinity') > %s""", (crianca_id, fora_id, fim, inicio)):
        raise Erro("Esta criança já tem outra visita registrada nesse horário.", 409)


def _achar_visita(conn, vid):
    v = db.um(conn, "SELECT * FROM visita WHERE id = %s AND academia_id = %s AND cancelada_em IS NULL FOR UPDATE",
              (vid, g.usuario["academia_id"]))
    if not v:
        raise Erro("Visita não encontrada.", 404)
    return v


@bp.post("/api/visitas/<int:vid>/cancelar")
@exige(*EQUIPE)
def cancelar(vid):
    """Entrada na criança errada. A equipe cancela enquanto está aberta; depois, só o gestor."""
    with db.conexao() as conn:
        v = _achar_visita(conn, vid)
        if v["saida_em"] and g.usuario["papel"] != "gestor":
            raise Erro("Só o gestor pode cancelar uma visita já encerrada.", 403)
        conn.execute("UPDATE visita SET cancelada_em = now(), cancelada_por = %s WHERE id = %s", (g.usuario["id"], vid))
        registrar(conn, "visita_cancelada", vid)
    return jsonify(ok=True)


@bp.put("/api/visitas/<int:vid>")
@exige("gestor")
def corrigir(vid):
    d, ag = corpo(), agora()
    entrada_em = momento(d.get("entrada_em"), "Entrada")
    saida_em = momento(d.get("saida_em"), "Saída")
    if not entrada_em or not saida_em:
        raise Erro("Informe a entrada e a saída.")
    if saida_em < entrada_em:
        raise Erro("A saída não pode ser antes da entrada.")
    if saida_em > ag + timedelta(minutes=1):
        raise Erro("O horário de saída está no futuro.")
    if saida_em - entrada_em > timedelta(hours=24):
        raise Erro("A visita não pode passar de 24 horas. Confira as datas.")
    with db.conexao() as conn:
        v = _achar_visita(conn, vid)
        if not v["saida_em"]:
            raise Erro("Esta visita está aberta. Registre a saída primeiro.", 409)
        sem_choque(conn, v["crianca_id"], entrada_em, saida_em, vid)
        conn.execute("UPDATE visita SET entrada_em = %s, saida_em = %s, corrigida_em = now() WHERE id = %s",
                     (entrada_em, saida_em, vid))
        registrar(conn, "visita_corrigida", vid, antes=[v["entrada_em"].isoformat(), v["saida_em"].isoformat()],
                  depois=[entrada_em.isoformat(), saida_em.isoformat()])
    return jsonify(ok=True)
