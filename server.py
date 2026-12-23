"""Sobe o JOGA Kids.  python -X utf8 server.py  ->  http://localhost:5095"""
import os

from app import config, criar_app, db, esquema

app = criar_app()

if __name__ == "__main__":
    with db.conexao() as conn:      # versão nova pode trazer coluna nova; sem banco, sai com erro e o Swarm tenta de novo
        esquema.aplicar(conn)
    porta = int(os.getenv("PORT", "5095"))
    if config.EM_PRODUCAO:
        from waitress import serve
        print(f"[OK] {config.APP_NOME} na porta {porta}")
        serve(app, host="0.0.0.0", port=porta, threads=8)
    else:
        print(f"[OK] http://localhost:{porta}")
        app.run(host="127.0.0.1", port=porta, debug=os.getenv("DEBUG", "1") == "1")
