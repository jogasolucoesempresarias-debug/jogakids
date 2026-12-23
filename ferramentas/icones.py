"""Gera os ícones do app a partir da marca JOGA (mesmos pontos do joga-mark.svg)."""
from pathlib import Path
from PIL import Image, ImageDraw

def icone(lado, saida, margem=0.17):
    s = lado * 4
    img = Image.new("RGB", (s, s), "#13171E")
    d = ImageDraw.Draw(img)
    k = s * (1 - 2 * margem) / 100
    p = lambda x, y: (s * margem + x * k, s * margem + y * k)
    def linha(pts, cor, larg):
        pts = [p(*q) for q in pts]
        d.line(pts, fill=cor, width=round(larg * k))
        for x, y in pts:
            r = larg * k / 2
            d.ellipse((x - r, y - r, x + r, y + r), fill=cor)
    hexa = [(50, 6), (88, 28), (88, 72), (50, 94), (12, 72), (12, 28)]
    d.polygon([p(*q) for q in hexa], fill="#F5F2EC")
    linha(hexa + hexa[:1], "#F5F2EC", 9)
    linha([(18, 72), (33, 55), (45, 62), (65, 39)], "#F4A52A", 8.5)
    d.polygon([p(77, 24), p(73, 47), p(55, 32)], fill="#F4A52A")
    img.resize((lado, lado), Image.LANCZOS).save(saida)

raiz = Path(__file__).resolve().parent.parent / "static"
icone(192, raiz / "icone-192.png"); icone(512, raiz / "icone-512.png"); icone(180, raiz / "icone-apple.png")
