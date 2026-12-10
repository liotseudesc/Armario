"""
Ponto de entrada do site (é este o arquivo que o Streamlit Cloud executa).
Rodar no PC:  streamlit run app.py
"""
import streamlit as st

st.set_page_config(page_title="Armário IoT — Empréstimo de materiais",
                   page_icon="📦", layout="wide")

paginas = st.navigation([
    st.Page("paginas/catalogo.py", title="Materiais disponíveis", icon="📦", default=True),
    st.Page("paginas/meu_pedido.py", title="Acompanhar meu pedido", icon="🔎"),
    st.Page("paginas/admin.py", title="Administração", icon="🔐"),
])
paginas.run()
