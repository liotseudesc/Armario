import streamlit as st
import firebase_admin
from firebase_admin import credentials, db
import json

# Carrega as credenciais de forma segura a partir dos Secrets do Streamlit
if not firebase_admin._apps:
    # O Streamlit vai ler o dicionário que colaremos nas configurações depois
    key_dict = json.loads(st.secrets["textkey"])
    cred = credentials.Certificate(key_dict)
    firebase_admin.initialize_app(cred, {
        'databaseURL': 'https://armario-1e784-default-rtdb.firebaseio.com/'
    })
st.set_page_config(page_title="Admin - Inventário UDESC", layout="wide")

# --- FUNÇÕES DE APOIO ---
def get_solicitacoes_pendentes():
    ref = db.reference('solicitacoes')
    todas = ref.get()
    if not todas: return {}
    # Retorna apenas pedidos com status "pendente"
    return {k: v for k, v in todas.items() if v.get('status_pedido') == 'pendente'}

# --- INTERFACE ADMIN ---
st.title("🛡️ Painel Administrativo")
st.subheader("Solicitações de Empréstimo Aguardando Aprovação")

pendentes = get_solicitacoes_pendentes()

if not pendentes:
    st.info("Não há solicitações pendentes no momento.")
else:
    for key, sol in pendentes.items():
        with st.container():
            col_info, col_acao = st.columns([3, 1])
            
            with col_info:
                st.markdown(f"### 📦 {sol['nome_item']} (ID: {sol['id_item']})")
                st.write(f"**Aluno:** {sol['aluno']} | **CPF:** {sol['cpf']}")
                st.write(f"**Curso:** {sol['curso']} | **Devolução prevista:** {sol['data_devolucao_prevista']}")
            
            with col_acao:
                # Botão para ACEITAR
                if st.button("✅ Aceitar", key=f"acc_{key}"):
                    # 1. Atualiza o status no INVENTARIO (Corrigindo o 'satus' para 'status')
                    ref_item = db.reference(f"inventario/{sol['id_item']}")
                    ref_item.update({
                        "status": "emprestado",
                        "responsavel": sol['aluno'],
                        "data_emprestimo": str(datetime.now())
                    })
                    
                    # 2. Marca solicitação como APROVADA e move para o histórico (opcional)
                    db.reference(f"solicitacoes/{key}").update({"status_pedido": "aprovado"})
                    st.success("Empréstimo aprovado!")
                    st.rerun()

                # Botão para RECUSAR (com justificativa)
                justificativa = st.text_input("Motivo da recusa", key=f"txt_{key}")
                if st.button("❌ Recusar", key=f"rec_{key}"):
                    if justificativa:
                        db.reference(f"solicitacoes/{key}").update({
                            "status_pedido": "recusado",
                            "justificativa": justificativa
                        })
                        st.warning("Solicitação recusada.")
                        st.rerun()
                    else:
                        st.error("Por favor, insira uma justificativa para recusar.")
        st.divider()

# --- RELAÇÃO DOS MATERIAIS (TEMPO REAL PARA A PROFESSORA) ---
st.subheader("📊 Relação Geral de Materiais")
inventario = db.reference('inventario').get()
if inventario:
    import pandas as pd
    df = pd.DataFrame.from_dict(inventario, orient='index').reset_index()
    # Filtro rápido para a professora
    filtro = st.radio("Filtrar por:", ["Todos", "Disponíveis", "Emprestados"], horizontal=True)
    if filtro == "Disponíveis":
        df = df[df['status'] == 'disponivel']
    elif filtro == "Emprestados":
        df = df[df['status'] == 'emprestado']
    
    st.table(df[['index', 'nome', 'status', 'responsavel']]) # Exibe apenas colunas essenciais

################################################################################
st.divider()
st.header("🔍 Auditoria de Inventário")

if st.button("🔄 Iniciar Nova Conferência Geral"):
    # Reseta o campo 'conferido' de TODOS os itens para False
    itens = db.reference('inventario').get()
    for id_item in itens:
        db.reference(f'inventario/{id_item}').update({"conferido": False})
    st.warning("Todos os itens foram marcados como 'Não Conferidos'. Comece a bipar no Raspberry!")

# --- VISUALIZAÇÃO EM TEMPO REAL ---
inventario_atual = db.reference('inventario').get()
if inventario_atual:
    import pandas as pd
    df_audit = pd.DataFrame.from_dict(inventario_atual, orient='index')
    
    # Cálculos de Progresso
    total = len(df_audit)
    encontrados = df_audit['conferido'].sum() if 'conferido' in df_audit else 0
    progresso = encontrados / total if total > 0 else 0
    
    st.progress(progresso)
    st.write(f"**Progresso:** {encontrados} de {total} itens encontrados.")
    
    # Mostrar apenas o que está faltando
    if 'conferido' in df_audit:
        faltantes = df_audit[df_audit['conferido'] == False]
        if not faltantes.empty:
            st.error("⚠️ Itens ainda não localizados:")
            st.table(faltantes[['nome', 'status', 'responsavel']])
        else:
            st.success("🎉 Tudo em ordem! Todos os itens foram localizados.")

################################################################################

# --- BOTÃO PARA FINALIZAR E GERAR RELATÓRIO ---
st.divider()
if st.button("💾 Finalizar Auditoria e Salvar Relatório"):
    inventario = db.reference('inventario').get()
    
    if inventario:
        itens_perdidos = []
        encontrados = 0
        total = len(inventario)
        
        for id_item, info in inventario.items():
            if info.get('conferido') == True:
                encontrados += 1
            else:
                itens_perdidos.append({"id": id_item, "nome": info['nome']})
        
        # Criar o snapshot do relatório
        relatorio = {
            "data_finalizacao": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            "total_itens": total,
            "itens_encontrados": encontrados,
            "itens_perdidos": itens_perdidos,
            "aproveitamento": f"{(encontrados/total)*100:.2f}%"
        }
        
        # Salvar no nó de histórico
        db.reference('historico_auditorias').push(relatorio)
        st.success("✅ Relatório salvo no histórico com sucesso!")

################################################################################

st.header("📋 Histórico de Conferências (Relatórios)")

historico = db.reference('historico_auditorias').get()

if historico:
    # Mostra os relatórios do mais recente para o mais antigo
    for key in reversed(list(historico.keys())):
        rep = historico[key]
        with st.expander(f"📅 Relatório de {rep['data_finalizacao']} - Sucesso: {rep['aproveitamento']}"):
            st.write(f"**Total de Itens:** {rep['total_itens']}")
            st.write(f"**Localizados:** {rep['itens_encontrados']}")
            
            if rep['itens_perdidos']:
                st.error("❌ Itens que não foram encontrados nesta data:")
                for item in rep['itens_perdidos']:
                    st.write(f"- {item['id']}: {item['nome']}")
            else:
                st.success("💎 Todos os itens estavam presentes!")
else:
    st.info("Nenhum relatório de auditoria foi gerado ainda.")
