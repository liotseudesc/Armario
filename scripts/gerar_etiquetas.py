"""
Gera um PDF (A4) de etiquetas com QR code. O QR guarda só o ID (ex.: IOTM5),
que é o que o leitor/Raspberry usa na conferência.

Exemplos:
  python scripts/gerar_etiquetas.py                       # todos do inventario_inicial.json
  python scripts/gerar_etiquetas.py IOTM5 IOTP3           # só alguns
  python scripts/gerar_etiquetas.py "IOTA0=Servo SG90"    # item novo, cadastrado no painel
  python scripts/gerar_etiquetas.py --csv inventario.csv  # CSV baixado do painel (aba Inventário)
"""
import argparse
import csv
import json
from pathlib import Path

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

RAIZ = Path(__file__).resolve().parent.parent
COLS, LINHAS = 5, 8
MARGEM = 8 * mm


def carregar(args):
    if args.csv:
        with open(args.csv, encoding="utf-8-sig") as f:
            itens = {r["ID"]: r["Item"] for r in csv.DictReader(f, delimiter=";")}
    else:
        dados = json.loads((RAIZ / "dados" / "inventario_inicial.json").read_text(encoding="utf-8"))
        itens = {i: d["nome"] for i, d in dados.items()}
    if not args.ids:
        return list(itens.items())
    saida = []
    for x in args.ids:
        if "=" in x:
            i, n = x.split("=", 1)
            saida.append((i.strip().upper(), n.strip()))
        else:
            saida.append((x.upper(), itens.get(x.upper(), "")))
    return saida


def quebrar(c, texto, largura, fonte, tam):
    palavras, linhas, atual = texto.split(), [], ""
    for p in palavras:
        teste = (atual + " " + p).strip()
        if c.stringWidth(teste, fonte, tam) <= largura:
            atual = teste
        else:
            linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    return linhas[:2]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--csv")
    ap.add_argument("--saida", default=str(RAIZ / "etiquetas.pdf"))
    args = ap.parse_args()
    itens = carregar(args)

    larg, alt = A4
    w = (larg - 2 * MARGEM) / COLS
    h = (alt - 2 * MARGEM) / LINHAS
    c = canvas.Canvas(args.saida, pagesize=A4)
    for n, (id_item, nome) in enumerate(itens):
        pos = n % (COLS * LINHAS)
        if n and pos == 0:
            c.showPage()
        x = MARGEM + (pos % COLS) * w
        y = alt - MARGEM - (pos // COLS + 1) * h
        c.setDash(1, 2)
        c.rect(x, y, w, h)
        c.setDash()
        lado = h - 14 * mm
        qr = QrCodeWidget(id_item)
        b = qr.getBounds()
        d = Drawing(lado, lado, transform=[lado / (b[2] - b[0]), 0, 0, lado / (b[3] - b[1]), 0, 0])
        d.add(qr)
        renderPDF.draw(d, c, x + (w - lado) / 2, y + 11 * mm)
        c.setFont("Helvetica-Bold", 9)
        c.drawCentredString(x + w / 2, y + 7.5 * mm, id_item)
        c.setFont("Helvetica", 6.5)
        for k, linha in enumerate(quebrar(c, nome, w - 4 * mm, "Helvetica", 6.5)):
            c.drawCentredString(x + w / 2, y + 4.5 * mm - k * 2.6 * mm, linha)
    c.save()
    print(f"{len(itens)} etiquetas em {args.saida}")


if __name__ == "__main__":
    main()
