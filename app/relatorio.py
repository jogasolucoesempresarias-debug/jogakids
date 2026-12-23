"""As contas do relatório. Sem banco e sem tela, para dar para testar cada número.

Réguas:
- a visita conta no dia da ENTRADA; visita cancelada nunca entra (o SQL já tira);
- tempo médio e faixas de tempo: só visitas com saída registrada;
- visita aberta HOJE conta como presente até agora; visita aberta de OUTRO dia (esqueceram a saída)
  conta como visita, mas fica fora do pico e do mapa de horários, porque não se sabe quando acabou.
"""
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from app.config import FUSO

SEMANA = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
FAIXAS = [("Até 30 min", 0, 30), ("30 min a 1h", 30, 60), ("1h a 1h30", 60, 90), ("1h30 a 2h", 90, 120),
          ("Mais de 2h", 120, None)]
IDADES = [("0 a 2 anos", 0, 2), ("3 a 5 anos", 3, 5), ("6 a 8 anos", 6, 8), ("9 a 12 anos", 9, 12),
          ("13 anos ou mais", 13, None)]


def minutos(v):
    return (v["saida_em"] - v["entrada_em"]).total_seconds() / 60 if v["saida_em"] else None


def idade(nasc: date, em: date) -> int:
    return em.year - nasc.year - ((em.month, em.day) < (nasc.month, nasc.day))


def _fim(v, agora):
    """Até quando a criança esteve presente; None = não dá para saber."""
    if v["saida_em"]:
        return v["saida_em"]
    return agora if v["entrada_em"].date() == agora.date() else None


def pico(visitas, agora):
    """Maior número de crianças ao mesmo tempo, e quando começou."""
    eventos = []
    for v in visitas:
        fim = _fim(v, agora)
        if fim:
            eventos += [(v["entrada_em"], 1), (fim, -1)]
    eventos.sort(key=lambda e: (e[0], e[1]))     # no mesmo instante, quem sai conta antes de quem entra
    n = maior = 0
    quando = None
    for em, d in eventos:
        n += d
        if n > maior:
            maior, quando = n, em
    return {"criancas": maior, "quando": quando.isoformat() if quando else None}


def _por_periodo(visitas, de, ate):
    dias = (ate - de).days + 1
    passo = "dia" if dias <= 62 else "semana" if dias <= 190 else "mes"

    def chave(d):
        if passo == "dia":
            return d
        return d - timedelta(days=d.weekday()) if passo == "semana" else d.replace(day=1)

    baldes, d = {}, de
    while d <= ate:
        baldes.setdefault(chave(d), [0, []])
        d += timedelta(days=1)
    for v in visitas:
        b = baldes[chave(v["entrada_em"].date())]
        b[0] += 1
        m = minutos(v)
        if m is not None:
            b[1].append(m)
    return passo, [{"dia": k.isoformat(), "visitas": n, "media_min": round(sum(t) / len(t)) if t else None}
                   for k, (n, t) in baldes.items()]


def _mapa(visitas, agora):
    """Crianças que passaram por cada hora, na média dos dias daquele dia da semana COM movimento."""
    dias = defaultdict(set)
    soma = defaultdict(int)
    for v in visitas:
        ini, fim = v["entrada_em"], _fim(v, agora)
        dias[ini.weekday()].add(ini.date())
        if not fim:
            continue
        h = ini.replace(minute=0, second=0, microsecond=0)
        primeira = True
        while primeira or h < fim:
            soma[(h.weekday(), h.hour)] += 1
            dias[h.weekday()].add(h.date())
            h += timedelta(hours=1)
            primeira = False
    if not soma:
        return {"horas": [], "linhas": []}
    horas = range(min(h for _, h in soma), max(h for _, h in soma) + 1)
    return {"horas": list(horas), "linhas": [
        {"dia": SEMANA[s], "dias": len(dias[s]),
         "valores": [round(soma[(s, h)] / len(dias[s]), 1) if dias[s] else None for h in horas]}
        for s in range(7)]}


def _faixa(valor, faixas):
    for i, (_, ini, fim) in enumerate(faixas):
        if fim is None or valor < fim:
            return i
    return len(faixas) - 1


def indicadores(visitas, limite, agora):
    tempos = [m for m in map(minutos, visitas) if m is not None]
    return {
        "visitas": len(visitas),
        "criancas": len({v["crianca_id"] for v in visitas}),
        "media_min": round(sum(tempos) / len(tempos)) if tempos else None,
        "pico": pico(visitas, agora),
        "acima_limite": sum(m > limite for m in tempos) if limite else None,
        "sem_saida": sum(_fim(v, agora) is None for v in visitas),
        "fora_da_lista": sum(v["retirou_autorizado"] is False for v in visitas),
        "dias_com_movimento": len({v["entrada_em"].date() for v in visitas}),
    }


def calcular(visitas, de, ate, limite, agora):
    kpis = indicadores(visitas, limite, agora)
    passo, serie = _por_periodo(visitas, de, ate)
    tempos = [m for m in map(minutos, visitas) if m is not None]
    faixas = [0] * len(FAIXAS)
    for m in tempos:
        faixas[_faixa(m, FAIXAS)] += 1

    por_crianca = {}
    for v in visitas:
        c = por_crianca.setdefault(v["crianca_id"], {
            "id": v["crianca_id"], "nome": v["nome"], "nascimento": v["nascimento"], "visitas": 0, "t": [],
            "ultima": v["entrada_em"], "apagada": v["apagada"]})
        c["visitas"] += 1
        c["ultima"] = max(c["ultima"], v["entrada_em"])
        m = minutos(v)
        if m is not None:
            c["t"].append(m)
    idades, sem_idade = [0] * len(IDADES), 0
    for c in por_crianca.values():
        if c["nascimento"] is None:
            sem_idade += 1
            continue
        a = idade(c["nascimento"], min(ate, agora.date()))
        idades[next((i for i, (_, x, y) in enumerate(IDADES) if y is None or a <= y))] += 1
    mapa = _mapa(visitas, agora)
    return {
        "kpis": kpis, "passo": passo, "serie": serie, "mapa": mapa,
        "tempos": [{"rotulo": r, "visitas": n} for (r, *_), n in zip(FAIXAS, faixas)],
        "idades": [{"rotulo": r, "criancas": n} for (r, *_), n in zip(IDADES, idades)], "sem_idade": sem_idade,
        "criancas": sorted(({
            "id": None if c["apagada"] else c["id"], "nome": c["nome"], "visitas": c["visitas"],
            "media_min": round(sum(c["t"]) / len(c["t"])) if c["t"] else None, "total_min": round(sum(c["t"])),
            "ultima": c["ultima"].isoformat()} for c in por_crianca.values()),
            key=lambda c: (-c["visitas"], c["nome"])),
        "leitura": leitura(kpis, mapa, limite),
    }


def leitura(k, mapa, limite):
    """O relatório em até três frases, para quem não vai abrir gráfico nenhum."""
    if not k["visitas"]:
        return []
    f = []
    melhor = max(((v or 0, l["dia"], h) for l in mapa["linhas"] for h, v in zip(mapa["horas"], l["valores"])),
                 default=None)
    if melhor and melhor[0] > 0 and k["dias_com_movimento"] >= 5:
        dia = melhor[1].lower() + ("-feira" if melhor[1] not in ("Sábado", "Domingo") else "")
        n = f"{melhor[0]:g}".replace(".", ",")
        f.append(f"O horário mais cheio é {dia}, das {melhor[2]}h às {melhor[2] + 1}h, com {n} "
                 f"criança{'s' if melhor[0] >= 2 else ''} em média.")
    if limite and k["acima_limite"]:
        n = k["acima_limite"]
        f.append(f"{n} visita{'s passaram' if n > 1 else ' passou'} do limite de {duracao(limite)}.")
    if k["sem_saida"]:
        n = k["sem_saida"]
        f.append(f"{n} visita{'s ficaram' if n > 1 else ' ficou'} sem registro de saída.")
    if k["fora_da_lista"]:
        n = k["fora_da_lista"]
        f.append(f"{n} retirada{'s foram feitas' if n > 1 else ' foi feita'} por pessoa fora do cadastro.")
    return f


def duracao(m):
    if m is None:
        return "–"
    h, r = divmod(round(m), 60)
    return f"{h}h{r:02d}" if h and r else f"{h}h" if h else f"{r} min"


def inicio_do_dia(d: date) -> datetime:
    return datetime.combine(d, time.min, FUSO)
