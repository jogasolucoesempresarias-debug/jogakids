"""O que acontece quando a internet cai e volta. Cada teste é uma situação do balcão."""
import uuid
from datetime import timedelta

from app import db
from app.util import agora
from conftest import NASC, op


def lote(c, *ops):
    return c.post("/api/lote", json={"ops": [{"offline": True, **o} for o in ops]}).json["resultados"]


def reg(tipo, dados, ha_min=0, oid=None, **k):
    if tipo == "crianca":
        dados = {"nascimento": NASC, **dados}
    return {"id": oid or str(uuid.uuid4()), "tipo": tipo, "dados": dados,
            "em": (agora() - timedelta(minutes=ha_min)).isoformat(), **k}


def visitas(cid=None):
    with db.conexao() as c:
        return db.todos(c, "SELECT * FROM visita WHERE crianca_id = coalesce(%s, crianca_id) AND cancelada_em IS NULL "
                           "ORDER BY entrada_em", (cid,))


def test_resposta_perdida_nao_duplica(monitor, nova):
    cid, rid = nova(monitor)
    e = reg("entrada", {"crianca_id": cid, "trouxe_id": rid}, 5)
    um, dois = lote(monitor, e)[0], lote(monitor, e)[0]
    assert um["ok"] and um == dois and len(visitas()) == 1
    c = reg("crianca", {"nome": "Bia Souza", "responsaveis": [{"nome": "Rui Souza", "telefone": "28911112222"}]})
    assert lote(monitor, c)[0]["crianca_id"] == lote(monitor, c)[0]["crianca_id"]


def test_noite_inteira_sem_internet(monitor, nova):
    """Criança nova, entrada e saída, tudo feito no aparelho e enviado de uma vez, na ordem."""
    c = reg("crianca", {"nome": "Bia Souza", "responsaveis": [{"nome": "Rui Souza", "telefone": "28911112222"},
                                                               {"nome": "Eva Souza", "telefone": "28911113333"}]}, 90)
    e = reg("entrada", {"crianca_id": f"op:{c['id']}", "trouxe_id": f"op:{c['id']}:0"}, 88)
    s = reg("saida", {"visita_id": f"op:{e['id']}", "retirou_id": f"op:{c['id']}:1", "retirou_nome": "Eva Souza"}, 20)
    e["dados"]["saida_prevista"] = s["em"]
    r = lote(monitor, c, e, s)
    assert all(x["ok"] for x in r), r
    v, = visitas()
    assert v["trouxe_nome"] == "Rui Souza" and v["retirou_nome"] == "Eva Souza" and v["retirou_autorizado"] is True
    assert round((v["saida_em"] - v["entrada_em"]).total_seconds() / 60) == 68 == r[2]["minutos"]


def test_dois_aparelhos_registram_a_mesma_visita(monitor, gestor, nova):
    cid, rid = nova(monitor)
    b = lote(gestor, reg("entrada", {"crianca_id": cid, "trouxe_id": rid}, 58))[0]
    lote(gestor, reg("saida", {"visita_id": b["visita_id"], "retirou_id": rid, "retirou_nome": "x"}, 10))
    # o outro aparelho estava sem internet e sobe depois
    e = reg("entrada", {"crianca_id": cid, "trouxe_id": rid, "saida_prevista": (agora() - timedelta(minutes=9)).isoformat()}, 60)
    s = reg("saida", {"visita_id": f"op:{e['id']}", "retirou_id": None, "retirou_nome": "Outra Pessoa"}, 9)
    r = lote(monitor, e, s)
    assert all(x["ok"] for x in r) and r[0]["visita_id"] == b["visita_id"]
    v, = visitas()
    assert v["retirou_nome"] == "Marcos Lima"                                   # vale a primeira saída
    assert round((v["saida_em"] - v["entrada_em"]).total_seconds() / 60) == 50   # e a entrada mais cedo


def test_visita_antiga_sobe_com_a_crianca_la_dentro_de_novo(monitor, gestor, nova):
    cid, rid = nova(monitor)
    novo = op(gestor, "entrada", {"crianca_id": cid, "trouxe_id": rid})
    e = reg("entrada", {"crianca_id": cid, "trouxe_id": rid, "saida_prevista": (agora() - timedelta(minutes=120)).isoformat()}, 180)
    s = reg("saida", {"visita_id": f"op:{e['id']}", "retirou_id": rid, "retirou_nome": "Marcos Lima"}, 120)
    assert all(x["ok"] for x in lote(monitor, e, s))
    antiga, atual = visitas()
    assert atual["id"] == novo["visita_id"] and atual["saida_em"] is None and antiga["retirou_nome"] == "Marcos Lima"


def test_registro_ruim_nao_segura_os_outros(monitor, nova):
    cid, rid = nova(monitor)
    ruim = reg("crianca", {"nome": "", "responsaveis": []})
    filho = reg("entrada", {"crianca_id": f"op:{ruim['id']}", "trouxe_id": f"op:{ruim['id']}:0"})
    r = lote(monitor, ruim, filho, reg("entrada", {"crianca_id": cid, "trouxe_id": rid}))
    assert [x["ok"] for x in r] == [False, False, True] and r[1]["status"] == 409
    # recusado não fica marcado como feito: corrigido, o mesmo código entra
    ruim["dados"] = {"nome": "Bia Souza", "nascimento": NASC, "responsaveis": [{"nome": "Rui", "telefone": "28911112222"}]}
    assert lote(monitor, ruim)[0]["ok"]


def test_quem_registrou_nao_e_quem_enviou(monitor, gestor, entrar, nova):
    cid, rid = nova(monitor)
    eu = monitor.get("/api/eu").json["id"]
    alheio = entrar("monitor2").get("/api/eu").json["id"]
    lote(gestor, reg("entrada", {"crianca_id": cid, "trouxe_id": rid}, 5, por=eu))
    assert visitas()[0]["entrada_por"] == eu
    lote(gestor, reg("cancelar", {"visita_id": visitas()[0]["id"]}, por=alheio))
    with db.conexao() as c:
        assert db.um(c, "SELECT cancelada_por FROM visita")["cancelada_por"] == gestor.get("/api/eu").json["id"]


def test_relogio_do_aparelho_errado(monitor, nova):
    cid, rid = nova(monitor)
    e = reg("entrada", {"crianca_id": cid, "trouxe_id": rid}, -300)              # 5 horas adiantado
    s = reg("saida", {"visita_id": f"op:{e['id']}", "retirou_id": rid, "retirou_nome": "x"}, 30)
    assert all(x["ok"] for x in lote(monitor, e, s))
    v, = visitas()
    assert v["entrada_em"] <= agora() and v["saida_em"] == v["entrada_em"]
    assert not lote(monitor, reg("entrada", {"crianca_id": cid, "trouxe_id": rid}, 60 * 24 * 8))[0]["ok"]


def test_visita_esquecida_de_ontem_nao_engole_a_de_hoje(monitor, nova):
    cid, rid = nova(monitor)
    with db.conexao() as c:
        c.execute("INSERT INTO visita (academia_id, crianca_id, entrada_em) VALUES (1,%s,%s)", (cid, agora() - timedelta(days=1)))
    r = lote(monitor, reg("entrada", {"crianca_id": cid, "trouxe_id": rid}))[0]
    assert r["status"] == 409 and "sem saída" in r["erro"]


def test_lote_invalido(monitor, app):
    p = lambda j: monitor.post("/api/lote", json=j).status_code
    assert p({}) == p({"ops": []}) == p({"ops": ["x"]}) == p({"ops": [{}] * 51}) == 400
    for o in ({}, {"id": "x"}, {"id": str(uuid.uuid4()), "tipo": "apagar", "dados": {}}, reg("entrada", None), reg("entrada", {"crianca_id": "op:zz"}),
              reg("saida", {"visita_id": "op:"})):
        assert lote(monitor, o)[0]["ok"] is False
    assert app.test_client().post("/api/lote", json={"ops": [reg("entrada", {})]}).status_code == 401


def test_irmaos_cadastrados_sem_internet_dividem_o_responsavel(monitor):
    a = reg("crianca", {"nome": "Bia Souza", "responsaveis": [{"nome": "Rui Souza", "telefone": "28911112222"}]}, 30)
    mae = f"op:{a['id']}:0"
    b = reg("crianca", {"nome": "Léo Souza", "responsaveis": [{"id": mae, "nome": "Rui Souza", "telefone": "28911112222"}]}, 29)
    e = reg("entrada", {"crianca_id": f"op:{b['id']}", "trouxe_id": mae}, 28)
    ra, rb, re_ = lote(monitor, a, b, e)
    assert ra["ok"] and rb["ok"] and re_["ok"] and ra["responsaveis"] == rb["responsaveis"]
    with db.conexao() as c:
        assert db.um(c, "SELECT count(*) AS n FROM responsavel WHERE telefone = '28911112222'")["n"] == 1
    solto = reg("crianca", {"nome": "Ana", "responsaveis": [{"id": f"op:{uuid.uuid4()}:0", "nome": "Rui", "telefone": "28911112222"}]})
    assert lote(monitor, solto)[0]["status"] == 409
