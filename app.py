import streamlit as st
import firebase_admin
from firebase_admin import credentials, db
import json
import requests
from datetime import datetime, date
import pandas as pd

# Configuração inicial da página
st.set_page_config(page_title="Empréstimo Lab UDESC", layout="wide")

# --- CONEXÃO COM FIREBASE ---
if not firebase_admin._apps:
    try:
        key_dict = json.loads(st.secrets["textkey"])
        cred = credentials.Certificate(key_dict)
        firebase_admin.initialize_app(cred, {
            'databaseURL': 'https://armario-1e784-default-rtdb.firebaseio.com/'
        })
    except Exception as e:
        st.error(f"Erro ao conectar ao Firebase. Verifique os secrets. Erro: {e}")

# --- GERENCIAMENTO DE ESTADO (LOGIN) ---
if 'logado' not in st.session_state:
    st.session_state.logado = False
    st.session_state.role = None
    st.session_state.nome_usuario = ""

# --- FUNÇÕES AUXILIARES ---
def enviar_notificacao_telegram(nome, item, cpf):
    chat_id = db.reference('configuracoes/telegram_chat_id').get()
    if chat_id:
        mensagem = f"🔔 *NOVA SOLICITAÇÃO*\n\n👤 *Aluno:* {nome}\n🆔 *CPF:* {cpf}\n📦 *Material:* {item}\n\n⚠️ _Acesse o painel para aprovar/recusar._"
        # Usando o token do seu bot
        token = "8150001486:AAGB2CsnHpkLwU73hA6G3R7srEp7peLm-5Y" 
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        payload = {"chat_id": chat_id, "text": mensagem, "parse_mode": "Markdown"}
        requests.post(url, data=payload)

# --- TELAS DO SISTEMA ---

def tela_login():
    st.title("🔐 Login - Laboratório UDESC")
    st.markdown("Bem-vindo ao sistema de controle de inventário. Por favor, identifique-se.")
    
    col1, col2, col3 = st.columns([1,2,1])
    with col2:
        with st.form("form_login"):
            usuario = st.text_input("Usuário (Ex: admin ou aluno)")
            senha = st.text_input("Senha", type="password")
            submit = st.form_submit_button("Entrar", use_container_width=True)
            
            if submit:
                # Login Provisório para validação
                if usuario == "admin" and senha == "admin123":
                    st.session_state.logado = True
                    st.session_state.role = "admin"
                    st.session_state.nome_usuario = "Administrador(a)"
                    st.rerun()
                elif usuario == "aluno" and senha == "aluno123":
                    st.session_state.logado = True
                    st.session_state.role = "aluno"
                    st.session_state.nome_usuario = "Aluno UDESC"
                    st.rerun()
                else:
                    st.error("Credenciais inválidas!")

def tela_aluno():
    col_titulo, col_sair = st.columns([4, 1])
    with col_titulo:
        st.title(f"📦 Materiais Disponíveis - Olá, {st.session_state.nome_usuario}")
    with col_sair:
        if st.button("Sair", use_container_width=True):
            st.session_state.logado = False
            st.rerun()

    inventario = db.reference('inventario').get()
    
    col_lista, col_form = st.columns([2, 1])
    
    with col_lista:
        st.subheader("Itens no Laboratório")
        if inventario:
            for id_item, info in inventario.items():
                if info.get('status') == 'disponivel':
                    with st.container(border=True):
                        c1, c2 = st.columns([3, 1])
                        c1.write(f"**{info.get('nome')}** (ID: {id_item})")
                        if c2.button("➕ Solicitar", key=f"btn_{id_item}"):
                            st.session_state.item_selecionado = id_item
                            st.session_state.nome_item = info.get('nome')
                            st.rerun()
        else:
            st.info("Nenhum item cadastrado no banco de dados.")

    with col_form:
        if 'item_selecionado' in st.session_state:
            st.subheader("📝 Solicitação")
            with st.form("form_solicitacao"):
                st.info(f"Material: **{st.session_state.nome_item}**")
                nome = st.text_input("Nome Completo")
                cpf = st.text_input("CPF")
                curso = st.text_input("Curso")
                data_dev = st.date_input("Previsão de Devolução", min_value=date.today())
                
                if st.form_submit_button("Enviar Pedido", type="primary"):
                    if nome and cpf and curso:
                        ref_sol = db.reference('solicitacoes')
                        ref_sol.push({
                            "id_item": st.session_state.item_selecionado,
                            "nome_item": st.session_state.nome_item,
                            "aluno": nome,
                            "cpf": cpf,
                            "curso": curso,
                            "status_pedido": "pendente",
                            "data_solicitacao": str(datetime.now()),
                            "data_devolucao_prevista": str(data_dev)
                        })
                        enviar_notificacao_telegram(nome, st.session_state.nome_item, cpf)
                        st.success("Enviado! O Admin foi notificado.")
                        del st.session_state.item_selecionado
                    else:
                        st.error("Preencha todos os campos obrigatórios.")

def tela_admin():
    col_titulo, col_sair = st.columns([4, 1])
    with col_titulo:
        st.title("🛡️ Painel Administrativo")
    with col_sair:
        if st.button("Sair", use_container_width=True):
            st.session_state.logado = False
            st.rerun()

    tab_pendentes, tab_inventario, tab_auditoria = st.tabs(["Solicitações Pendentes", "Relação de Materiais", "Auditoria"])

    with tab_pendentes:
        st.subheader("Aguardando Aprovação")
        solicitacoes = db.reference('solicitacoes').get()
        pendentes = {k: v for k, v in solicitacoes.items() if v.get('status_pedido') == 'pendente'} if solicitacoes else {}
        
        if not pendentes:
            st.success("Não há solicitações pendentes no momento.")
        else:
            for key, sol in pendentes.items():
                with st.container(border=True):
                    col_info, col_acao = st.columns([3, 1])
                    with col_info:
                        st.markdown(f"**📦 {sol['nome_item']}** (ID: {sol.get('id_item', 'N/A')})")
                        st.write(f"Aluno: {sol['aluno']} | CPF: {sol['cpf']} | Curso: {sol.get('curso', 'N/A')}")
                        st.write(f"Devolução prevista: {sol.get('data_devolucao_prevista', 'N/A')}")
                    with col_acao:
                        if st.button("✅ Aceitar", key=f"acc_{key}", use_container_width=True):
                            db.reference(f"inventario/{sol['id_item']}").update({"status": "emprestado", "responsavel": sol['aluno'], "data_emprestimo": str(datetime.now())})
                            db.reference(f"solicitacoes/{key}").update({"status_pedido": "aprovado"})
                            st.rerun()
                        if st.button("❌ Recusar", key=f"rec_{key}", use_container_width=True):
                            db.reference(f"solicitacoes/{key}").update({"status_pedido": "recusado"})
                            st.rerun()

    with tab_inventario:
        inventario = db.reference('inventario').get()
        if inventario:
            df = pd.DataFrame.from_dict(inventario, orient='index').reset_index()
            df = df.rename(columns={'index': 'ID'})
            st.dataframe(df[['ID', 'nome', 'status', 'responsavel']], use_container_width=True, hide_index=True)

    with tab_auditoria:
        st.subheader("Conferência de Inventário")
        if st.button("🔄 Iniciar Nova Conferência Geral (Zerar Status)"):
            itens = db.reference('inventario').get()
            if itens:
                for id_item in itens:
                    db.reference(f'inventario/{id_item}').update({"conferido": False})
                st.warning("Pronto! Comece a bipar no equipamento do armário.")
        
        inventario_atual = db.reference('inventario').get()
        if inventario_atual:
            df_audit = pd.DataFrame.from_dict(inventario_atual, orient='index')
            if 'conferido' in df_audit.columns:
                total = len(df_audit)
                encontrados = df_audit['conferido'].sum()
                st.progress(encontrados / total if total > 0 else 0)
                st.write(f"Progresso: **{encontrados}** de **{total}** itens bipados pela câmera.")

# --- ROTEAMENTO ---
if not st.session_state.logado:
    tela_login()
else:
    if st.session_state.role == "admin":
        tela_admin()
    elif st.session_state.role == "aluno":
        tela_aluno()