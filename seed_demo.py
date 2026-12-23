"""Cria (ou refaz) a academia de DEMONSTRAÇÃO, com gente inventada e 120 dias de movimento.
    python -X utf8 seed_demo.py
Só mexe na academia marcada como demonstração. Telefones no padrão (28) 90000-xxxx, que não existe:
clicar em "Chamar" durante uma apresentação não fala com ninguém."""
import os
import random
from datetime import datetime, time, timedelta

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from werkzeug.security import generate_password_hash

from app import config
from app.termo import montar
from app.util import agora, codigo_qr, senha_provisoria

CRIANCAS = """Alice Benedito;Arthur Queiroz;Aurora Falcão;Benício Prado;Bento Siqueira;Cecília Amorim;Clara Bastos;
Davi Monteiro;Eloá Peixoto;Enzo Tavares;Esther Vilela;Felipe Drummond;Gael Fontana;Giovanna Leal;Heitor Brandão;
Helena Couto;Henrique Salles;Isabela Rangel;Isis Camargo;João Lucas Paiva;Joaquim Serrano;Júlia Medina;Lara Bittencourt;
Laura Pacheco;Levi Guerra;Liz Coutinho;Lorena Assis;Lucas Mourão;Luísa Valadão;Manuela Ferraz;Maria Flor Nogueira;
Matteo Rossi;Miguel Toledo;Nicolas Arruda;Noah Bragança;Olívia Sampaio;Pedro Caetano;Pietra Lobato;Ravi Menezes;
Samuel Teles;Sofia Vasques;Theo Macedo;Valentina Rios;Vicente Barreto;Yasmin Portela;Zoe Carneiro""".replace("\n", "").split(";")
MAES = "Ana Paula;Bruna;Camila;Daniela;Fernanda;Gabriela;Juliana;Larissa;Mariana;Patrícia;Renata;Tatiane;Vanessa".split(";")
PAIS = "André;Bruno;Carlos;Diego;Eduardo;Fábio;Gustavo;Leandro;Marcelo;Rafael;Rodrigo;Thiago;Vinícius".split(";")
# Irmãos: (nome, posição do irmão mais velho na lista acima)
IRMAOS = [("Theodora Benedito", 0), ("Benjamin Falcão", 2), ("Catarina Barreto", 43), ("Martim Brandão", 14), ("Rafaela Brandão", 14)]
ALERTAS = {3: "Alergia a amendoim", 11: "Usa bombinha, está na mochila", 24: "Intolerância à lactose"}
PESO_HORA = {8: 5, 9: 4, 10: 3, 11: 1, 14: 1, 15: 2, 16: 3, 17: 6, 18: 10, 19: 8, 20: 2}


def cpf_demo(n):
    """Número só para a demonstração: começa em 000.000 e passa na conta dos dígitos."""
    d = f"{n:09d}"
    for t in (9, 10):
        d += str(sum(int(x) * (t + 1 - i) for i, x in enumerate(d)) * 10 % 11 % 10)
    return d


def main():
    rnd, ag = random.Random(20261223), agora()
    senha = os.getenv("DEMO_SENHA") or senha_provisoria()
    with psycopg.connect(**config.conexao(), row_factory=dict_row) as conn:
        q = lambda s, p=(): conn.execute(s, p)
        novo = lambda s, p: q(s + " RETURNING id", p).fetchone()["id"]
        a = q("SELECT id FROM academia WHERE demo ORDER BY id LIMIT 1").fetchone()
        aid = a["id"] if a else novo("INSERT INTO academia (nome, demo, capacidade, idade_min_meses, modo, codigo) "
                                     "VALUES (%s, true, 25, 24, 'hibrido', %s)",
                                     ("Academia Demonstração", codigo_qr()))
        for t in ("visita", "vinculo", "foto", "responsavel", "crianca"):
            q(f"DELETE FROM {t} WHERE academia_id = %s", (aid,))
        equipe = []
        for nome, login, papel in (("Gestor Demonstração", "demo.gestor", "gestor"),
                                   ("Paula Recreadora", "demo.equipe", "monitor")):
            equipe.append(q("""INSERT INTO usuario (academia_id, nome, login, senha_hash, papel, trocar_senha)
                VALUES (%s,%s,%s,%s,%s,false) ON CONFLICT (login) DO UPDATE SET senha_hash = excluded.senha_hash,
                ativo = true, trocar_senha = false, versao = usuario.versao + 1, tentativas = 0, bloqueado_ate = NULL
                WHERE usuario.academia_id = excluded.academia_id RETURNING id""",
                            (aid, nome, login, generate_password_hash(senha), papel)).fetchone()["id"])

        criancas, tel, termo = [], 0, montar(None, "Academia Demonstração", 24, 120)
        for i, nome in enumerate(CRIANCAS + [n for n, _ in IRMAOS]):
            sobrenome = nome.split()[-1]
            criado = ag - timedelta(days=rnd.choice([130] * 4 + [rnd.randint(3, 80)]))
            resp = criancas[IRMAOS[i - len(CRIANCAS)][1]]["resp"] if i >= len(CRIANCAS) else []
            for lista, par in ((MAES, "Mãe"), (PAIS, "Pai"))[:: rnd.choice([1, -1])][: 0 if resp else 1 if rnd.random() < .45 else 2]:
                tel += 1
                n = f"{rnd.choice(lista)} {sobrenome}"
                fone = f"2890000{tel:04d}"
                resp.append((novo("INSERT INTO responsavel (academia_id, nome, telefone, cpf, criado_em) VALUES (%s,%s,%s,%s,%s)",
                                  (aid, n, fone, cpf_demo(tel) if rnd.random() < .7 else None, criado)), n, par, fone))
            nasc = (ag - timedelta(days=rnd.randint(650, 3900))).date()
            cid = novo("INSERT INTO crianca (academia_id, nome, nascimento, alerta, criado_em, criado_por, conferido_em) "
                       "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                       (aid, nome, nasc, ALERTAS.get(i), criado, equipe[1], criado))
            if rnd.random() < .8:
                q("INSERT INTO aceite (academia_id, crianca_id, nome, telefone, parentesco, texto, origem, em) "
                  "VALUES (%s,%s,%s,%s,%s,%s,'qr',%s)", (aid, cid, resp[0][1], resp[0][3], resp[0][2], termo, criado))
            for o, r in enumerate(resp):
                q("INSERT INTO vinculo VALUES (%s,%s,%s,%s,%s)", (aid, cid, r[0], r[2], o))
            criancas.append({"id": cid, "resp": resp, "desde": criado.date(), "peso": rnd.choice([1, 2, 4, 7]),
                             "ate": ag.date() - timedelta(days=rnd.randint(24, 50)) if i % 9 == 4 else ag.date()})

        def visita(c, ini, fim):
            t, r = rnd.choice(c["resp"]), rnd.choice(c["resp"])
            fora = fim and rnd.random() < .012
            q("""INSERT INTO visita (academia_id, crianca_id, entrada_em, entrada_por, trouxe_id, trouxe_nome, saida_em,
                   saida_por, retirou_id, retirou_nome, retirou_autorizado) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
              (aid, c["id"], ini, equipe[1], t[0], t[1], fim, equipe[1] if fim else None,
               r[0] if fim and not fora else None, ("Sandra (vizinha)" if fora else r[1]) if fim else None,
               (not fora) if fim else None))

        total = 0
        for atras in range(120, -1, -1):
            dia = ag.date() - timedelta(days=atras)
            s = dia.weekday()
            if s == 6 or (dia.month, dia.day) in ((12, 25), (1, 1), (11, 2), (11, 15), (10, 12), (9, 7)):
                continue
            n = round({0: 17, 1: 19, 2: 18, 3: 16, 4: 12, 5: 8}[s] * rnd.uniform(.75, 1.2) * (1 + (120 - atras) / 500))
            livres = [c for c in criancas if c["desde"] <= dia <= c["ate"]]
            hoje = set()
            for _ in range(n):
                c = rnd.choices(livres, [x["peso"] for x in livres])[0]
                if c["id"] in hoje:
                    continue
                hoje.add(c["id"])
                horas = {8: 4, 9: 6, 10: 5, 11: 2} if s == 5 else PESO_HORA
                h = rnd.choices(list(horas), list(horas.values()))[0]
                ini = datetime.combine(dia, time(h, rnd.randint(0, 59), rnd.randint(0, 59)), config.FUSO)
                fim = ini + timedelta(minutes=max(12, min(170, rnd.gauss(68, 26))))
                if fim < ag - timedelta(minutes=5):
                    visita(c, ini, fim)
                    total += 1
        # Quem está lá agora, para a tela principal nunca aparecer vazia na apresentação.
        dentro = [c for c in criancas if c["ate"] == ag.date() and c["id"] not in hoje]
        juntos = [c for c in dentro if c in (criancas[2], criancas[len(CRIANCAS) + 1])]        # dois irmãos, para mostrar a saída junta
        for c, m in zip(juntos + rnd.sample([c for c in dentro if c not in juntos], 7 - len(juntos)), (64, 64, 131, 47, 33, 18, 4)):
            ini = max(ag - timedelta(minutes=m), datetime.combine(ag.date(), time(0, 1), config.FUSO))
            visita(c, min(ini, ag), None)
        q("UPDATE crianca SET nao_pode_buscar = 'Marcos, tio. A mãe pediu em 10/12' WHERE id = %s", (criancas[2]["id"],))
        # Duas famílias que acabaram de ler o QR code da porta e estão chegando no balcão.
        for nome, resp, fone, par in (("Antonella Freire", "Priscila Freire", "28900009001", "Mãe"),
                                      ("Caio Freire", None, None, None), ("Bernardo Pires", "Otávio Pires", "28900009002", "Pai")):
            cid = novo("INSERT INTO crianca (academia_id, nome, nascimento, origem, criado_em) VALUES (%s,%s,%s,'qr',%s)",
                       (aid, nome, (ag - timedelta(days=rnd.randint(700, 2500))).date(), ag - timedelta(minutes=3)))
            if resp:
                atual = (novo("INSERT INTO responsavel (academia_id, nome, telefone) VALUES (%s,%s,%s)", (aid, resp, fone)), resp, fone, par)
            q("INSERT INTO vinculo VALUES (%s,%s,%s,%s,0)", (aid, cid, atual[0], atual[3]))
            q("INSERT INTO aceite (academia_id, crianca_id, nome, telefone, parentesco, texto, origem) "
              "VALUES (%s,%s,%s,%s,%s,%s,'qr')", (aid, cid, atual[1], atual[2], atual[3], termo))
        semana, sabado = [["08:00", "22:00"]], [["08:00", "12:00"]]
        q("UPDATE academia SET versao_base = versao_base + 1, horarios = %s WHERE id = %s",
          (Jsonb([semana] * 5 + [sabado, []]), aid))
    print(f"[OK] Demonstração pronta: {len(CRIANCAS) + len(IRMAOS)} crianças, {total} visitas.\n"
          f"     Gestor: demo.gestor   Equipe: demo.equipe   Senha: {senha}")


if __name__ == "__main__":
    main()
