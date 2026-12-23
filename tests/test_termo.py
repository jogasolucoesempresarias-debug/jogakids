"""QR code na porta e termo. A página é pública: metade destes testes é sobre o que ela NÃO pode fazer."""
import uuid

import pytest

from app import db, termo
from app.esquema import aplicar
from conftest import op

URL = "/api/publico/q/cod-Alfa"
SARA, RUI = "529.982.247-25", "111.444.777-35"       # números de exemplo, passam na conta dos dígitos


@pytest.fixture
def ligado(gestor):
    t = gestor.get("/api/termo").json["texto"]
    assert gestor.put("/api/termo", json={"modo": "hibrido", "texto": t}).status_code == 200


@pytest.fixture
def pai(app, ligado):
    c = app.test_client()
    marca = c.get(URL).json["marca"]

    def f(criancas=({"nome": "Lia Prado"},), nome="Sara Prado", tel="(28) 98888-1111", cpf=SARA, **k):
        cs = [{"nascimento": "2021-03-04", **x} if isinstance(x, dict) else x for x in criancas]
        return c.post(URL, json={"id": str(uuid.uuid4()), "aceito": True, "marca": marca, "criancas": cs,
                                 "responsavel": {"nome": nome, "telefone": tel, "cpf": cpf, "parentesco": "Mãe"}, **k})
    f.c = c
    return f


def base(c):
    return {x["nome"]: x for x in c.get("/api/base").json["criancas"]}


def test_desligado_por_padrao(app, gestor, monitor):
    assert app.test_client().get(URL).status_code == 404
    assert monitor.get("/api/eu").json["termo_ativo"] is False and monitor.get("/api/eu").json["modo"] == "simples"
    assert gestor.put("/api/termo", json={"modo": "x", "texto": "x" * 200}).status_code == 400
    assert monitor.put("/api/termo", json={"modo": "hibrido", "texto": "x" * 200}).status_code == 403


def test_do_qr_ate_a_entrada(pai, monitor):
    r = pai([{"nome": "Lia Prado", "nascimento": "2021-03-04", "alerta": "Asma"}, {"nome": "Ivo Prado"}],
            outros=[{"nome": "Vó Neide", "telefone": "28977770000", "parentesco": "Avó"}], foto=True)
    assert r.status_code == 201, r.json
    b = base(monitor)
    lia, ivo = b["Lia Prado"], b["Ivo Prado"]
    assert lia["conferir"] and lia["termo"] and lia["autorizou_foto"] and lia["alerta"] == "Asma"
    assert [x["id"] for x in lia["responsaveis"]] == [x["id"] for x in ivo["responsaveis"]]      # irmãos
    assert [x["nome"] for x in lia["responsaveis"]] == ["Sara Prado", "Vó Neide"]
    op(monitor, "entrada", {"crianca_id": lia["id"], "trouxe_id": lia["responsaveis"][0]["id"]})
    b = base(monitor)
    assert not b["Lia Prado"]["conferir"] and b["Ivo Prado"]["conferir"]
    doc = monitor.get(f"/termo/{lia['id']}").text
    assert "Sara Prado" in doc and "da Alfa" in doc and "{academia}" not in doc


def test_exige_aceite_do_texto_que_leu(pai, gestor):
    assert pai(aceito=False).status_code == 400
    gestor.put("/api/termo", json={"modo": "completo", "texto": "Texto novo do termo. " * 10})
    assert pai().status_code == 409
    assert base(gestor) == {}


def test_estranho_nao_mexe_em_cadastro_existente(pai, monitor, nova):
    """Saber o nome da criança e o telefone do pai não pode dar direito a buscar a criança."""
    cid, rid = nova(monitor, "Lia Prado", "28988881111", "Sara Prado", nascimento="2021-03-04")
    antes = base(monitor)["Lia Prado"]
    r = pai(nome="sara prado", outros=[{"nome": "Invasor Um", "telefone": "28900000000", "id": rid}],
            criancas=[{"nome": " lia  PRADO", "alerta": "nada", "id": cid}])
    assert r.json == {"ok": True}                       # a resposta não conta que o cadastro existe
    depois = base(monitor)["Lia Prado"]
    antes["responsaveis"][0]["cpf"] = "***.982.247-**"  # só completa o que estava vazio
    assert depois == {**antes, "termo": True}
    # criança com outro nome vira cadastro novo, sem tocar no que existe
    pai(criancas=[{"nome": "Outra Prado"}], outros=[{"nome": "Invasor Um", "telefone": "28900000000", "id": rid}])
    b = base(monitor)
    assert b["Lia Prado"] == depois and b["Outra Prado"]["conferir"] and len(b["Outra Prado"]["responsaveis"]) == 2


def test_toque_duplo_robo_e_excesso(pai, monitor, monkeypatch):
    oid = str(uuid.uuid4())
    assert pai(id=oid).status_code == 201 and pai(id=oid).status_code == 200
    pai([{"nome": "Robô Spam"}], site="http://spam")
    assert list(base(monitor)) == ["Lia Prado"]
    monkeypatch.setattr(termo, "MAX_POR_HORA_IP", 2)
    assert pai().status_code == 429


def test_entrada_malformada(pai):
    for k in ({"criancas": []}, {"criancas": ["x"]}, {"criancas": [{"nome": "A B"}] * 6}, {"outros": "x"}, {"outros": [{"nome": "Sem Tel"}]},
              {"id": "x"}, {"tel": "123"}, {"cpf": ""}, {"cpf": "529.982.247-26"}, {"cpf": "111.111.111-11"},
              {"criancas": [{"nome": {"a": 1}}]}, {"criancas": [{"nome": "Lia Prado", "nascimento": None}]}):
        assert pai(**k).status_code == 400, k


def test_link_pelo_whatsapp(ligado, monitor, app, nova, entrar):
    cid, rid = nova(monitor)
    link = monitor.get(f"/api/criancas/{cid}/termo-links").json["links"][str(rid)]
    api = "/api/publico/t/" + link.split("/t/")[1]
    c = app.test_client()
    t = c.get(api).json
    assert t["crianca"] == "João Pedro Lima" and t["aceito"] is False and "telefone" not in t
    assert c.post(api, json={"aceito": True, "marca": "x"}).status_code == 409
    assert t["pede_cpf"] and c.post(api, json={"aceito": True, "marca": t["marca"]}).status_code == 400
    assert c.post(api, json={"aceito": True, "marca": t["marca"], "cpf": SARA}).status_code == 200
    assert "***.982.247-**" in monitor.get(f"/termo/{cid}").text and SARA in entrar("gestor1").get(f"/termo/{cid}").text
    assert base(monitor)["João Pedro Lima"]["termo"] and c.get(api).json["aceito"] is True
    assert monitor.get(f"/api/criancas/{cid}").json["crianca"]["termo"]["nome"] == "Marcos Lima"
    assert c.get(api[:-3] + "abc").status_code == 404


def test_trocar_qr_suspender_e_paginas(pai, gestor, app, entrar):
    assert gestor.get("/api/qr.svg").data.startswith(b"<svg") and "Alfa" in gestor.get("/cartaz").text
    assert app.test_client().get("/cartaz").status_code == 302 and app.test_client().get("/termo/1").status_code == 302
    assert app.test_client().get("/q/qualquer").status_code == 200              # a página abre; o erro vem do conteúdo
    entrar("dono").put("/api/plataforma/academias/1", json={"ativa": False})
    assert pai.c.get(URL).status_code == 404
    entrar("dono").put("/api/plataforma/academias/1", json={"ativa": True})
    gestor.post("/api/termo/novo-codigo")
    assert pai.c.get(URL).status_code == 404


def test_apagar_leva_o_termo(pai, gestor):
    pai()
    gestor.delete(f"/api/criancas/{base(gestor)['Lia Prado']['id']}")
    with db.conexao() as c:
        assert db.um(c, "SELECT count(*) AS n FROM aceite")["n"] == 0


def test_idade_e_tempo_entram_no_termo(pai, gestor):
    ajusta = lambda **k: gestor.put("/api/academia", json={"nome": "Alfa", **k}).status_code
    assert ajusta(idade_min_meses="24", limite_min="90") == 200
    t = pai.c.get(URL).json
    assert "Recebe crianças a partir de 2 anos, por até 1 hora e 30 minutos de cada vez. Vou" in t["texto"] and t["idade_min_meses"] == 24
    assert gestor.get("/api/eu").json["idade_min_meses"] == 24
    assert pai().status_code == 409                     # o termo mudou depois que a página abriu: lê de novo
    assert ajusta(idade_min_meses="", limite_min="") == 200
    t = pai.c.get(URL).json["texto"]
    assert "na academia. Vou respeitar" in t and "{" not in t
    assert ajusta(idade_min_meses="999") == 400


def test_horario_entra_no_termo(pai, gestor):
    ajusta = lambda h: gestor.put("/api/academia", json={"nome": "Alfa", "idade_min_meses": 24, "horarios": h})
    dois = [["07:00", "11:00"], ["17:30", "21:00"]]
    assert ajusta([dois] * 5 + [[["08:00", "12:00"]], []]).status_code == 200
    assert "a partir de 2 anos. Horário de funcionamento: segunda a sexta, das 7h às 11h e das 17h30 às 21h; " \
           "sábado, das 8h às 12h. Vou respeitar" in pai.c.get(URL).json["texto"]
    assert gestor.get("/api/eu").json["horarios"][0] == dois
    assert ajusta([dois, dois, [], dois, [], [], []]).status_code == 200
    assert "segunda e terça, das 7h às 11h e das 17h30 às 21h; quinta, das" in pai.c.get(URL).json["texto"]
    for turnos in ([["", ""]], [["11:00", "07:00"]], [["07:00", "12:00"], ["11:00", "13:00"]], [["7h", "8h"]], [["24:00", "25:00"]], ["x"], "x", dois + dois):
        r = ajusta([[], turnos, [], [], [], [], []])
        assert r.status_code == 400, turnos
    assert "terça" in ajusta([[], [["", ""]], [], [], [], [], []]).json["erro"]
    assert ajusta([[]] * 7).status_code == 200 and gestor.get("/api/eu").json["horarios"] is None
    assert "Horário de funcionamento" not in pai.c.get(URL).json["texto"]


def test_banco_ja_no_ar_ganha_a_coluna(gestor):
    with db.conexao() as c:
        c.execute("ALTER TABLE academia DROP COLUMN horarios")
        aplicar(c)
        aplicar(c)
        assert db.um(c, "SELECT nome, horarios FROM academia WHERE nome = 'Alfa'") == {"nome": "Alfa", "horarios": None}


def test_cpf_de_quem_mais_busca(pai, gestor):
    neide = lambda **k: [{"nome": "Neide Prado", "telefone": "28977770000", "parentesco": "Avó", **k}]
    ficha = lambda nome: {r["nome"]: r for r in base(gestor)[nome]["responsaveis"]}
    assert pai(outros=neide(cpf="111.111.111-11")).status_code == 400
    assert pai(outros=neide(cpf=SARA)).status_code == 400                 # o mesmo de quem preencheu
    assert pai(outros=neide(cpf="")).status_code == 201 and ficha("Lia Prado")["Neide Prado"]["cpf"] is None
    assert pai([{"nome": "Bia Prado"}], outros=neide(cpf=RUI)).status_code == 201
    n = ficha("Bia Prado")["Neide Prado"]
    assert n["cpf"] == "***.444.777-**"
    # De novo, com outro telefone: é a mesma pessoa, e o cadastro dela não muda.
    assert pai([{"nome": "Teo Prado"}], outros=neide(cpf=RUI, telefone="28911110000")).status_code == 201
    assert ficha("Teo Prado")["Neide Prado"]["id"] == n["id"] and ficha("Teo Prado")["Neide Prado"]["telefone"] == n["telefone"]
    # CPF de outra pessoa: entra sem ele, e a resposta não conta de quem é.
    r = pai([{"nome": "Gil Prado"}], outros=[{"nome": "Carla Souza", "telefone": "28966660000", "cpf": RUI}])
    assert r.status_code == 201 and "Neide" not in r.text and ficha("Gil Prado")["Carla Souza"]["cpf"] is None
