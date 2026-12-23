"""Relatórios do gestor: painel, lista de visitas e planilha."""
import io
from datetime import timedelta

from flask import Blueprint, g, jsonify, request, send_file
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from app import db, relatorio
from app.auth import exige, registrar
from app.cadastro import responsaveis_de
from app.util import Erro, agora, data, inteiro

bp = Blueprint("relatorio", __name__)
MAX_DIAS = 400
POR_PAGINA = 20
SUMIU_DIAS = 21


def _periodo():
    de = data(request.args.get("de"), "a data inicial", obrigatorio=True)
    ate = data(request.args.get("ate"), "a data final", obrigatorio=True)
    ate = min(ate, agora().date())
    if de > ate:
        raise Erro("A data inicial precisa ser antes da final, e não pode estar no futuro.")
    if (ate - de).days >= MAX_DIAS:
        raise Erro(f"Escolha um período de até {MAX_DIAS} dias.")
    return de, ate


def _visitas(conn, de, ate, antes_de=None):
    fim = relatorio.inicio_do_dia(ate + timedelta(days=1))
    return db.todos(conn, """
        SELECT v.id, v.crianca_id, c.nome, c.nascimento, c.apagada_em IS NOT NULL AS apagada, v.entrada_em,
               v.saida_em, v.trouxe_nome, v.retirou_nome, v.retirou_autorizado, v.obs, v.corrigida_em,
               ue.nome AS entrada_por, us.nome AS saida_por
          FROM visita v JOIN crianca c ON c.id = v.crianca_id
          LEFT JOIN usuario ue ON ue.id = v.entrada_por LEFT JOIN usuario us ON us.id = v.saida_por
         WHERE v.academia_id = %s AND v.cancelada_em IS NULL AND v.entrada_em >= %s AND v.entrada_em < %s
         ORDER BY v.entrada_em DESC""",
        (g.usuario["academia_id"], relatorio.inicio_do_dia(de), min(fim, antes_de) if antes_de else fim))


def _anterior(conn, de, ate, limite):
    """Mesmo número de dias logo antes. Se o período termina hoje, o anterior para na mesma hora: o dia
    de hoje pela metade não se compara com um dia inteiro. Sem histórico completo, não compara."""
    n = (ate - de).days + 1
    pde, pate = de - timedelta(days=n), de - timedelta(days=1)
    primeira = db.um(conn, "SELECT min(entrada_em) AS em FROM visita WHERE academia_id = %s AND cancelada_em IS NULL",
                     (g.usuario["academia_id"],))["em"]
    if not primeira or primeira.date() > pde:
        return None
    ag = agora()
    corte = ag - timedelta(days=n) if ate == ag.date() else None
    vs = _visitas(conn, pde, pate, corte)
    return {"de": pde.isoformat(), "ate": pate.isoformat(), "mesma_hora": bool(corte),
            **relatorio.indicadores(vs, limite, ag)}


def _novas(conn, de, ate):
    return db.um(conn, "SELECT count(*) AS n FROM crianca WHERE academia_id = %s AND criado_em >= %s AND criado_em < %s",
                 (g.usuario["academia_id"], relatorio.inicio_do_dia(de),
                  relatorio.inicio_do_dia(ate + timedelta(days=1))))["n"]


def _sumiram(conn):
    """Vinham (3 visitas ou mais em 120 dias) e não aparecem há 21 dias. Vale para HOJE, não para o período."""
    ac = g.usuario["academia_id"]
    linhas = db.todos(conn, """
        SELECT c.id, c.nome, count(*) AS visitas, max(v.entrada_em) AS ultima
          FROM visita v JOIN crianca c ON c.id = v.crianca_id
         WHERE v.academia_id = %s AND v.cancelada_em IS NULL AND c.apagada_em IS NULL
           AND v.entrada_em >= now() - interval '120 days'
         GROUP BY c.id HAVING count(*) >= 3 AND max(v.entrada_em) < now() - make_interval(days => %s)
         ORDER BY count(*) DESC, max(v.entrada_em) DESC LIMIT 50""", (ac, SUMIU_DIAS))
    resp = responsaveis_de(conn, ac, [l["id"] for l in linhas])
    return [{**l, "ultima": l["ultima"].isoformat(), "responsavel": (resp[l["id"]] or [None])[0]} for l in linhas]


@bp.get("/api/relatorio")
@exige("gestor")
def painel():
    de, ate = _periodo()
    limite = g.usuario["limite_min"]
    with db.conexao() as conn:
        r = relatorio.calcular(_visitas(conn, de, ate), de, ate, limite, agora())
        r["criancas"] = r["criancas"][:100]
        r.update(anterior=_anterior(conn, de, ate, limite), novas=_novas(conn, de, ate), sumiram=_sumiram(conn),
                 sumiu_dias=SUMIU_DIAS, limite_min=limite)
    return jsonify(ok=True, de=de.isoformat(), ate=ate.isoformat(), **r)


@bp.get("/api/relatorio/visitas")
@exige("gestor")
def lista():
    de, ate = _periodo()
    pagina = inteiro(request.args.get("pagina", 1), "a página", maximo=10_000)
    with db.conexao() as conn:
        vs = _visitas(conn, de, ate)
    parte = vs[(pagina - 1) * POR_PAGINA:pagina * POR_PAGINA]
    return jsonify(ok=True, total=len(vs), tem_mais=len(vs) > pagina * POR_PAGINA, visitas=[{
        "id": v["id"], "nome": v["nome"], "entrada_em": v["entrada_em"].isoformat(),
        "saida_em": v["saida_em"].isoformat() if v["saida_em"] else None, "trouxe_nome": v["trouxe_nome"],
        "retirou_nome": v["retirou_nome"], "retirou_autorizado": v["retirou_autorizado"], "obs": v["obs"],
        "entrada_por": v["entrada_por"], "saida_por": v["saida_por"], "corrigida": bool(v["corrigida_em"])}
        for v in parte])


def _aba(wb, titulo, cabecalho, linhas, larguras):
    ws = wb.create_sheet(titulo)
    for j, c in enumerate(cabecalho, 1):
        x = ws.cell(1, j, c)
        x.font, x.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="13171E")
        ws.column_dimensions[get_column_letter(j)].width = larguras[j - 1]
    for i, linha in enumerate(linhas, 2):
        for j, v in enumerate(linha, 1):
            if hasattr(v, "tzinfo"):
                v = v.replace(tzinfo=None, microsecond=0) if v.tzinfo else v
            x = ws.cell(i, j, v)
            if isinstance(v, str):
                x.data_type = "s"       # nome começando com "=" é texto, nunca fórmula
            elif hasattr(v, "hour"):
                x.number_format = "dd/mm/yyyy hh:mm"
            elif hasattr(v, "year"):
                x.number_format = "dd/mm/yyyy"
    ws.freeze_panes = "A2"
    if linhas:
        ws.auto_filter.ref = ws.dimensions
    return ws


@bp.get("/api/relatorio.xlsx")
@exige("gestor")
def planilha():
    de, ate = _periodo()
    limite = g.usuario["limite_min"]
    with db.conexao() as conn:
        vs = _visitas(conn, de, ate)
        r = relatorio.calcular(vs, de, ate, limite, agora())
        novas = _novas(conn, de, ate)
        registrar(conn, "relatorio_baixado", de=de.isoformat(), ate=ate.isoformat())
    k = r["kpis"]
    wb = Workbook()
    wb.remove(wb.active)
    _aba(wb, "Resumo", ["Indicador", "Valor"], [
        ("Academia", g.usuario["academia"]), ("De", de), ("Até", ate), ("Visitas", k["visitas"]),
        ("Crianças diferentes", k["criancas"]), ("Cadastros novos", novas),
        ("Tempo médio (min)", k["media_min"]), ("Pico de crianças ao mesmo tempo", k["pico"]["criancas"]),
        *([(f"Visitas acima de {relatorio.duracao(limite)}", k["acima_limite"])] if limite else []),
        ("Visitas sem saída registrada", k["sem_saida"]), ("Retiradas por pessoa fora do cadastro", k["fora_da_lista"]),
    ], [40, 28])
    _aba(wb, "Visitas", ["Criança", "Entrada", "Saída", "Tempo (min)", "Quem trouxe", "Quem retirou",
                         "Retirada", "Registrou a entrada", "Registrou a saída", "Observação"], [
        (v["nome"], v["entrada_em"], v["saida_em"],
         round(relatorio.minutos(v)) if v["saida_em"] else None, v["trouxe_nome"], v["retirou_nome"],
         {True: "No cadastro", False: "Fora do cadastro", None: None}[v["retirou_autorizado"]],
         v["entrada_por"], v["saida_por"], v["obs"]) for v in vs], [32, 18, 18, 12, 28, 28, 18, 24, 24, 40])
    _aba(wb, "Crianças", ["Criança", "Visitas", "Tempo médio (min)", "Tempo total (min)"], [
        (c["nome"], c["visitas"], c["media_min"], c["total_min"]) for c in r["criancas"]], [32, 10, 18, 18])
    saida = io.BytesIO()
    wb.save(saida)
    saida.seek(0)
    return send_file(saida, as_attachment=True, download_name=f"area-kids_{de}_a_{ate}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
