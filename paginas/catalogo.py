"""Página pública: catálogo por categoria + carrinho + formulário de pedido."""
from datetime import timedelta

import streamlit as st

from nucleo import interface as ui
from nucleo import servicos as sv
from nucleo.config import CATEGORIAS, PRAZO_MAXIMO_DIAS, VINCULOS
from nucleo.notificacao import enviar_telegram, mensagem_novo_pedido

ui.estilo()
banco = ui.banco()
NOME_PROJETO = ui.segredo("app", "nome_projeto", "Armário IoT")

if "cesta" not in st.session_state:
    st.session_state.cesta = []

inventario = sv.carregar_inventario(banco)
solicitacoes = sv.carregar_solicitacoes(banco)
em_analise = sv.itens_em_analise(solicitacoes)

# remove da cesta o que deixou de estar disponível desde que foi adicionado
st.session_state.cesta = [i for i in st.session_state.cesta
                          if i in inventario and sv.pode_solicitar(inventario[i], em_analise)]


# ---------------------------------------------------------------- formulário
@st.dialog("Finalizar pedido de empréstimo", width="large")
def formulario_pedido():
    st.markdown("**Itens escolhidos:** " + ", ".join(
        f"{inventario[i]['nome']} (`{i}`)" for i in st.session_state.cesta))
    with st.form("form_pedido", border=False):
        c1, c2 = st.columns(2)
        nome = c1.text_input("Nome completo *")
        matricula = c2.text_input("Matrícula (ou SIAPE) *",
                                  help="Vai servir, junto com o protocolo, para você acompanhar o pedido.")
        email = c1.text_input("E-mail *", placeholder="voce@edu.udesc.br")
        telefone = c2.text_input("Telefone / WhatsApp", placeholder="(47) 9 9999-9999")
        vinculo = st.selectbox("Vínculo com a UDESC *", VINCULOS)
        finalidade = st.text_area("Para que você vai usar o material? *",
                                  placeholder="Ex.: protótipo do TCC sobre monitoramento de temperatura")
        c3, c4 = st.columns(2)
        retirada = c3.date_input("Quero retirar em *", value=sv.hoje(), min_value=sv.hoje(),
                                 format="DD/MM/YYYY")
        devolucao = c4.date_input("Devolvo até *", value=sv.hoje() + timedelta(days=7),
                                  min_value=sv.hoje(),
                                  max_value=sv.hoje() + timedelta(days=PRAZO_MAXIMO_DIAS + 30),
                                  format="DD/MM/YYYY")
        aceite = st.checkbox("Comprometo-me a devolver o material no prazo e nas mesmas condições.")
        enviar = st.form_submit_button("Enviar pedido", type="primary", width="stretch")

    if enviar:
        if not aceite:
            st.error("Marque o termo de compromisso para continuar.")
            return
        try:
            prot = sv.criar_solicitacao(banco, st.session_state.cesta, {
                "nome": nome, "matricula": matricula, "email": email, "telefone": telefone,
                "vinculo": vinculo, "finalidade": finalidade,
                "data_retirada": retirada, "data_devolucao": devolucao,
            })
        except sv.ErroRegra as e:
            st.error(str(e))
            return
        pedido = banco.get(f"solicitacoes/{prot}")
        url = ui.segredo("app", "url", "")
        enviar_telegram(ui.segredo("telegram", "token"), ui.segredo("telegram", "chat_id"),
                        mensagem_novo_pedido(pedido, url.rstrip("/") + "/admin" if url else ""))
        st.session_state.cesta = []
        st.session_state.ultimo_protocolo = prot
        st.session_state.ultima_matricula = matricula.strip()
        st.rerun()


# ---------------------------------------------------------------- barra lateral
with st.sidebar:
    st.header("🧺 Seu pedido")
    if not st.session_state.cesta:
        st.caption("Nenhum item escolhido. Clique em **Adicionar** nos materiais ao lado.")
    for i in list(st.session_state.cesta):
        c1, c2 = st.columns([5, 1], vertical_alignment="center")
        c1.markdown(f"**{inventario[i]['nome']}**  \n`{i}`")
        if c2.button("✕", key=f"rm_{i}", help="Remover"):
            st.session_state.cesta.remove(i)
            st.rerun()
    if st.session_state.cesta:
        if st.button(f"Fazer pedido ({len(st.session_state.cesta)})", type="primary",
                     width="stretch"):
            formulario_pedido()
        if st.button("Esvaziar", width="stretch"):
            st.session_state.cesta = []
            st.rerun()
    st.divider()
    st.page_link("paginas/meu_pedido.py", label="Já fez um pedido? Acompanhe aqui", icon="🔎")


# ---------------------------------------------------------------- cabeçalho
st.title(f"📦 {NOME_PROJETO}")
st.write("Veja os materiais do projeto, escolha o que precisa e envie o pedido. "
         "A bolsista ou a coordenação vai analisar e você acompanha pelo número de protocolo.")
ui.aviso_modo_local()

if prot := st.session_state.pop("ultimo_protocolo", None):
    mat = st.session_state.get("ultima_matricula", "")
    st.success(f"### Pedido enviado! Protocolo: `{prot}`\n"
               "Anote o protocolo. Para ver se foi aprovado, use a página **Acompanhar meu pedido** "
               "com o protocolo e a sua matrícula.", icon="✅")
    st.session_state.prefill = {"protocolo": prot, "matricula": mat}
    st.page_link("paginas/meu_pedido.py", label="Acompanhar este pedido", icon="🔎")
    st.balloons()

if not inventario:
    st.warning("O inventário ainda está vazio. Peça para a administração carregar os itens.")
    st.stop()

c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
busca = c1.text_input("🔍 Buscar", placeholder="Raspberry, sensor, fonte, IOTM5...").strip().lower()
so_disponiveis = c2.toggle("Só disponíveis", value=False)


def combina(item):
    if so_disponiveis and not sv.pode_solicitar(item, em_analise):
        return False
    if not busca:
        return True
    return busca in " ".join([item["id"], item["nome"], item.get("descricao", "")]).lower()


por_categoria = {cat: sorted((it for it in inventario.values() if it.get("categoria") == cat and combina(it)),
                             key=lambda it: (len(it["id"]), it["id"]))
                 for cat in CATEGORIAS}

abas = st.tabs([f"{d['icone']} {cat} ({len(por_categoria[cat])})" for cat, d in CATEGORIAS.items()])
COLUNAS = 4
for aba, cat in zip(abas, CATEGORIAS):
    with aba:
        itens = por_categoria[cat]
        if not itens:
            st.caption("Nenhum item nesta categoria" + (" com esse filtro." if busca or so_disponiveis else "."))
            continue
        for inicio in range(0, len(itens), COLUNAS):
            cols = st.columns(COLUNAS)
            for col, item in zip(cols, itens[inicio:inicio + COLUNAS]):
                with col.container(border=True):
                    img = ui.foto(item)
                    if img is not None:
                        st.image(img)
                    else:
                        st.markdown("<div style='height:120px;display:flex;align-items:center;"
                                    "justify-content:center;font-size:48px'>📦</div>",
                                    unsafe_allow_html=True)
                    st.markdown(f"**{item['nome']}**  \n`{item['id']}`")
                    if item.get("descricao"):
                        st.caption(item["descricao"])
                    st.markdown(ui.etiqueta_status(item, em_analise))
                    na_cesta = item["id"] in st.session_state.cesta
                    if na_cesta:
                        if st.button("✓ No pedido (remover)", key=f"b_{item['id']}",
                                     width="stretch"):
                            st.session_state.cesta.remove(item["id"])
                            st.rerun()
                    elif st.button("Adicionar ao pedido", key=f"b_{item['id']}", type="primary",
                                   width="stretch",
                                   disabled=not sv.pode_solicitar(item, em_analise)):
                        st.session_state.cesta.append(item["id"])
                        st.rerun()
