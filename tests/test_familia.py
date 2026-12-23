"""Pai, mãe, irmãos e CPF: a criança é uma só, com quantas pessoas a família quiser."""
import uuid

from app import db
from conftest import NASC, op
from test_termo import RUI, SARA, base, ligado, pai      # noqa: F401  (fixtures)


def pessoas(c, nome):
    return [(r["nome"], r["novo"]) for r in base(c)[nome]["responsaveis"]]


def test_pai_no_balcao_hoje_mae_no_qr_amanha(pai, monitor, nova):
    """Mesmo nome e nascimento: a mãe entra no mesmo cadastro, marcada como nova."""
    cid, rid = nova(monitor, "Lia Prado", "28977776666", "Rui Prado", nascimento="2021-03-04")
    r = pai(outros=[{"nome": "Outro Qualquer", "telefone": "28900000000"}])
    assert r.status_code == 201 and r.json == {"ok": True}
    b = base(monitor)
    assert len(b) == 1 and b["Lia Prado"]["termo"]
    assert pessoas(monitor, "Lia Prado") == [("Rui Prado", False), ("Sara Prado", True)]
    mae = b["Lia Prado"]["responsaveis"][1]["id"]
    monitor.put(f"/api/criancas/{cid}", json={"nome": "Lia Prado", "nascimento": NASC, "responsaveis": [
        {"id": rid, "nome": "Rui Prado", "telefone": "28977776666"}, {"id": mae, "nome": "Sara Prado", "telefone": "28988881111"}]})
    assert pessoas(monitor, "Lia Prado")[1] == ("Sara Prado", True)         # editar outra coisa não confirma a pessoa
    v = op(monitor, "entrada", {"crianca_id": cid, "trouxe_id": rid})["visita_id"]
    assert op(monitor, "saida", {"visita_id": v, "retirou_id": mae})["ok"]  # não trava: a equipe olha e libera
    assert pessoas(monitor, "Lia Prado")[1] == ("Sara Prado", False)


def test_os_dois_pelo_qr_e_homonimos(pai, monitor):
    pai()
    pai(nome="Rui Prado", tel="28977776666", cpf=RUI)
    assert pessoas(monitor, "Lia Prado") == [("Sara Prado", False), ("Rui Prado", True)]
    pai(nome="Rui Prado", tel="28955554444", cpf=RUI)                       # trocou de telefone: o CPF reconhece
    assert len(pessoas(monitor, "Lia Prado")) == 2
    # mesmo nome, outro nascimento, outra família: é outra criança
    pai([{"nome": "Lia Prado", "nascimento": "2019-01-01"}], nome="Eva Prado", tel="28911110000", cpf="123.456.789-09")
    with db.conexao() as c:
        assert db.um(c, "SELECT count(*) AS n FROM crianca")["n"] == 2


def test_qr_nao_manda_campo_da_equipe(pai, monitor):
    pai([{"nome": "Lia Prado", "nao_pode_buscar": "o pai"}])
    assert base(monitor)["Lia Prado"]["nao_pode_buscar"] is None


def test_outra_pessoa_trouxe(monitor, nova):
    cid, rid = nova(monitor, "Lia Prado", "28977776666", "Rui Prado")
    irmao = op(monitor, "crianca", {"nome": "Ivo Prado", "responsaveis": [{"id": rid, "nome": "Rui Prado", "telefone": "28977776666"}]})["crianca_id"]
    mae = {"nome": "Sara Prado", "telefone": "28988881111", "parentesco": "Mãe"}
    r = op(monitor, "vincular", {"criancas": [cid, irmao], "responsavel": mae})
    assert op(monitor, "vincular", {"criancas": [cid], "responsavel": {**mae, "nome": "sara  prado"}})["responsaveis"] == r["responsaveis"]
    for c in (cid, irmao):
        assert op(monitor, "entrada", {"crianca_id": c, "trouxe_id": r["responsaveis"][0]})["ok"]
    assert pessoas(monitor, "Lia Prado") == pessoas(monitor, "Ivo Prado") == [("Rui Prado", False), ("Sara Prado", False)]


def test_outra_pessoa_sem_internet(monitor, nova):
    cid, _ = nova(monitor)
    v, e = str(uuid.uuid4()), str(uuid.uuid4())
    ops = [{"id": v, "tipo": "vincular", "offline": True, "dados": {"criancas": [cid], "responsavel": {"nome": "Sara Lima", "telefone": "28988881111"}}},
           {"id": e, "tipo": "entrada", "offline": True, "dados": {"crianca_id": cid, "trouxe_id": f"op:{v}:0", "trouxe_nome": "Sara Lima"}}]
    assert all(r["ok"] for r in monitor.post("/api/lote", json={"ops": ops}).json["resultados"])
    p = monitor.get("/api/agora").json["presentes"][0]
    assert p["trouxe_nome"] == "Sara Lima" and p["trouxe_id"]


def test_pessoa_recusada_nao_perde_a_entrada(monitor, nova):
    cid, _ = nova(monitor)
    r = op(monitor, "entrada", {"crianca_id": cid, "trouxe_id": f"op:{uuid.uuid4()}:0", "trouxe_nome": "Sara Lima"}, offline=True)
    assert r["ok"] and monitor.get("/api/agora").json["presentes"][0]["trouxe_nome"] == "Sara Lima"


def test_pessoa_de_outra_academia(monitor, entrar, nova):
    cid, _ = nova(entrar("monitor2"))
    assert op(monitor, "vincular", {"criancas": [cid], "responsavel": {"nome": "Sara Lima", "telefone": "28988881111"}})["status"] == 404


def test_cpf_no_balcao(monitor, gestor, nova):
    nova(monitor)                                                           # sem CPF continua valendo
    pes = lambda **k: {"nome": "Rui Prado", "telefone": "28977776666", **k}
    a = op(monitor, "crianca", {"nome": "Lia Prado", "responsaveis": [pes(cpf=RUI)]})
    assert op(monitor, "crianca", {"nome": "Bia", "responsaveis": [pes(cpf="123")]})["erro"].startswith("CPF inválido")
    # digitou a mesma pessoa de novo: usa o mesmo cadastro; outra pessoa com o mesmo CPF: recusa
    assert op(monitor, "crianca", {"nome": "Ivo Prado", "responsaveis": [pes(cpf=RUI)]})["responsaveis"] == a["responsaveis"]
    assert op(monitor, "crianca", {"nome": "Zoe", "responsaveis": [{**pes(cpf=RUI), "nome": "Carla"}]})["status"] == 409
    url, rid = f"/api/criancas/{a['crianca_id']}", a["responsaveis"][0]
    ve = lambda c: c.get(url).json["crianca"]["responsaveis"][0]["cpf"]
    assert ve(monitor) == "***.444.777-**" and ve(gestor) == "11144477735"
    assert RUI not in monitor.get("/api/base").text and "11144477735" not in gestor.get("/api/base").text
    monitor.put(url, json={"nome": "Lia Prado", "nascimento": NASC, "responsaveis": [pes(id=rid, cpf=None)]})
    assert ve(gestor) == "11144477735"                                      # quem não vê o CPF não apaga sem querer
    gestor.put(url, json={"nome": "Lia Prado", "nascimento": NASC, "responsaveis": [pes(id=rid, cpf="")]})
    assert ve(gestor) is None
    gestor.put(url, json={"nome": "Lia Prado", "nascimento": NASC, "responsaveis": [pes(id=rid, cpf=SARA)]})
    assert ve(gestor) == "52998224725"


def test_quem_nao_pode_buscar(monitor, gestor, nova):
    cid, _ = nova(monitor, nao_pode_buscar="Tio Beto")
    assert base(monitor)["João Pedro Lima"]["nao_pode_buscar"] == "Tio Beto"
    gestor.delete(f"/api/criancas/{cid}")
    with db.conexao() as c:
        assert db.um(c, "SELECT nao_pode_buscar AS x FROM crianca WHERE id = %s", (cid,))["x"] is None


def test_nascimento_sempre_obrigatorio(monitor, nova):
    cid, rid = nova(monitor)
    p = [{"id": rid, "nome": "Marcos Lima", "telefone": "28999990001"}]
    assert "nascimento" in op(monitor, "crianca", {"nome": "Bia Souza", "nascimento": None, "responsaveis": p})["erro"]
    assert monitor.put(f"/api/criancas/{cid}", json={"nome": "João Pedro Lima", "responsaveis": p}).status_code == 400


def test_completo_marca_mas_nao_trava(gestor, monitor, nova):
    """Avó sem CPF na porta: o servidor aceita o cadastro e a entrada. Quem avisa que falta é a tela."""
    gestor.put("/api/termo", json={"modo": "completo", "texto": gestor.get("/api/termo").json["texto"]})
    assert monitor.get("/api/eu").json["modo"] == "completo"
    cid, rid = nova(monitor)
    assert op(monitor, "entrada", {"crianca_id": cid, "trouxe_id": rid})["ok"]


def test_modo_na_criacao_da_academia(entrar):
    d = entrar("dono")
    d.post("/api/plataforma/academias", json={"nome": "Nova Fit", "gestor": "Paulo Dias", "login": "paulo.fit", "modo": "completo",
                                                   "idade_min_meses": 24, "limite_min": 90,
                                                   "horarios": [[["07:00", "21:00"]]] * 5 + [[], []]})
    assert {a["nome"]: a["modo"] for a in d.get("/api/plataforma/academias").json["academias"]}["Nova Fit"] == "completo"
