"""Painel da bolsista e da coordenação (precisa de login)."""
import pandas as pd
import streamlit as st

from nucleo import interface as ui
from nucleo import servicos as sv
from nucleo.auth import autenticar
from nucleo.config import (CATEGORIAS, ITEM_DISPONIVEL, ITEM_EMPRESTADO,
                           PED_APROVADO, PED_PENDENTE, STATUS_ITEM,
                           STATUS_PEDIDO, VINCULOS)

banco = ui.banco()
ui.estilo()

# ================================================================= login
if "admin" not in st.session_state:
    st.title("🔐 Administração")
    admins = ui.segredo("admins", padrao={})
    admins = {k: dict(v) for k, v in dict(admins).items()} if admins else {}
    if not admins and ui.modo_demonstracao():
        st.info("Modo de teste: nenhum administrador configurado.")
        if st.button("Entrar como administrador de teste", type="primary"):
            st.session_state.admin = {"usuario": "teste", "nome": "Admin de teste", "papel": "coordenacao"}
            st.rerun()
        st.stop()
    if not admins:
        st.error("Nenhum administrador configurado. Adicione a seção `[admins]` nos Secrets (veja o README).")
        st.stop()
    with st.form("login"):
        usuario = st.text_input("Usuário")
        senha = st.text_input("Senha", type="password")
        if st.form_submit_button("Entrar", type="primary"):
            quem = autenticar(admins, usuario, senha)
            if quem:
                st.session_state.admin = quem
                st.rerun()
            st.error("Usuário ou senha incorretos.")
    st.stop()

ADMIN = st.session_state.admin["nome"]

# ================================================================= dados
inventario = sv.carregar_inventario(banco)
solicitacoes = sv.carregar_solicitacoes(banco)
em_analise = sv.itens_em_analise(solicitacoes)
pendentes = sorted((s for s in solicitacoes.values() if s["status"] == PED_PENDENTE),
                   key=lambda s: s.get("criado_em", ""))
ativos = sorted((s for s in solicitacoes.values() if s["status"] == PED_APROVADO),
                key=lambda s: s.get("data_devolucao_prevista", ""))
atrasados = [s for s in ativos if sv.esta_atrasado(s)]


def rotulo(i):
    it = inventario.get(i, {})
    return f"{i} — {it.get('nome', '?')}"


def ordem_item(it):
    cats = list(CATEGORIAS)
    cat = it.get("categoria")
    return (cats.index(cat) if cat in cats else 99, len(it["id"]), it["id"])


IDS_ORDENADOS = sorted(inventario, key=lambda i: ordem_item(inventario[i]))


def mostrar_flash():
    if msg := st.session_state.pop("flash", None):
        tipo, texto = msg
        getattr(st, tipo)(texto)


def flash(tipo, texto):
    st.session_state.flash = (tipo, texto)


# ================================================================= topo
c1, c2 = st.columns([4, 1], vertical_alignment="center")
c1.title("🔐 Painel administrativo")
with c2:
    st.caption(f"Logado como **{ADMIN}**")
    if st.button("Sair"):
        del st.session_state.admin
        st.rerun()
ui.aviso_modo_local()
mostrar_flash()

m1, m2, m3, m4 = st.columns(4)
m1.metric("Pedidos aguardando", len(pendentes))
m2.metric("Empréstimos ativos", len(ativos))
m3.metric("Atrasados", len(atrasados))
m4.metric("Itens disponíveis", sum(1 for i in inventario.values() if i.get("status") == ITEM_DISPONIVEL))

aba_pend, aba_ativos, aba_inv, aba_hist, aba_conf = st.tabs([
    f"⏳ Pedidos ({len(pendentes)})", f"📤 Empréstimos ({len(ativos)})",
    "🗃️ Inventário", "📜 Histórico", "🔍 Conferência"])

# ================================================================= pendentes
with aba_pend:
    if not pendentes:
        st.success("Nenhum pedido aguardando análise. 🎉")
    for s in pendentes:
        prot = s["protocolo"]
        with st.container(border=True):
            info, acao = st.columns([3, 2])
            with info:
                st.markdown(f"#### `{prot}` · {s['nome']}")
                st.caption(f"{s.get('vinculo', '')} · matrícula {s['matricula']} · {s.get('email', '')}"
                           + (f" · {s['telefone']}" if s.get("telefone") else "")
                           + f" · enviado em {sv.fmt_data(s.get('criado_em'))}")
                st.markdown(f"**Período:** {sv.fmt_data(s['data_retirada'])} → "
                            f"{sv.fmt_data(s['data_devolucao_prevista'])}")
                st.markdown(f"**Finalidade:** {s['finalidade']}")
                for i in s["itens"]:
                    it = inventario.get(i)
                    alerta = "" if it and it.get("status") == ITEM_DISPONIVEL else " ⚠️ **não está disponível**"
                    st.markdown(f"- {rotulo(i)}{alerta}")
            with acao:
                obs = st.text_input("Recado para o solicitante (opcional)", key=f"obs_{prot}")
                if st.button("✅ Aprovar e entregar", key=f"ap_{prot}", type="primary", width="stretch"):
                    try:
                        sv.aprovar(banco, prot, ADMIN, obs)
                        flash("success", f"Pedido {prot} aprovado.")
                        st.rerun()
                    except sv.ErroRegra as e:
                        st.error(str(e))
                motivo = st.text_input("Motivo da recusa", key=f"mot_{prot}")
                if st.button("❌ Recusar", key=f"rc_{prot}", width="stretch"):
                    try:
                        sv.recusar(banco, prot, ADMIN, motivo)
                        flash("warning", f"Pedido {prot} recusado.")
                        st.rerun()
                    except sv.ErroRegra as e:
                        st.error(str(e))

# ================================================================= empréstimos ativos
with aba_ativos:
    with st.expander("➕ Registrar empréstimo presencial (a pessoa está no laboratório)"):
        livres = [i for i in IDS_ORDENADOS if sv.pode_solicitar(inventario[i], em_analise)]
        with st.form("presencial", clear_on_submit=True):
            itens_p = st.multiselect("Itens", livres, format_func=rotulo)
            c1, c2 = st.columns(2)
            nome_p = c1.text_input("Nome *")
            mat_p = c2.text_input("Matrícula / SIAPE *")
            email_p = c1.text_input("E-mail")
            tel_p = c2.text_input("Telefone")
            vinc_p = c1.selectbox("Vínculo", VINCULOS)
            dev_p = c2.date_input("Devolve até *", min_value=sv.hoje(), format="DD/MM/YYYY")
            fin_p = st.text_input("Finalidade")
            if st.form_submit_button("Registrar empréstimo", type="primary"):
                try:
                    p = sv.emprestimo_presencial(banco, itens_p, {
                        "nome": nome_p, "matricula": mat_p, "email": email_p, "telefone": tel_p,
                        "vinculo": vinc_p, "finalidade": fin_p, "data_devolucao": dev_p}, ADMIN)
                    flash("success", f"Empréstimo registrado. Protocolo {p}.")
                    st.rerun()
                except sv.ErroRegra as e:
                    st.error(str(e))

    if not ativos:
        st.info("Nenhum empréstimo ativo.")
    for s in ativos:
        prot = s["protocolo"]
        atraso = sv.esta_atrasado(s)
        faltam = sv.dias_ate(s["data_devolucao_prevista"])
        prazo = (f":red[**ATRASADO há {-faltam} dia(s)**]" if atraso
                 else ":orange[vence hoje]" if faltam == 0 else f"faltam {faltam} dia(s)")
        devolvidos = s.get("devolvidos") or {}
        with st.container(border=True):
            st.markdown(f"#### `{prot}` · {s['nome']} — devolução {sv.fmt_data(s['data_devolucao_prevista'])} ({prazo})")
            st.caption(f"{s.get('email', '')} {s.get('telefone', '')} · aprovado por "
                       f"{s.get('avaliado_por', '-')} em {sv.fmt_data(s.get('avaliado_em'))}")
            for i in s["itens"]:
                st.markdown(f"- {rotulo(i)}" + (" ✔️ devolvido" if i in devolvidos else ""))
            com_pessoa = [i for i in s["itens"] if i not in devolvidos]
            with st.expander("📥 Registrar devolução"):
                with st.form(f"dev_{prot}"):
                    volta = st.multiselect("Itens devolvidos", com_pessoa, default=com_pessoa,
                                           format_func=rotulo)
                    manut = st.multiselect("Algum voltou com problema? (vai para manutenção)",
                                           com_pessoa, format_func=rotulo)
                    obs = st.text_input("Observação")
                    if st.form_submit_button("Confirmar devolução", type="primary"):
                        try:
                            tudo = sv.registrar_devolucao(banco, prot, volta, ADMIN, obs, manut)
                            flash("success", f"Devolução registrada{' — pedido encerrado' if tudo else ' (parcial)'}.")
                            st.rerun()
                        except sv.ErroRegra as e:
                            st.error(str(e))

    soltos = [it for it in inventario.values() if it.get("status") == ITEM_EMPRESTADO and not it.get("protocolo")]
    if soltos:
        st.subheader("Itens emprestados fora do sistema")
        st.caption("Vieram assim da planilha (ex.: anotação 'Leo'). Quando voltarem, clique em Liberar.")
        for it in sorted(soltos, key=lambda x: x["id"]):
            c1, c2 = st.columns([4, 1], vertical_alignment="center")
            c1.markdown(f"**{rotulo(it['id'])}** — com {it.get('responsavel') or '?'}")
            if c2.button("Liberar", key=f"lib_{it['id']}"):
                sv.liberar_item(banco, it["id"], ADMIN)
                flash("success", f"{it['id']} está disponível de novo.")
                st.rerun()

# ================================================================= inventário
with aba_inv:
    with st.expander("📥 Carregar / sincronizar itens da planilha", expanded=not inventario):
        st.write("Usa o arquivo `dados/inventario_inicial.json` (gerado por "
                 "`scripts/importar_planilha.py` com a numeração das etiquetas). Itens novos são "
                 "adicionados; nos que já existem, só a **categoria** e a **foto** são atualizadas "
                 "(e a descrição, se estiver vazia). Nome, status e empréstimos ficam como estão.")
        if st.button("Sincronizar agora", type="primary"):
            import json
            dados = json.loads((ui.RAIZ / "dados" / "inventario_inicial.json").read_text(encoding="utf-8"))
            r = sv.sincronizar_inventario(banco, dados)
            flash("success", f"{r['novos']} itens novos, {r['atualizados']} atualizados.")
            st.rerun()

    if inventario:
        c1, c2 = st.columns(2)
        f_cat = c1.multiselect("Categoria", list(CATEGORIAS))
        f_st = c2.multiselect("Status", list(STATUS_ITEM), format_func=STATUS_ITEM.get)
        linhas = [{
            "ID": it["id"], "Item": it["nome"], "Descrição": it.get("descricao", ""),
            "Categoria": it.get("categoria", ""),
            "Status": ("Em análise" if it["id"] in em_analise and it.get("status") == ITEM_DISPONIVEL
                       else STATUS_ITEM.get(it.get("status"), it.get("status"))),
            "Com quem": it.get("responsavel", ""), "Devolução": sv.fmt_data(it.get("devolucao_prevista", "")),
            "Pedido": it.get("protocolo", ""), "Observação": it.get("observacao", ""),
        } for it in sorted(inventario.values(), key=ordem_item)
            if (not f_cat or it.get("categoria") in f_cat) and (not f_st or it.get("status") in f_st)]
        df = pd.DataFrame(linhas)
        st.dataframe(df, hide_index=True, width="stretch")
        st.download_button("⬇️ Baixar inventário (CSV)", df.to_csv(index=False, sep=";").encode("utf-8-sig"),
                           "inventario.csv", "text/csv")

    st.divider()
    c_ed, c_novo = st.columns(2)

    with c_ed:
        st.subheader("✏️ Editar item")
        if inventario:
            id_ed = st.selectbox("Item", IDS_ORDENADOS, format_func=rotulo, key="sel_editar")
            it = inventario[id_ed]
            img = ui.foto(it)
            if img is not None:
                st.image(img, width=160)
            tem_pedido = bool(it.get("protocolo"))
            with st.form(f"editar_{id_ed}"):
                nome = st.text_input("Nome", it["nome"])
                desc = st.text_input("Descrição", it.get("descricao", ""))
                cat = st.selectbox("Categoria", list(CATEGORIAS),
                                   index=list(CATEGORIAS).index(it["categoria"]) if it.get("categoria") in CATEGORIAS else 0)
                opcoes = list(STATUS_ITEM)
                status = st.selectbox("Status", opcoes, index=opcoes.index(it.get("status", ITEM_DISPONIVEL)),
                                      format_func=STATUS_ITEM.get, disabled=tem_pedido,
                                      help="Bloqueado: o item está no pedido " + it["protocolo"] if tem_pedido else None)
                resp = st.text_input("Com quem está (se emprestado fora do sistema)", it.get("responsavel", ""),
                                     disabled=tem_pedido)
                obs = st.text_area("Observação interna", it.get("observacao", ""))
                nova_foto = st.file_uploader("Trocar foto", type=["jpg", "jpeg", "png", "webp"])
                if st.form_submit_button("Salvar alterações", type="primary"):
                    novo = dict(it, nome=nome.strip(), descricao=desc.strip(), categoria=cat, observacao=obs.strip())
                    if not tem_pedido:
                        novo["status"] = status
                        novo["responsavel"] = resp.strip() if status == ITEM_EMPRESTADO else ""
                    try:
                        sv.salvar_item(banco, novo)
                        if nova_foto:
                            banco.set(f"imagens_extra/{id_ed}", ui.foto_para_base64(nova_foto))
                            ui.limpar_cache_fotos()
                        flash("success", f"{id_ed} atualizado.")
                        st.rerun()
                    except sv.ErroRegra as e:
                        st.error(str(e))
            with st.popover("🗑️ Excluir este item"):
                st.write(f"Excluir **{rotulo(id_ed)}** do inventário? Não tem volta.")
                if st.button("Sim, excluir", key=f"del_{id_ed}"):
                    try:
                        sv.excluir_item(banco, id_ed)
                        flash("warning", f"{id_ed} excluído.")
                        st.rerun()
                    except sv.ErroRegra as e:
                        st.error(str(e))

    with c_novo:
        st.subheader("➕ Cadastrar item")
        cat_n = st.selectbox("Categoria", list(CATEGORIAS), key="cat_novo")
        id_n = sv.proximo_id(inventario, cat_n)
        st.caption(f"O item vai receber o ID **{id_n}** (imprima a etiqueta com esse código).")
        with st.form("novo_item", clear_on_submit=True):
            nome_n = st.text_input("Nome *")
            desc_n = st.text_input("Descrição")
            foto_n = st.file_uploader("Foto", type=["jpg", "jpeg", "png", "webp"])
            if st.form_submit_button("Cadastrar", type="primary"):
                try:
                    sv.salvar_item(banco, {"id": id_n, "nome": nome_n.strip(), "descricao": desc_n.strip(),
                                           "categoria": cat_n, "status": ITEM_DISPONIVEL,
                                           "responsavel": "", "observacao": "", "imagem": ""})
                    if foto_n:
                        banco.set(f"imagens_extra/{id_n}", ui.foto_para_base64(foto_n))
                        ui.limpar_cache_fotos()
                    flash("success", f"{id_n} cadastrado.")
                    st.rerun()
                except sv.ErroRegra as e:
                    st.error(str(e))

# ================================================================= histórico
with aba_hist:
    if not solicitacoes:
        st.info("Ainda não há pedidos.")
    else:
        c1, c2, c3 = st.columns(3)
        f_status = c1.multiselect("Situação", list(STATUS_PEDIDO), format_func=STATUS_PEDIDO.get)
        f_item = c2.selectbox("Que contenham o item", [""] + IDS_ORDENADOS,
                              format_func=lambda i: rotulo(i) if i else "Qualquer item")
        f_txt = c3.text_input("Nome ou matrícula").strip().lower()
        linhas = []
        for s in sorted(solicitacoes.values(), key=lambda s: s.get("criado_em", ""), reverse=True):
            if f_status and s["status"] not in f_status:
                continue
            if f_item and f_item not in (s.get("itens") or []):
                continue
            if f_txt and f_txt not in (s["nome"] + " " + s["matricula"]).lower():
                continue
            linhas.append({
                "Protocolo": s["protocolo"], "Situação": STATUS_PEDIDO.get(s["status"], s["status"]),
                "Nome": s["nome"], "Matrícula": s["matricula"], "E-mail": s.get("email", ""),
                "Itens": ", ".join(s.get("itens") or []),
                "Enviado": sv.fmt_data(s.get("criado_em")),
                "Retirada": sv.fmt_data(s.get("data_retirada")),
                "Devolução prevista": sv.fmt_data(s.get("data_devolucao_prevista")),
                "Devolvido em": sv.fmt_data(s.get("devolvido_em", "")),
                "Analisado por": s.get("avaliado_por", ""),
                "Motivo/obs.": s.get("justificativa") or s.get("observacao_devolucao", ""),
            })
        df_h = pd.DataFrame(linhas)
        st.dataframe(df_h, hide_index=True, width="stretch")
        if not df_h.empty:
            st.download_button("⬇️ Baixar histórico (CSV)", df_h.to_csv(index=False, sep=";").encode("utf-8-sig"),
                               "historico_emprestimos.csv", "text/csv")

# ================================================================= conferência
with aba_conf:
    st.write("Confira se tudo que deveria estar no armário está lá. Dá para bipar com um **leitor de "
             "QR/código de barras USB** (ele digita o código e aperta Enter no campo abaixo), "
             "digitar o ID na mão, ou usar o script do Raspberry (`scripts/conferencia_raspberry.py`).")
    atual = sv.conferencia_atual(banco)
    if not atual:
        if st.button("▶️ Iniciar conferência", type="primary"):
            sv.iniciar_conferencia(banco, ADMIN)
            st.rerun()
    else:
        st.caption(f"Conferência iniciada por {atual.get('por')} em {sv.fmt_data(atual.get('inicio'))}.")

        def ao_bipar():
            codigo = st.session_state.get("campo_bipe", "").strip()
            if codigo:
                st.session_state.ultimo_bipe = sv.bipar(banco, codigo)
            st.session_state.campo_bipe = ""

        st.text_input("Bipe ou digite o ID e aperte Enter", key="campo_bipe", on_change=ao_bipar,
                      placeholder="IOTM5")
        if res := st.session_state.pop("ultimo_bipe", None):
            (st.success if res[0] else st.error)(res[1])

        def progresso():
            atual_ = sv.conferencia_atual(banco) or {}
            conferidos = atual_.get("conferidos") or {}
            inv = sv.carregar_inventario(banco)
            esperados = [i for i, it in inv.items() if it.get("status") != ITEM_EMPRESTADO or i in conferidos]
            ok = sum(1 for i in esperados if i in conferidos)
            st.progress(ok / len(esperados) if esperados else 1.0,
                        text=f"{ok} de {len(esperados)} itens encontrados "
                             f"(itens emprestados não entram na conta)")
            falta = [i for i in sorted(esperados, key=sv.ordem_id) if i not in conferidos]
            if falta:
                with st.expander(f"Ainda não encontrados ({len(falta)})", expanded=len(falta) <= 15):
                    for cat in CATEGORIAS:
                        da_cat = [i for i in falta if inv[i].get("categoria") == cat]
                        if da_cat:
                            st.markdown(f"**{cat}:** " + ", ".join(f"`{i}` {inv[i]['nome']}" for i in da_cat))
            else:
                st.success("Tudo encontrado! 🎉")

        if st.toggle("Atualizar sozinho a cada 5 s (use quando estiver bipando pelo Raspberry)"):
            st.fragment(run_every=5)(progresso)()
        else:
            progresso()

        c1, c2 = st.columns(2)
        if c1.button("💾 Finalizar e salvar relatório", type="primary"):
            rel = sv.finalizar_conferencia(banco, ADMIN)
            flash("success", f"Relatório salvo: {rel['encontrados']}/{rel['total_esperado']} "
                             f"({rel['aproveitamento']}%).")
            st.rerun()
        if c2.button("Descartar esta conferência"):
            banco.delete("auditoria_atual")
            st.rerun()

    st.subheader("📋 Relatórios anteriores")
    historico = banco.get("historico_auditorias") or {}
    if not historico:
        st.caption("Nenhuma conferência finalizada ainda.")
    for rel in sorted(historico.values(), key=lambda r: r.get("fim", ""), reverse=True):
        with st.expander(f"{sv.fmt_data(rel.get('fim'))} — {rel.get('encontrados')}/{rel.get('total_esperado')} "
                         f"({rel.get('aproveitamento')}%) · {rel.get('finalizada_por', '')}"):
            faltando = rel.get("faltando") or []
            if faltando:
                st.error("Não encontrados: " + ", ".join(f"{f['id']} ({f['nome']})" for f in faltando))
            else:
                st.success("Todos os itens esperados estavam no armário.")
            fora = rel.get("fora_emprestados") or []
            if fora:
                st.caption("Emprestados na hora: " + ", ".join(f"{f['id']} (com {f.get('com') or '?'})" for f in fora))
