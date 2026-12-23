"""Os números do relatório, conferidos à mão."""
from datetime import date, datetime

from app import relatorio as R
from app.config import FUSO

SEG = date(2026, 12, 14)        # segunda-feira
AGORA = datetime(2026, 12, 23, 18, 0, tzinfo=FUSO)


def t(d, h, m=0):
    return datetime(2026, 12, d, h, m, tzinfo=FUSO)


def v(cid, ini, fim, aut=True, nasc=None):
    return {"id": cid, "crianca_id": cid, "nome": f"C{cid}", "nascimento": nasc, "apagada": False, "entrada_em": ini,
            "saida_em": fim, "retirou_autorizado": aut if fim else None}


def test_indicadores_e_pico():
    vs = [v(1, t(14, 18), t(14, 19)), v(2, t(14, 18, 30), t(14, 20)), v(3, t(14, 19), t(14, 19, 30), aut=False),
          v(1, t(15, 18), t(15, 20, 30))]
    k = R.indicadores(vs, 120, AGORA)
    assert (k["visitas"], k["criancas"], k["dias_com_movimento"]) == (4, 3, 2)
    assert k["media_min"] == round((60 + 90 + 30 + 150) / 4)
    # às 19h a criança 1 sai e a 3 entra: continuam duas, nunca três
    assert k["pico"] == {"criancas": 2, "quando": t(14, 18, 30).isoformat()}
    assert k["acima_limite"] == 1 and k["fora_da_lista"] == 1 and k["sem_saida"] == 0


def test_visita_aberta_de_hoje_conta_e_a_esquecida_nao():
    k = R.indicadores([v(1, t(23, 17), None), v(2, t(22, 17), None)], 120, AGORA)
    assert k["visitas"] == 2 and k["media_min"] is None and k["sem_saida"] == 1
    assert k["pico"]["criancas"] == 1


def test_sem_limite_configurado():
    assert R.indicadores([v(1, t(14, 8), t(14, 14))], None, AGORA)["acima_limite"] is None


def test_mapa_media_por_dia_com_movimento():
    # duas segundas; 18h teve 2 crianças numa e 1 na outra. Saída às 19h em ponto não conta a hora das 19.
    vs = [v(1, t(14, 18), t(14, 19)), v(2, t(14, 18, 10), t(14, 19, 10)), v(1, t(21, 18), t(21, 18, 50))]
    m = R.calcular(vs, SEG, date(2026, 12, 21), 120, AGORA)["mapa"]
    seg = m["linhas"][0]
    assert m["horas"] == [18, 19] and seg["dias"] == 2 and seg["valores"] == [1.5, 0.5]
    assert m["linhas"][1]["valores"] == [None, None]


def test_serie_preenche_dia_sem_visita_e_agrupa():
    vs = [v(1, t(14, 18), t(14, 19)), v(1, t(16, 18), t(16, 19))]
    r = R.calcular(vs, SEG, date(2026, 12, 16), 120, AGORA)
    assert [s["visitas"] for s in r["serie"]] == [1, 0, 1]
    r = R.calcular(vs, date(2026, 9, 1), date(2026, 12, 20), 120, AGORA)
    assert r["passo"] == "semana" and sum(s["visitas"] for s in r["serie"]) == 2
    r = R.calcular(vs, date(2026, 1, 1), date(2026, 12, 20), 120, AGORA)
    assert r["passo"] == "mes" and len(r["serie"]) == 12


def test_faixas_de_tempo_e_idade():
    vs = [v(1, t(14, 8), t(14, 8, 30), nasc=date(2023, 12, 15)), v(2, t(14, 8), t(14, 10)), v(3, t(14, 8), t(14, 8, 29))]
    r = R.calcular(vs, SEG, SEG, 120, AGORA)
    assert [x["visitas"] for x in r["tempos"]] == [1, 1, 0, 0, 1]
    assert r["idades"][0]["criancas"] == 1 and r["sem_idade"] == 2      # faz 3 anos só no dia seguinte


def test_periodo_vazio():
    r = R.calcular([], SEG, SEG, 120, AGORA)
    assert r["kpis"]["visitas"] == 0 and r["leitura"] == [] and r["mapa"]["horas"] == []


def test_duracao():
    assert [R.duracao(x) for x in (0, 59.6, 60, 125, None)] == ["0 min", "1h", "1h", "2h05", "–"]
