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

# --- FUNÇÃO DE NOTIFICAÇÃO ---
def enviar_notificacao_telegram(nome, item, cpf):
    # Busca o ID do grupo salvo no Firebase (conforme sugerido na nossa estratégia)
    chat_id = db.reference('configuracoes/telegram_chat_id').get()
    
    if chat_id:
        mensagem = f"🔔 *NOVA SOLICITAÇÃO*\n\n" \
                   f"👤 *Aluno:* {nome}\n" \
                   f"🆔 *CPF:* {cpf}\n" \
                   f"📦 *Material:* {item}\n\n" \
                   f"⚠️ _Acesse o painel admin para aprovar ou recusar._"
        
        url = f"https://api.telegram.org/bot{-1003802723185}/sendMessage"
        payload = {"chat_id": chat_id, "text": mensagem, "parse_mode": "Markdown"}
        requests.post(url, data=payload)

# --- INTERFACE ---
st.set_page_config(page_title="Empréstimo Lab UDESC", layout="wide")
st.title("📦 Solicitação de Materiais")

# ... (Lógica de listagem dos itens disponíveis que já criamos)

with st.sidebar:
    if 'item_selecionado' in st.session_state:
        st.subheader("📝 Formulário")
        with st.form("form_solicitacao"):
            nome = st.text_input("Nome Completo")
            cpf = st.text_input("CPF") # Requisito CPF mantido
            data_dev = st.date_input("Previsão de Devolução", min_value=date.today())
            
            if st.form_submit_button("Enviar Solicitação"):
                if nome and cpf:
                    # 1. Salva no Firebase
                    ref_sol = db.reference('solicitacoes')
                    novo_pedido = {
                        "id_item": st.session_state.item_selecionado,
                        "nome_item": st.session_state.nome_item,
                        "aluno": nome,
                        "cpf": cpf,
                        "status_pedido": "pendente",
                        "data_solicitacao": str(datetime.now())
                    }
                    ref_sol.push(novo_pedido)
                    
                    # 2. DISPARA O TELEGRAM (Ação em tempo real)
                    enviar_notificacao_telegram(nome, st.session_state.nome_item, cpf)
                    
                    st.success("Solicitação enviada e Admin notificado!")
                    del st.session_state.item_selecionado
                else:
                    st.error("Preencha todos os campos.")