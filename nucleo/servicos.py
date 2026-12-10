"""
Regras de negócio do empréstimo. Não depende do Streamlit, então dá para
testar com `python -m pytest` (ver pasta tests/).
"""
import re
import secrets
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .config import (CATEGORIAS, FUSO, ITEM_DISPONIVEL, ITEM_EMPRESTADO,
                     ITEM_INDISPONIVEL, ITEM_MANUTENCAO, PED_APROVADO, PED_CANCELADO,
                     PED_DEVOLVIDO, PED_PENDENTE, PED_RECUSADO,
                     PRAZO_MAXIMO_DIAS)


class ErroRegra(Exception):
    """Erro de validação que deve ser mostrado ao usuário."""


# ---------------------------------------------------------------- utilidades
def agora() -> datetime:
    return datetime.now(ZoneInfo(FUSO))


def agora_str() -> str:
    return agora().strftime("%Y-%m-%d %H:%M")


def hoje() -> date:
    return agora().date()


def fmt_data(iso: str) -> str:
    """'2026-12-10' ou '2026-12-10 14:30' -> '10/12/2026' ou '10/12/2026 14:30'."""
    if not iso:
        return "-"
    try:
        if len(iso) > 10:
            return datetime.strptime(iso, "%Y-%m-%d %H:%M").strftime("%d/%m/%Y %H:%M")
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return iso


def ordem_id(id_item: str):
    """Ordenação natural: IOTM2 antes de IOTM10."""
    m = re.match(r"([A-Z]+)(\d+)$", id_item)
    return (m.group(1), int(m.group(2))) if m else (id_item, 0)


def _norm(txt: str) -> str:
    return re.sub(r"\s+", "", (txt or "")).upper()


# ---------------------------------------------------------------- inventário
def _como_dict(valor) -> dict:
    """O Firebase devolve lista quando as chaves são 0, 1, 2...; normaliza para dict."""
    if isinstance(valor, list):
        return {str(i): v for i, v in enumerate(valor) if v is not None}
    return valor if isinstance(valor, dict) else {}


def _sem_acento(txt: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", txt or "") if unicodedata.category(c) != "Mn").lower()


def _categoria_canonica(cat: str) -> str:
    """'modulo', 'modulos', 'potencia'... (app antigo) -> 'Módulos', 'Potência'..."""
    alvo = _sem_acento(cat).strip().rstrip("s")
    for nome in CATEGORIAS:
        if _sem_acento(nome).rstrip("s") == alvo:
            return nome
    return cat


def carregar_inventario(banco) -> dict:
    """Garante os campos mínimos mesmo em itens antigos, gravados pela versão anterior do app."""
    inv = {}
    for chave, item in _como_dict(banco.get("inventario")).items():
        if not isinstance(item, dict):
            continue
        item = dict(item, id=chave)
        item.setdefault("nome", chave)
        item["categoria"] = _categoria_canonica(item.get("categoria", ""))
        if item.get("status") not in (ITEM_DISPONIVEL, ITEM_EMPRESTADO, ITEM_MANUTENCAO, ITEM_INDISPONIVEL):
            item["status"] = ITEM_DISPONIVEL
        inv[chave] = item
    return inv


def carregar_solicitacoes(banco) -> dict:
    """Ignora pedidos no formato antigo (sem protocolo/status)."""
    return {k: s for k, s in _como_dict(banco.get("solicitacoes")).items()
            if isinstance(s, dict) and s.get("protocolo") == k and s.get("status")
            and isinstance(s.get("itens"), list)}


def itens_em_analise(solicitacoes: dict) -> dict:
    """{id_item: protocolo} dos itens que estão num pedido pendente."""
    res = {}
    for prot, s in solicitacoes.items():
        if s.get("status") == PED_PENDENTE:
            for i in s.get("itens") or []:
                res[i] = prot
    return res


def pode_solicitar(item: dict, em_analise: dict) -> bool:
    return item.get("status") == ITEM_DISPONIVEL and item["id"] not in em_analise


def sincronizar_inventario(banco, itens_planilha: dict) -> dict:
    """
    Junta o inventário gerado da planilha com o do banco.
    - Item que não existe no banco: entra como veio.
    - Item que já existe: o banco manda no NOME, no STATUS e em quem está com ele.
      Só a categoria e a foto são atualizadas, e a descrição se estiver vazia.
      "Com quem" é limpo nos itens disponíveis (o app antigo gravava "liotse").
    """
    atual = carregar_inventario(banco)
    novos, atualizados = 0, 0
    campos = {}
    for id_item, item in itens_planilha.items():
        if id_item not in atual:
            campos[id_item] = item
            novos += 1
            continue
        no_banco = atual[id_item]
        mudou = {k: item[k] for k in ("categoria", "imagem")
                 if item.get(k) and item[k] != no_banco.get(k)}
        if item.get("descricao") and not no_banco.get("descricao"):
            mudou["descricao"] = item["descricao"]
        if no_banco.get("status") != ITEM_EMPRESTADO and no_banco.get("responsavel"):
            mudou["responsavel"] = None
        for k, v in mudou.items():
            campos[f"{id_item}/{k}"] = v
        atualizados += bool(mudou)
    if campos:
        banco.update("inventario", campos)
    return {"novos": novos, "atualizados": atualizados}


def proximo_id(inventario: dict, categoria: str) -> str:
    prefixo = CATEGORIAS[categoria]["prefixo"]
    padrao = re.compile(rf"^{prefixo}(\d+)$")  # ^IOTP(\d+)$ não casa com IOTPOT3
    nums = [int(m.group(1)) for i in inventario if (m := padrao.match(i))]
    return f"{prefixo}{max(nums) + 1 if nums else 0}"


def salvar_item(banco, item: dict):
    if not item.get("nome", "").strip():
        raise ErroRegra("O item precisa de um nome.")
    if item.get("categoria") not in CATEGORIAS:
        raise ErroRegra("Categoria inválida.")
    banco.set(f"inventario/{item['id']}", item)


def excluir_item(banco, id_item: str):
    item = banco.get(f"inventario/{id_item}")
    if not item:
        return
    if item.get("status") == ITEM_EMPRESTADO:
        raise ErroRegra("Não dá para excluir um item que está emprestado.")
    em_analise = itens_em_analise(carregar_solicitacoes(banco))
    if id_item in em_analise:
        raise ErroRegra(f"O item está no pedido pendente {em_analise[id_item]}.")
    banco.delete(f"inventario/{id_item}")
    banco.delete(f"imagens_extra/{id_item}")


# ---------------------------------------------------------------- pedidos
_ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem 0/O, 1/I


def gerar_protocolo(banco) -> str:
    while True:
        prot = "".join(secrets.choice(_ALFABETO) for _ in range(6))
        if banco.get(f"solicitacoes/{prot}") is None:
            return prot


def _validar_dados_pessoa(dados: dict, exigir_email=True):
    obrig = {"nome": "nome", "matricula": "matrícula"}
    if exigir_email:
        obrig["email"] = "e-mail"
    faltando = [rotulo for campo, rotulo in obrig.items() if not str(dados.get(campo, "")).strip()]
    if faltando:
        raise ErroRegra("Preencha: " + ", ".join(faltando) + ".")
    email = str(dados.get("email", "")).strip()
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ErroRegra("E-mail inválido.")


def _validar_itens(banco, itens: list) -> dict:
    if not itens:
        raise ErroRegra("Escolha pelo menos um item.")
    inv = carregar_inventario(banco)
    em_analise = itens_em_analise(carregar_solicitacoes(banco))
    problemas = []
    for i in itens:
        if i not in inv:
            problemas.append(f"{i} (não existe mais)")
        elif not pode_solicitar(inv[i], em_analise):
            problemas.append(f"{inv[i]['nome']} ({i})")
    if problemas:
        raise ErroRegra("Estes itens não estão mais disponíveis: " + "; ".join(problemas)
                        + ". Remova-os da lista e tente de novo.")
    return inv


def criar_solicitacao(banco, itens: list, dados: dict) -> str:
    """
    dados: nome, matricula, email, telefone, vinculo, finalidade,
           data_retirada (date), data_devolucao (date)
    Retorna o protocolo.
    """
    _validar_dados_pessoa(dados)
    if not str(dados.get("finalidade", "")).strip():
        raise ErroRegra("Conte para que o material será usado.")
    retirada, devolucao = dados["data_retirada"], dados["data_devolucao"]
    if retirada < hoje():
        raise ErroRegra("A data de retirada não pode estar no passado.")
    if devolucao < retirada:
        raise ErroRegra("A devolução tem que ser depois da retirada.")
    if (devolucao - retirada).days > PRAZO_MAXIMO_DIAS:
        raise ErroRegra(f"O prazo máximo é de {PRAZO_MAXIMO_DIAS} dias. "
                        "Para mais tempo, fale com a coordenação.")
    inv = _validar_itens(banco, itens)

    prot = gerar_protocolo(banco)
    banco.set(f"solicitacoes/{prot}", {
        "protocolo": prot,
        "status": PED_PENDENTE,
        "itens": list(itens),
        "itens_nomes": {i: inv[i]["nome"] for i in itens},
        "nome": dados["nome"].strip(),
        "matricula": dados["matricula"].strip(),
        "email": dados["email"].strip().lower(),
        "telefone": str(dados.get("telefone", "")).strip(),
        "vinculo": dados.get("vinculo", ""),
        "finalidade": dados["finalidade"].strip(),
        "data_retirada": retirada.isoformat(),
        "data_devolucao_prevista": devolucao.isoformat(),
        "criado_em": agora_str(),
    })
    return prot


def consultar_solicitacao(banco, protocolo: str, matricula: str):
    """Só devolve o pedido se a matrícula bater (evita bisbilhotar pedidos alheios)."""
    prot = _norm(protocolo)
    if not prot or "/" in prot:
        return None
    s = banco.get(f"solicitacoes/{prot}")
    if s and _norm(s.get("matricula")) == _norm(matricula):
        return s
    return None


def cancelar_solicitacao(banco, protocolo: str, matricula: str):
    s = consultar_solicitacao(banco, protocolo, matricula)
    if not s:
        raise ErroRegra("Pedido não encontrado.")
    if s["status"] != PED_PENDENTE:
        raise ErroRegra("Só é possível cancelar pedidos que ainda estão aguardando análise.")
    banco.update(f"solicitacoes/{s['protocolo']}", {"status": PED_CANCELADO, "cancelado_em": agora_str()})


def aprovar(banco, protocolo: str, admin: str, observacao: str = ""):
    s = banco.get(f"solicitacoes/{protocolo}")
    if not s or s["status"] != PED_PENDENTE:
        raise ErroRegra("Este pedido já foi analisado por outra pessoa. Atualize a página.")
    inv = carregar_inventario(banco)
    indisponiveis = [i for i in s["itens"] if inv.get(i, {}).get("status") != ITEM_DISPONIVEL]
    if indisponiveis:
        raise ErroRegra("Itens que deixaram de estar disponíveis: " + ", ".join(indisponiveis)
                        + ". Recuse o pedido ou libere esses itens no inventário.")
    campos = {
        f"solicitacoes/{protocolo}/status": PED_APROVADO,
        f"solicitacoes/{protocolo}/avaliado_por": admin,
        f"solicitacoes/{protocolo}/avaliado_em": agora_str(),
        f"solicitacoes/{protocolo}/observacao_admin": observacao.strip(),
    }
    for i in s["itens"]:
        campos[f"inventario/{i}/status"] = ITEM_EMPRESTADO
        campos[f"inventario/{i}/responsavel"] = s["nome"]
        campos[f"inventario/{i}/protocolo"] = protocolo
        campos[f"inventario/{i}/devolucao_prevista"] = s["data_devolucao_prevista"]
    banco.update("", campos)  # tudo numa escrita só (atômico no Firebase)


def recusar(banco, protocolo: str, admin: str, justificativa: str):
    if not justificativa.strip():
        raise ErroRegra("Escreva o motivo da recusa: o solicitante vai ver essa mensagem.")
    s = banco.get(f"solicitacoes/{protocolo}")
    if not s or s["status"] != PED_PENDENTE:
        raise ErroRegra("Este pedido já foi analisado por outra pessoa. Atualize a página.")
    banco.update(f"solicitacoes/{protocolo}", {
        "status": PED_RECUSADO,
        "avaliado_por": admin,
        "avaliado_em": agora_str(),
        "justificativa": justificativa.strip(),
    })


def emprestimo_presencial(banco, itens: list, dados: dict, admin: str) -> str:
    """Quando a pessoa aparece no laboratório: cria o pedido já aprovado."""
    _validar_dados_pessoa(dados, exigir_email=False)
    _validar_itens(banco, itens)
    if dados["data_devolucao"] < hoje():
        raise ErroRegra("A devolução prevista não pode estar no passado.")
    # cria o registro direto (sem as validações do formulário público)
    inv = carregar_inventario(banco)
    prot = gerar_protocolo(banco)
    banco.set(f"solicitacoes/{prot}", {
        "protocolo": prot,
        "status": PED_PENDENTE,
        "itens": list(itens),
        "itens_nomes": {i: inv[i]["nome"] for i in itens},
        "nome": dados["nome"].strip(),
        "matricula": dados["matricula"].strip(),
        "email": str(dados.get("email", "")).strip().lower(),
        "telefone": str(dados.get("telefone", "")).strip(),
        "vinculo": dados.get("vinculo", ""),
        "finalidade": str(dados.get("finalidade", "")).strip() or "Empréstimo presencial",
        "data_retirada": hoje().isoformat(),
        "data_devolucao_prevista": dados["data_devolucao"].isoformat(),
        "criado_em": agora_str(),
        "presencial": True,
    })
    aprovar(banco, prot, admin, "Registrado presencialmente")
    return prot


def registrar_devolucao(banco, protocolo: str, itens_devolvidos: list, admin: str,
                        observacao: str = "", para_manutencao: list = ()):
    """Devolução total ou parcial. Itens em `para_manutencao` voltam como 'em manutenção'."""
    s = banco.get(f"solicitacoes/{protocolo}")
    if not s or s["status"] != PED_APROVADO:
        raise ErroRegra("Este empréstimo não está ativo.")
    if not itens_devolvidos:
        raise ErroRegra("Marque os itens que foram devolvidos.")
    ja = s.get("devolvidos") or {}
    campos = {}
    for i in itens_devolvidos:
        if i not in s["itens"] or i in ja:
            continue
        campos[f"solicitacoes/{protocolo}/devolvidos/{i}"] = {
            "em": agora_str(), "recebido_por": admin,
            "manutencao": i in para_manutencao,
        }
        campos[f"inventario/{i}/status"] = ITEM_MANUTENCAO if i in para_manutencao else ITEM_DISPONIVEL
        campos[f"inventario/{i}/responsavel"] = None
        campos[f"inventario/{i}/protocolo"] = None
        campos[f"inventario/{i}/devolucao_prevista"] = None
        if i in para_manutencao and observacao.strip():
            campos[f"inventario/{i}/observacao"] = f"Voltou do pedido {protocolo}: {observacao.strip()}"
    restantes = set(s["itens"]) - set(ja) - set(itens_devolvidos)
    if not restantes:
        campos[f"solicitacoes/{protocolo}/status"] = PED_DEVOLVIDO
        campos[f"solicitacoes/{protocolo}/devolvido_em"] = agora_str()
    if observacao.strip():
        anterior = s.get("observacao_devolucao", "")
        campos[f"solicitacoes/{protocolo}/observacao_devolucao"] = (
            (anterior + "\n" if anterior else "") + f"[{agora_str()} {admin}] {observacao.strip()}")
    banco.update("", campos)
    return not restantes


def liberar_item(banco, id_item: str, admin: str):
    """Para itens marcados como emprestados fora do sistema (ex.: vindos da planilha)."""
    item = banco.get(f"inventario/{id_item}")
    if not item:
        raise ErroRegra("Item não encontrado.")
    if item.get("protocolo"):
        raise ErroRegra(f"Este item faz parte do pedido {item['protocolo']}: registre a devolução por lá.")
    banco.update(f"inventario/{id_item}", {
        "status": ITEM_DISPONIVEL, "responsavel": None, "devolucao_prevista": None,
        "observacao": f"Liberado por {admin} em {agora_str()}",
    })


def esta_atrasado(s: dict) -> bool:
    return (s.get("status") == PED_APROVADO
            and s.get("data_devolucao_prevista", "9999") < hoje().isoformat())


def dias_ate(iso: str) -> int:
    return (date.fromisoformat(iso) - hoje()).days


# ---------------------------------------------------------------- conferência
def conferencia_atual(banco):
    return banco.get("auditoria_atual")


def iniciar_conferencia(banco, admin: str):
    banco.set("auditoria_atual", {"inicio": agora_str(), "por": admin})


def bipar(banco, codigo: str):
    """Marca um item como encontrado. Aceita o ID puro ou um texto que o contenha
    (ex.: QR code com URL). Retorna (ok, mensagem)."""
    if not conferencia_atual(banco):
        return False, "Nenhuma conferência em andamento. Clique em 'Iniciar conferência'."
    inv = carregar_inventario(banco)
    cod = _norm(codigo)
    id_item = cod if cod in inv else next(
        (i for i in sorted(inv, key=len, reverse=True) if re.search(rf"(^|[^A-Z0-9]){i}($|[^A-Z0-9])", cod)), None)
    if not id_item:
        return False, f"Código '{codigo}' não está cadastrado."
    banco.set(f"auditoria_atual/conferidos/{id_item}", agora_str())
    return True, f"{id_item} — {inv[id_item]['nome']}"


def finalizar_conferencia(banco, admin: str) -> dict:
    atual = conferencia_atual(banco)
    if not atual:
        raise ErroRegra("Nenhuma conferência em andamento.")
    inv = carregar_inventario(banco)
    conferidos = atual.get("conferidos") or {}
    emprestados = [i for i, it in inv.items() if it.get("status") == ITEM_EMPRESTADO and i not in conferidos]
    esperados = [i for i in inv if i not in emprestados]
    faltando = [{"id": i, "nome": inv[i]["nome"]} for i in sorted(esperados, key=ordem_id) if i not in conferidos]
    encontrados = len(esperados) - len(faltando)
    relatorio = {
        "inicio": atual.get("inicio"),
        "fim": agora_str(),
        "iniciada_por": atual.get("por"),
        "finalizada_por": admin,
        "total_esperado": len(esperados),
        "encontrados": encontrados,
        "faltando": faltando,
        "fora_emprestados": [{"id": i, "nome": inv[i]["nome"], "com": inv[i].get("responsavel", "")}
                             for i in sorted(emprestados, key=ordem_id)],
        "aproveitamento": round(100 * encontrados / len(esperados), 1) if esperados else 100.0,
    }
    banco.push("historico_auditorias", relatorio)
    banco.delete("auditoria_atual")
    return relatorio
