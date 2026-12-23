"""JOGA Kids: controle de entrada e saída da área kids."""
import hashlib
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, Response, g, jsonify, redirect, render_template, request
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from app import config, db
from app.util import Erro

RAIZ = Path(__file__).resolve().parent.parent
ESTATICOS = RAIZ / "static"


def _versao() -> str:
    """Muda quando qualquer arquivo da tela muda: é o que faz o app instalado se atualizar."""
    h = hashlib.sha256()
    for pasta in (ESTATICOS, RAIZ / "templates"):
        for f in sorted(p for p in pasta.rglob("*") if p.is_file()):
            h.update(f.read_bytes())
    return h.hexdigest()[:10]


def criar_app() -> Flask:
    app = Flask(__name__, static_folder=str(ESTATICOS), static_url_path="/static",
                template_folder=str(RAIZ / "templates"))
    app.secret_key = config.secret_key()
    app.config.update(
        SESSION_COOKIE_NAME="joga_kids",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=config.EM_PRODUCAO,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=14),
        MAX_CONTENT_LENGTH=3 * 1024 * 1024,
    )
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    if config.EM_PRODUCAO:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    from app import auth, cadastro, gestao, lote, relatorio_rotas, termo, visitas
    for m in (auth, cadastro, visitas, lote, relatorio_rotas, gestao, termo):
        app.register_blueprint(m.bp)

    versao = {"v": _versao()}

    @app.before_request
    def _antes():
        g.usuario = None
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origem = request.headers.get("Origin")
            if origem and urlsplit(origem).netloc != request.host:
                raise Erro("Origem não permitida.", 403)
        if request.path.startswith(("/api/", "/fotos/")) or request.path in ("/", "/cartaz") \
                or request.path.startswith("/termo/"):
            auth.carregar_usuario()

    @app.after_request
    def _cabecalhos(r):
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers.setdefault("Referrer-Policy", "same-origin")
        r.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
        r.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if config.EM_PRODUCAO:
            r.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.path.startswith("/api/"):
            r.headers["Cache-Control"] = "no-store"
        return r

    @app.errorhandler(Erro)
    def _erro(e):
        return jsonify(ok=False, erro=e.mensagem, **e.extra), e.status

    @app.errorhandler(HTTPException)
    def _http(e):
        if request.path.startswith("/api/"):
            msg = {404: "Não encontrado.", 413: "Arquivo grande demais."}.get(e.code, "Pedido inválido.")
            return jsonify(ok=False, erro=msg), e.code
        return e

    @app.errorhandler(Exception)
    def _falha(e):
        app.logger.exception("Falha em %s %s", request.method, request.path)
        return jsonify(ok=False, erro="Algo deu errado aqui. Tente de novo em instantes."), 500

    def _pagina(nome):
        if app.debug:
            versao["v"] = _versao()
        r = Response(render_template(nome, v=versao["v"], app_nome=config.APP_NOME))
        r.headers["Cache-Control"] = "no-cache"
        return r

    @app.get("/")
    def inicio():
        return _pagina("app.html") if g.usuario else redirect("/login")

    @app.get("/login")
    def pagina_login():
        return _pagina("login.html")

    @app.get("/q/<codigo>")
    @app.get("/t/<codigo>")
    def pagina_publica(codigo):
        r = _pagina("publico.html")
        r.headers["Referrer-Policy"] = "no-referrer"
        return r

    @app.get("/sw.js")
    def sw():
        r = Response(render_template("sw.js", v=versao["v"]), mimetype="application/javascript")
        r.headers["Cache-Control"] = "no-cache"
        return r

    @app.get("/manifest.webmanifest")
    def manifesto():
        r = jsonify(
            name=config.APP_NOME, short_name=config.APP_NOME, lang="pt-BR", id="/", start_url="/", scope="/",
            description="Entrada e saída da área kids", display="standalone",
            background_color="#F5F2EC", theme_color="#13171E",
            icons=[{"src": "/static/icone-192.png", "sizes": "192x192", "type": "image/png"},
                   {"src": "/static/icone-512.png", "sizes": "512x512", "type": "image/png"},
                   {"src": "/static/icone-512.png", "sizes": "512x512", "type": "image/png",
                    "purpose": "maskable"}])
        r.mimetype = "application/manifest+json"
        return r

    @app.get("/health")
    def health():
        with db.conexao() as conn:
            conn.execute("SELECT 1")
        return jsonify(ok=True)

    return app
