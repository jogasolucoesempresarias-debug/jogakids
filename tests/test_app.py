import io
from datetime import timedelta

from openpyxl import load_workbook
from PIL import Image

from app import db
from conftest import op
from app.util import agora


def campo(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


class R:
    """Resultado de um registro com a mesma cara de uma resposta HTTP."""
    def __init__(self, r):
        self.json, self.status_code = {**r, "id": r.get("visita_id")}, 200 if r["ok"] else r["status"]


def da_entrada(c, cid, rid, em=None, **k):
    return R(op(c, "entrada", {"crianca_id": cid, "trouxe_id": rid, **k}, em=em, informado=bool(em)))


def da_saida(c, vid, em=None, **k):
    return R(op(c, "saida", {"visita_id": vid, **k}, em=em, informado=bool(em)))


def jpeg(lado=900):
    b = io.BytesIO()
    img = Image.new("RGB", (lado, lado + 200), "orange")
    ex = img.getexif(); ex[0x010F] = "MarcaDoCelular"
    img.save(b, "JPEG", exif=ex)
    return b.getvalue()


# ── Dia a dia ──

def test_entrada_e_saida(monitor, nova):
    cid, rid = nova(monitor)
    r = da_entrada(monitor, cid, rid, obs="mochila azul")
    assert r.status_code == 200
    q = monitor.get("/api/agora").json
    assert [p["nome"] for p in q["presentes"]] == ["João Pedro Lima"] and q["presentes"][0]["trouxe_nome"] == "Marcos Lima"
    assert da_entrada(monitor, cid, rid).status_code == 409             # duas vezes não
    s = da_saida(monitor, r.json['id'], **{"retirou_id": rid})
    assert s.status_code == 200 and s.json["minutos"] == 0
    assert da_saida(monitor, r.json['id'], **{"retirou_id": rid}).status_code == 409
    q = monitor.get("/api/agora").json
    assert q["presentes"] == [] and q["sairam"][0]["retirou_autorizado"] is True


def test_entrada_dupla_simultanea(entrar, nova):
    from concurrent.futures import ThreadPoolExecutor
    cs = [entrar("monitor1") for _ in range(6)]
    cid, rid = nova(cs[0])
    with ThreadPoolExecutor(6) as ex:
        st = sorted(r.status_code for r in ex.map(lambda c: da_entrada(c, cid, rid), cs))
    assert st == [200] + [409] * 5


def test_saida_com_pessoa_fora_do_cadastro(monitor, nova):
    cid, rid = nova(monitor)
    vid = da_entrada(monitor, cid, rid).json["id"]
    assert da_saida(monitor, vid, **{}).status_code == 400
    _, outro = nova(monitor, "Outra Criança", "28999990002", "Outro Pai")
    assert da_saida(monitor, vid, **{"retirou_id": outro}).status_code == 400
    assert da_saida(monitor, vid, **{"retirou_nome": "Tia Rosa"}).status_code == 200
    assert monitor.get("/api/agora").json["sairam"][0]["retirou_autorizado"] is False


def test_horarios_informados(monitor, nova):
    cid, rid = nova(monitor)
    ag = agora()
    assert da_entrada(monitor, cid, rid, em=campo(ag + timedelta(minutes=10))).status_code == 400
    assert da_entrada(monitor, cid, rid, em=campo(ag - timedelta(days=3))).status_code == 400
    vid = da_entrada(monitor, cid, rid, em=campo(ag - timedelta(hours=2))).json["id"]
    assert da_saida(monitor, vid, retirou_id=rid, em=campo(ag - timedelta(hours=3))).status_code == 400
    assert da_saida(monitor, vid, retirou_id=rid, em=campo(ag - timedelta(hours=1))).json["minutos"] == 60
    # nova entrada em cima da visita anterior não passa
    assert da_entrada(monitor, cid, rid, em=campo(ag - timedelta(minutes=90))).status_code == 409


def test_saida_no_mesmo_minuto_da_entrada(monitor, nova):
    cid, rid = nova(monitor)
    vid = da_entrada(monitor, cid, rid).json["id"]
    em = monitor.get("/api/agora").json["presentes"][0]["entrada_em"][:16]
    assert da_saida(monitor, vid, **{"retirou_id": rid, "em": em}).status_code == 200


def test_cancelar(monitor, gestor, nova):
    cid, rid = nova(monitor)
    vid = da_entrada(monitor, cid, rid).json["id"]
    assert monitor.post(f"/api/visitas/{vid}/cancelar", json={}).status_code == 200
    vid = da_entrada(monitor, cid, rid).json["id"]
    da_saida(monitor, vid, **{"retirou_id": rid})
    assert monitor.post(f"/api/visitas/{vid}/cancelar", json={}).status_code == 403
    assert gestor.post(f"/api/visitas/{vid}/cancelar", json={}).status_code == 200


def test_corrigir_horario(gestor, monitor, nova):
    cid, rid = nova(gestor)
    ag = agora()
    vid = da_entrada(gestor, cid, rid, em=campo(ag - timedelta(hours=5))).json["id"]
    novo = {"entrada_em": campo(ag - timedelta(hours=4)), "saida_em": campo(ag - timedelta(hours=3))}
    assert gestor.put(f"/api/visitas/{vid}", json=novo).status_code == 409      # ainda aberta
    da_saida(gestor, vid, **{"retirou_id": rid})
    assert monitor.put(f"/api/visitas/{vid}", json=novo).status_code == 403
    assert gestor.put(f"/api/visitas/{vid}", json=novo).status_code == 200


# ── Cadastro ──

def test_validacao_do_cadastro(monitor):
    p = lambda **k: op(monitor, "crianca", k)["status"]
    ok = {"nome": "Pai", "telefone": "28999990001"}
    assert p(nome="", responsaveis=[ok]) == 400
    assert p(nome="Ana", responsaveis=[]) == 400
    assert p(nome="Ana", responsaveis=[{"nome": "Pai", "telefone": "9999"}]) == 400
    assert p(nome="Ana", responsaveis=[ok], nascimento="2050-01-01") == 400
    assert p(nome=["x"], responsaveis=[ok]) == 400
    assert len(monitor.get("/api/base").json["criancas"]) == 0      # nada pela metade


def test_irmaos_dividem_o_responsavel(monitor, gestor, nova):
    a, rid = nova(monitor, "Ana Lima")
    r = op(monitor, "crianca", {"nome": "Beto Lima", "responsaveis": [
        {"id": rid, "nome": "Marcos Lima", "telefone": "28977776666"}]})
    assert r["responsaveis"] == [rid]
    tels = [c["responsaveis"][0]["telefone"] for c in monitor.get("/api/base").json["criancas"]]
    assert tels == ["28977776666"] * 2          # telefone novo vale para os dois
    assert gestor.delete(f"/api/criancas/{a}").status_code == 200
    assert monitor.get(f"/api/criancas/{r['crianca_id']}").json["crianca"]["responsaveis"][0]["id"] == rid


def test_aparelho_sabe_quando_baixar_a_lista_de_novo(monitor, nova):
    v = lambda: monitor.get("/api/agora").json["versao"]
    v0 = v()
    cid, rid = nova(monitor)
    v1 = v()
    da_entrada(monitor, cid, rid)
    assert v1 > v0 and v() == v1 == monitor.get("/api/base").json["versao"]


def test_apagar_apaga_mesmo(gestor, monitor, nova):
    cid, rid = nova(gestor, alerta="Alergia X", autorizou_foto=True)
    gestor.put(f"/api/fotos/crianca/{cid}", data=jpeg()); gestor.put(f"/api/fotos/responsavel/{rid}", data=jpeg())
    vid = da_entrada(gestor, cid, rid, obs="segredo").json["id"]
    assert gestor.delete(f"/api/criancas/{cid}").status_code == 409         # está lá dentro
    da_saida(gestor, vid, **{"retirou_id": rid})
    assert monitor.delete(f"/api/criancas/{cid}").status_code == 403
    assert gestor.delete(f"/api/criancas/{cid}").status_code == 200
    with db.conexao() as c:
        tudo = " ".join(str(dict(l)) for t in ("crianca", "responsavel", "visita", "vinculo", "registro", "foto")
                        for l in c.execute(f"SELECT * FROM {t}"))
    for resto in ("João Pedro", "Marcos", "28999990001", "Alergia", "segredo"):
        assert resto not in tudo
    hoje = agora().date().isoformat()
    assert gestor.get(f"/api/relatorio?de={hoje}&ate={hoje}").json["kpis"]["visitas"] == 1


# ── Foto ──

def test_foto_so_com_autorizacao_e_sem_dados_escondidos(monitor, nova):
    cid, rid = nova(monitor)
    assert monitor.put(f"/api/fotos/crianca/{cid}", data=jpeg()).status_code == 400
    resp = [{"id": rid, "nome": "Marcos Lima", "telefone": "28999990001"}]
    monitor.put(f"/api/criancas/{cid}", json={"nome": "João", "nascimento": "2020-05-05", "responsaveis": resp, "autorizou_foto": True})
    assert monitor.put(f"/api/fotos/crianca/{cid}", data=b"<script>").status_code == 400
    assert monitor.put(f"/api/fotos/outro/{cid}", data=jpeg()).status_code == 404
    url = monitor.put(f"/api/fotos/crianca/{cid}", data=jpeg()).json["foto"]
    r = monitor.get(url)
    img = Image.open(io.BytesIO(r.data))
    assert img.size == (480, 480) and not dict(img.getexif()) and "private" in r.headers["Cache-Control"]
    # retirou a autorização: a foto some
    monitor.put(f"/api/criancas/{cid}", json={"nome": "João", "nascimento": "2020-05-05", "responsaveis": resp, "autorizou_foto": False})
    assert monitor.get(url).status_code == 404


# ── Uma academia não enxerga a outra ──

def test_isolamento_entre_academias(entrar, nova):
    a, b = entrar("gestor1"), entrar("gestor2")
    cid, rid = nova(a, autorizou_foto=True)
    a.put(f"/api/fotos/crianca/{cid}", data=jpeg())
    vid = da_entrada(a, cid, rid).json["id"]
    resp = [{"nome": "X Y", "telefone": "28911112222"}]
    hoje = agora().date().isoformat()
    assert b.get("/api/base").json["criancas"] == [] and b.get("/api/agora").json["presentes"] == []
    assert b.get(f"/api/relatorio?de={hoje}&ate={hoje}").json["kpis"]["visitas"] == 0
    for r in (b.get(f"/api/criancas/{cid}"), b.put(f"/api/criancas/{cid}", json={"nome": "Zé", "nascimento": "2020-05-05", "responsaveis": resp}),
              b.delete(f"/api/criancas/{cid}"), b.get(f"/fotos/crianca/{cid}"),
              b.put(f"/api/fotos/crianca/{cid}", data=jpeg()), da_entrada(b, cid, rid),
              da_saida(b, vid, **{"retirou_nome": "Alguém"}),
              b.post(f"/api/visitas/{vid}/cancelar", json={}),
              R(op(b, "crianca", {"nome": "Zé", "responsaveis": [{"id": rid, **resp[0]}]})), b.get(f"/termo/{cid}"),
              R(op(b, "cancelar", {"visita_id": vid})), b.get(f"/api/criancas/{cid}/termo-links"),
              b.put("/api/equipe/2", json={"nome": "X Y", "papel": "monitor", "ativo": False}),
              b.post("/api/equipe/2/senha", json={})):
        assert r.status_code == 404, getattr(r, 'request', r.json)
    b.delete(f"/api/fotos/crianca/{cid}")
    assert a.get(f"/fotos/crianca/{cid}").status_code == 200


# ── Acesso ──

def test_sem_login(app):
    c = app.test_client()
    assert c.get("/api/agora").status_code == 401 and c.get("/fotos/crianca/1").status_code == 401
    assert c.get("/").location == "/login" and c.get("/login").status_code == 200
    for p in ("/static/../server.py", "/static/..%2f.env", "/./.env", "/server.py"):
        assert c.get(p).status_code == 404, p


def test_papeis(monitor, entrar):
    for p in ("/api/relatorio", "/api/relatorio.xlsx", "/api/relatorio/visitas", "/api/equipe", "/api/plataforma/academias"):
        assert monitor.get(p).status_code == 403, p
    dono = entrar("dono")
    for p in ("/api/agora", "/api/base", "/api/relatorio", "/api/termo", "/api/qr.svg", "/fotos/crianca/1"):
        assert dono.get(p).status_code == 403, p        # quem administra a plataforma não vê criança


def test_bloqueio_de_senha(app):
    c = app.test_client()
    st = [c.post("/api/login", json={"login": "monitor1", "senha": "errada"}).status_code for _ in range(5)]
    assert st == [401] * 4 + [429]
    assert c.post("/api/login", json={"login": "monitor1", "senha": "senha-de-teste"}).status_code == 429


def test_colaborador_do_convite_a_desativacao(gestor, entrar, app):
    r = gestor.post("/api/equipe", json={"nome": "Maria Silva", "login": " Maria.Silva ", "papel": "monitor"}).json
    assert r["login"] == "maria.silva"
    assert gestor.post("/api/equipe", json={"nome": "Outra", "login": "maria.silva", "papel": "monitor"}).status_code == 409
    m = entrar("maria.silva", r["senha"])
    assert m.get("/api/agora").json["trocar_senha"] is True
    assert m.post("/api/senha", json={"nova": "curta"}).status_code == 400
    assert m.post("/api/senha", json={"nova": "minha-senha-nova"}).status_code == 200
    assert m.get("/api/agora").status_code == 200
    gestor.put(f"/api/equipe/{r['id']}", json={"nome": "Maria Silva", "papel": "monitor", "ativo": False})
    assert m.get("/api/agora").status_code == 401       # vale na hora
    assert app.test_client().post("/api/login", json={"login": "maria.silva", "senha": "minha-senha-nova"}).status_code == 403
    assert gestor.put("/api/equipe/1", json={"nome": "Eu", "papel": "monitor", "ativo": True}).status_code == 400


def test_plataforma_cria_e_suspende(entrar):
    dono, g1 = entrar("dono"), entrar("gestor1")
    r = dono.post("/api/plataforma/academias", json={"nome": "Nova Fit", "gestor": "Paulo Dias", "login": "paulo@fit.com"}).json
    p = entrar("paulo@fit.com", r["senha"])
    assert p.get("/api/eu").json["academia"] == "Nova Fit"
    dono.put("/api/plataforma/academias/1", json={"ativa": False})
    assert g1.get("/api/agora").json["suspensa"] is True
    dono.put("/api/plataforma/academias/1", json={"ativa": True})
    assert g1.get("/api/agora").status_code == 200
    n = dono.post("/api/plataforma/academias", json={"nome": "Falha", "gestor": "Paulo", "login": "gestor1"})
    assert n.status_code == 409 and "Falha" not in str(dono.get("/api/plataforma/academias").json)


def test_origem_estranha_nao_grava(monitor):
    assert monitor.post("/api/sair", json={}, headers={"Origin": "https://malicioso.com"}).status_code == 403


# ── Relatório ──

def test_relatorio_e_planilha(gestor, nova):
    cid, rid = nova(gestor, '=HYPERLINK("http://x")')
    ag = agora()
    vid = da_entrada(gestor, cid, rid, em=campo(ag - timedelta(minutes=1))).json["id"]
    da_saida(gestor, vid, **{"retirou_id": rid})
    de, ate = (ag - timedelta(days=6)).date(), ag.date()
    r = gestor.get(f"/api/relatorio?de={de}&ate={ate}").json
    assert r["kpis"]["visitas"] == 1 and r["novas"] == 1 and r["anterior"] is None and len(r["serie"]) == 7
    v = gestor.get(f"/api/relatorio/visitas?de={de}&ate={ate}").json
    assert v["total"] == 1 and v["visitas"][0]["entrada_por"] == "gestor Alfa"
    x = gestor.get(f"/api/relatorio.xlsx?de={de}&ate={ate}")
    wb = load_workbook(io.BytesIO(x.data))
    assert wb.sheetnames == ["Resumo", "Visitas", "Crianças"]
    assert wb["Visitas"]["A2"].value.startswith("=HYPER") and wb["Visitas"]["A2"].data_type == "s"
    assert gestor.get(f"/api/relatorio?de={ate}&ate={de}").status_code == 400
    assert gestor.get("/api/relatorio?de=2020-01-01&ate=2026-01-01").status_code == 400
    assert gestor.get("/api/relatorio?de=x").status_code == 400


def test_comparacao_e_quem_sumiu(gestor, nova):
    cid, rid = nova(gestor)
    ag = agora()
    with db.conexao() as c:
        for d in (60, 40, 30, 29):
            c.execute("INSERT INTO visita (academia_id, crianca_id, entrada_em, saida_em) VALUES (1,%s,%s,%s)",
                      (cid, ag - timedelta(days=d, hours=1), ag - timedelta(days=d, minutes=10)))
    r = gestor.get(f"/api/relatorio?de={(ag - timedelta(days=6)).date()}&ate={ag.date()}").json
    assert r["anterior"]["visitas"] == 0 and r["anterior"]["mesma_hora"] is True
    assert [s["id"] for s in r["sumiram"]] == [cid] and r["sumiram"][0]["responsavel"]["telefone"] == "28999990001"
