"""Testes das regras de empréstimo usando o banco local (não precisa de Firebase).
Rode com:  python -m pytest -q
"""
import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from nucleo import servicos as sv  # noqa: E402
from nucleo.auth import autenticar, gerar_hash  # noqa: E402
from nucleo.banco import BancoLocal  # noqa: E402
from nucleo.config import (ITEM_DISPONIVEL, ITEM_EMPRESTADO,  # noqa: E402
                           ITEM_MANUTENCAO, PED_APROVADO, PED_DEVOLVIDO,
                           PED_RECUSADO)


@pytest.fixture
def banco(tmp_path):
    b = BancoLocal(tmp_path / "banco.json")
    itens = json.loads((RAIZ / "dados" / "inventario_inicial.json").read_text(encoding="utf-8"))
    sv.sincronizar_inventario(b, itens)
    return b


def dados_pessoa(**extra):
    d = {"nome": "Ana Teste", "matricula": "2021001", "email": "ana@edu.udesc.br",
         "vinculo": "Aluno(a) de graduação", "finalidade": "TCC",
         "data_retirada": sv.hoje(), "data_devolucao": sv.hoje() + timedelta(days=7)}
    d.update(extra)
    return d


def test_fluxo_completo(banco):
    prot = sv.criar_solicitacao(banco, ["IOTM0", "IOTPOT0"], dados_pessoa())
    # item fica "em análise" e não pode ser pedido de novo
    with pytest.raises(sv.ErroRegra):
        sv.criar_solicitacao(banco, ["IOTM0"], dados_pessoa(matricula="999"))
    # consulta exige matrícula certa
    assert sv.consultar_solicitacao(banco, prot.lower(), "2021001")["protocolo"] == prot
    assert sv.consultar_solicitacao(banco, prot, "errada") is None

    sv.aprovar(banco, prot, "Bolsista")
    inv = sv.carregar_inventario(banco)
    assert inv["IOTM0"]["status"] == ITEM_EMPRESTADO and inv["IOTM0"]["responsavel"] == "Ana Teste"
    with pytest.raises(sv.ErroRegra):  # aprovar duas vezes
        sv.aprovar(banco, prot, "Coordenadora")

    # devolução parcial, um item vai para manutenção
    assert sv.registrar_devolucao(banco, prot, ["IOTM0"], "Bolsista", "pino torto", ["IOTM0"]) is False
    assert sv.carregar_inventario(banco)["IOTM0"]["status"] == ITEM_MANUTENCAO
    assert banco.get(f"solicitacoes/{prot}/status") == PED_APROVADO
    assert sv.registrar_devolucao(banco, prot, ["IOTPOT0"], "Bolsista") is True
    assert banco.get(f"solicitacoes/{prot}/status") == PED_DEVOLVIDO
    item = sv.carregar_inventario(banco)["IOTPOT0"]
    assert item["status"] == ITEM_DISPONIVEL and "responsavel" not in item


def test_recusa_e_cancelamento(banco):
    p1 = sv.criar_solicitacao(banco, ["IOTP1"], dados_pessoa())
    with pytest.raises(sv.ErroRegra):
        sv.recusar(banco, p1, "Coord", "  ")
    sv.recusar(banco, p1, "Coord", "Item reservado para a aula")
    assert banco.get(f"solicitacoes/{p1}/status") == PED_RECUSADO
    # item volta a ficar pedível
    p2 = sv.criar_solicitacao(banco, ["IOTP1"], dados_pessoa())
    sv.cancelar_solicitacao(banco, p2, "2021001")
    sv.criar_solicitacao(banco, ["IOTP1"], dados_pessoa())


def test_validacoes(banco):
    with pytest.raises(sv.ErroRegra):
        sv.criar_solicitacao(banco, [], dados_pessoa())
    with pytest.raises(sv.ErroRegra):
        sv.criar_solicitacao(banco, ["IOTM9"], dados_pessoa())  # emprestado ao Leo na planilha
    with pytest.raises(sv.ErroRegra):
        sv.criar_solicitacao(banco, ["IOTM1"], dados_pessoa(email="sem-arroba"))
    with pytest.raises(sv.ErroRegra):
        sv.criar_solicitacao(banco, ["IOTM1"], dados_pessoa(data_devolucao=sv.hoje() + timedelta(days=400)))


def test_presencial_e_liberar(banco):
    prot = sv.emprestimo_presencial(banco, ["IOTC1"], {"nome": "Beto", "matricula": "1",
                                    "data_devolucao": sv.hoje()}, "Bolsista")
    assert banco.get(f"solicitacoes/{prot}/status") == PED_APROVADO
    sv.liberar_item(banco, "IOTM9", "Bolsista")  # o do Leo, sem pedido no sistema
    assert sv.carregar_inventario(banco)["IOTM9"]["status"] == ITEM_DISPONIVEL
    with pytest.raises(sv.ErroRegra):
        sv.liberar_item(banco, "IOTC1", "Bolsista")  # tem pedido: devolve pelo pedido


def test_proximo_id_nao_confunde_prefixos(banco):
    inv = sv.carregar_inventario(banco)
    assert sv.proximo_id(inv, "Sensores") == "IOTP9"
    assert sv.proximo_id(inv, "Potência") == "IOTPOT8"
    assert sv.proximo_id(inv, "Atuadores") == "IOTA0"


def test_conferencia(banco):
    assert sv.bipar(banco, "IOTM0")[0] is False  # sem conferência aberta
    sv.iniciar_conferencia(banco, "Bolsista")
    assert sv.bipar(banco, "iotm0")[0]
    assert sv.bipar(banco, "https://exemplo/item?id=IOTPOT1")[1].startswith("IOTPOT1")
    assert sv.bipar(banco, "XYZ")[0] is False
    rel = sv.finalizar_conferencia(banco, "Bolsista")
    assert rel["encontrados"] == 2
    # itens emprestados não contam como "sumidos"
    assert "IOTM9" in [i["id"] for i in rel["fora_emprestados"]]
    assert "IOTM9" not in [i["id"] for i in rel["faltando"]]
    assert sv.conferencia_atual(banco) is None


def test_sincronizar_preserva_status(banco):
    prot = sv.criar_solicitacao(banco, ["IOTM1"], dados_pessoa())
    sv.aprovar(banco, prot, "B")
    planilha = json.loads((RAIZ / "dados" / "inventario_inicial.json").read_text(encoding="utf-8"))
    planilha["IOTM1"]["nome"] = "YP-05 (novo nome)"
    planilha["IOTM1"]["categoria"] = "Sensores"
    r = sv.sincronizar_inventario(banco, planilha)
    item = sv.carregar_inventario(banco)["IOTM1"]
    assert r["atualizados"] == 1 and item["categoria"] == "Sensores"
    assert item["nome"] == "YP-05"  # nome do banco é preservado
    assert item["status"] == ITEM_EMPRESTADO


def test_senha():
    admins = {"bolsista": {"nome": "Clidenor", "senha_hash": gerar_hash("s3nha")}}
    assert autenticar(admins, "Bolsista ", "s3nha")["nome"] == "Clidenor"
    assert autenticar(admins, "bolsista", "errada") is None
    assert autenticar(admins, "ninguem", "s3nha") is None


def test_dados_da_versao_antiga(tmp_path):
    """O Firebase já tinha dados do app antigo: não pode quebrar."""
    b = BancoLocal(tmp_path / "antigo.json")
    b.set("inventario", {"IOTM0": {"nome": "Esp 32 Cam", "status": "disponivel", "categoria": "modulo",
                                   "responsavel": "liotse"},
                         "IOTPOT1": {"nome": "Fonte", "categoria": "potencia"},
                         "abc": {"status": "emprestado", "responsavel": "Leo"}})
    b.set("solicitacoes", {"-Nxyz": {"aluno": "Fulano", "cpf": "1", "status_pedido": "pendente",
                                     "id_item": "IOTM0"}})
    inv = sv.carregar_inventario(b)
    assert inv["abc"]["nome"] == "abc" and inv["IOTM0"]["status"] == ITEM_DISPONIVEL
    assert sv.carregar_solicitacoes(b) == {}
    itens = json.loads((RAIZ / "dados" / "inventario_inicial.json").read_text(encoding="utf-8"))
    sv.sincronizar_inventario(b, itens)
    inv = sv.carregar_inventario(b)
    assert inv["IOTM0"]["categoria"] == "Módulos" and inv["IOTPOT1"]["categoria"] == "Potência"
    assert inv["IOTM0"]["nome"] == "Esp 32 Cam" and not inv["IOTM0"].get("responsavel")
    assert inv["IOTM0"]["imagem"] == "IOTM0.jpg" and inv["abc"]["responsavel"] == "Leo"
    prot = sv.criar_solicitacao(b, ["IOTM0"], dados_pessoa())
    sv.aprovar(b, prot, "B")
