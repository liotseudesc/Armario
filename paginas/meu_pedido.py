"""Página pública: o solicitante consulta o andamento com protocolo + matrícula."""
import streamlit as st

from nucleo import interface as ui
from nucleo import servicos as sv
from nucleo.config import PED_APROVADO, PED_PENDENTE, PED_RECUSADO, STATUS_PEDIDO

banco = ui.banco()
st.title("🔎 Acompanhar meu pedido")
ui.aviso_modo_local()

pre = st.session_state.pop("prefill", None) or {}
with st.form("consulta"):
    c1, c2 = st.columns(2)
    protocolo = c1.text_input("Protocolo", value=pre.get("protocolo") or st.query_params.get("protocolo", ""),
                              placeholder="Ex.: K7M2QX")
    matricula = c2.text_input("Matrícula usada no pedido", value=pre.get("matricula", ""))
    consultar = st.form_submit_button("Consultar", type="primary")

if consultar:
    st.session_state.consulta = (protocolo, matricula)

if "consulta" not in st.session_state:
    st.stop()

pedido = sv.consultar_solicitacao(banco, *st.session_state.consulta)
if not pedido:
    st.error("Não encontramos um pedido com esse protocolo e essa matrícula.")
    st.stop()

status = pedido["status"]
with st.container(border=True):
    st.subheader(f"Pedido `{pedido['protocolo']}` — {STATUS_PEDIDO.get(status, status)}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Enviado em", sv.fmt_data(pedido.get("criado_em")))
    c2.metric("Retirada", sv.fmt_data(pedido.get("data_retirada")))
    c3.metric("Devolução prevista", sv.fmt_data(pedido.get("data_devolucao_prevista")))

    st.markdown("**Itens**")
    devolvidos = pedido.get("devolvidos") or {}
    for i, nome in (pedido.get("itens_nomes") or {}).items():
        marca = f" — devolvido em {sv.fmt_data(devolvidos[i]['em'])}" if i in devolvidos else ""
        st.markdown(f"- {nome} (`{i}`){marca}")

    if status == PED_PENDENTE:
        st.info("A equipe do projeto ainda vai analisar o seu pedido. Volte aqui mais tarde.")
        if st.button("Cancelar este pedido"):
            try:
                sv.cancelar_solicitacao(banco, *st.session_state.consulta)
                st.success("Pedido cancelado.")
                st.rerun()
            except sv.ErroRegra as e:
                st.error(str(e))
    elif status == PED_APROVADO:
        local = ui.segredo("app", "local_retirada", "no laboratório do projeto")
        st.success(f"Aprovado por {pedido.get('avaliado_por', 'a equipe')} em "
                   f"{sv.fmt_data(pedido.get('avaliado_em'))}. Retire o material {local}.")
        if pedido.get("observacao_admin"):
            st.write(f"**Recado da equipe:** {pedido['observacao_admin']}")
        if sv.esta_atrasado(pedido):
            st.error("⚠️ O prazo de devolução já passou. Devolva o material o quanto antes.")
    elif status == PED_RECUSADO:
        st.error(f"**Motivo:** {pedido.get('justificativa', '-')}")
        st.caption(f"Analisado por {pedido.get('avaliado_por', '-')} em {sv.fmt_data(pedido.get('avaliado_em'))}")

contato = ui.segredo("app", "contato", "")
if contato:
    st.caption(f"Dúvidas? Fale com a equipe: {contato}")
