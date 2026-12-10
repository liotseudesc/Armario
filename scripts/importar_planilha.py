"""
Lê a planilha de materiais (material.xlsx) e gera:
  - dados/inventario_inicial.json  -> itens organizados por categoria
  - imagens/<ID>.jpg               -> foto de cada item (reduzida)

As fotos da planilha estão "dentro da célula" (recurso novo do Excel), que o
openpyxl não lê. Por isso o script abre o .xlsx como zip e segue o caminho
célula (vm) -> metadata -> richValue -> relationship -> xl/media/imageN.

Uso:
    python scripts/importar_planilha.py caminho/para/material.xlsx

Rode de novo sempre que a planilha mudar e depois use o botão
"Sincronizar com a planilha" no painel admin (aba Inventário).
"""
import argparse
import io
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import openpyxl
from PIL import Image, ImageOps

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from nucleo.config import (CATEGORIAS, ITEM_DISPONIVEL, ITEM_EMPRESTADO,  # noqa: E402
                           ITEM_INDISPONIVEL, ITEM_MANUTENCAO)

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "xlrd": "http://schemas.microsoft.com/office/spreadsheetml/2017/richdata",
    "rv": "http://schemas.microsoft.com/office/spreadsheetml/2017/richdata",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
LADO_MAX_FOTO = 480  # px


def mapa_imagens_por_celula(z: zipfile.ZipFile, planilha="xl/worksheets/sheet1.xml"):
    """Retorna {"D3": "xl/media/image1.jpeg", ...}."""
    nomes = set(z.namelist())
    if "xl/metadata.xml" not in nomes:
        return {}
    meta = ET.fromstring(z.read("xl/metadata.xml"))
    # vm (1-based) -> índice do richValue
    blocos = meta.findall(".//m:futureMetadata[@name='XLRICHVALUE']/m:bk", NS)
    vm_para_rv = [int(b.find(".//xlrd:rvb", NS).get("i")) for b in blocos]

    rvdata = ET.fromstring(z.read("xl/richData/rdrichvalue.xml"))
    rv_para_rel = [int(rv.find("rv:v", NS).text) for rv in rvdata.findall("rv:rv", NS)]

    rels_ordem = ET.fromstring(z.read("xl/richData/richValueRel.xml"))
    rel_ids = [r.get(f"{{{NS['r']}}}id") for r in rels_ordem]

    rels = ET.fromstring(z.read("xl/richData/_rels/richValueRel.xml.rels"))
    rid_para_arquivo = {
        r.get("Id"): "xl/" + r.get("Target").replace("../", "")
        for r in rels.findall("rel:Relationship", NS)
    }

    folha = ET.fromstring(z.read(planilha))
    resultado = {}
    for c in folha.iter(f"{{{NS['m']}}}c"):
        vm = c.get("vm")
        if vm is None:
            continue
        rv = vm_para_rv[int(vm) - 1]
        rid = rel_ids[rv_para_rel[rv]]
        resultado[c.get("r")] = rid_para_arquivo[rid]
    return resultado


def texto(v):
    if v is None:
        return ""
    return str(v).strip()


def limpar_item(nome, descricao, anotacao):
    """Converte as anotações informais da planilha em status do sistema."""
    status, responsavel, obs = ITEM_DISPONIVEL, "", ""

    m = re.search(r"\(\s*emprestad[ao]\s+([^)]+)\)", nome, re.I)
    if m:
        status, responsavel = ITEM_EMPRESTADO, m.group(1).strip()
        nome = nome.replace(m.group(0), "").strip()

    m = re.search(r"\(\s*em uso (?:no|na|em)\s+([^)]+)\)", nome, re.I)
    if m:
        status, obs = ITEM_INDISPONIVEL, f"Em uso no {m.group(1).strip()}"
        nome = nome.replace(m.group(0), "").strip()

    m = re.search(r"\(\s*emprestad[ao]\s*\?\s*\)", descricao, re.I)
    if m:
        status = ITEM_INDISPONIVEL
        obs = "Conferir: a planilha marca este item como '(emprestada?)'"
        descricao = descricao.replace(m.group(0), "").strip()

    m = re.search(r"\s*-?\s*TESTAR\s*$", descricao)
    if m:
        status, obs = ITEM_MANUTENCAO, "Precisa ser testado antes de emprestar"
        descricao = descricao[: m.start()].strip()

    if anotacao:  # coluna sem título ao lado da imagem (ex.: "Leo")
        status, responsavel = ITEM_EMPRESTADO, anotacao.strip().title()

    return nome, descricao, status, responsavel, obs


def foto_quadrada(img: Image.Image) -> Image.Image:
    """Encaixa a foto num quadrado (sem cortar) para os cartões ficarem alinhados."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    return ImageOps.pad(img, (LADO_MAX_FOTO, LADO_MAX_FOTO), color=(240, 242, 246))


def salvar_foto(z, caminho_zip, destino: Path):
    img = foto_quadrada(Image.open(io.BytesIO(z.read(caminho_zip))))
    img.save(destino, "JPEG", quality=78, optimize=True)


def importar(caminho_xlsx: Path, raiz: Path):
    wb = openpyxl.load_workbook(caminho_xlsx, data_only=True)
    ws = wb.worksheets[0]
    z = zipfile.ZipFile(caminho_xlsx)
    fotos = mapa_imagens_por_celula(z)

    pasta_img = raiz / "imagens"
    pasta_img.mkdir(exist_ok=True)

    # Cada bloco de categoria começa numa linha de título (nome da categoria)
    # seguida de uma linha "ID | Produto | Descricao | Imagem".
    blocos = []  # (linha_titulo, coluna_inicial, categoria)
    for linha in ws.iter_rows():
        for cel in linha:
            if texto(cel.value) in CATEGORIAS:
                blocos.append((cel.row, cel.column, texto(cel.value)))

    itens = {}
    for linha_titulo, col, categoria in blocos:
        r = linha_titulo + 2
        while True:
            id_item = texto(ws.cell(r, col).value)
            if not id_item or texto(ws.cell(r, col).value) == "ID" or id_item in CATEGORIAS:
                break
            nome = texto(ws.cell(r, col + 1).value)
            if nome:  # linhas só com ID são vagas reservadas: ignora
                descricao = texto(ws.cell(r, col + 2).value)
                anotacao = texto(ws.cell(r, col + 4).value)
                nome, descricao, status, resp, obs = limpar_item(nome, descricao, anotacao)
                item = {
                    "id": id_item,
                    "nome": nome,
                    "descricao": "" if descricao == "-" else descricao,
                    "categoria": categoria,
                    "status": status,
                    "responsavel": resp,
                    "observacao": obs,
                    "imagem": "",
                }
                ref_foto = ws.cell(r, col + 3).coordinate
                if ref_foto in fotos:
                    arq = f"{id_item}.jpg"
                    salvar_foto(z, fotos[ref_foto], pasta_img / arq)
                    item["imagem"] = arq
                itens[id_item] = item
            r += 1

    (raiz / "dados").mkdir(exist_ok=True)
    saida = raiz / "dados" / "inventario_inicial.json"
    saida.write_text(json.dumps(itens, ensure_ascii=False, indent=2), encoding="utf-8")
    return itens


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("planilha", type=Path)
    ap.add_argument("--raiz", type=Path, default=RAIZ, help="pasta do projeto")
    a = ap.parse_args()
    itens = importar(a.planilha, a.raiz)
    print(f"{len(itens)} itens importados.")
    for cat in CATEGORIAS:
        doc = [i for i in itens.values() if i["categoria"] == cat]
        com_foto = sum(1 for i in doc if i["imagem"])
        print(f"  {cat:<14} {len(doc):>3} itens ({com_foto} com foto)")
    alertas = [i for i in itens.values() if i["status"] != ITEM_DISPONIVEL]
    if alertas:
        print("\nItens que NÃO entram como disponíveis (confira no painel):")
        for i in alertas:
            extra = i["responsavel"] or i["observacao"]
            print(f"  {i['id']:<9} {i['nome']:<32} -> {i['status']} ({extra})")


if __name__ == "__main__":
    main()
