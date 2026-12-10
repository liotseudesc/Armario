"""Funções de apoio que usam o Streamlit (conexão, segredos, fotos, aparência)."""
import base64
import io
import json
from pathlib import Path

import streamlit as st

from .banco import BancoFirebase, BancoLocal
from .config import ITEM_DISPONIVEL, ITEM_EMPRESTADO, ITEM_MANUTENCAO
from .servicos import fmt_data

RAIZ = Path(__file__).resolve().parent.parent
PASTA_IMAGENS = RAIZ / "imagens"


def segredo(secao: str, chave: str = None, padrao=None):
    """Lê st.secrets sem quebrar quando o arquivo de segredos não existe."""
    try:
        valor = st.secrets[secao]
        return valor[chave] if chave else valor
    except Exception:
        return padrao


@st.cache_resource(show_spinner=False)
def _conectar():
    cfg = segredo("firebase")
    if cfg:
        cred = cfg["credenciais"]
        cred = json.loads(cred) if isinstance(cred, str) else dict(cred)
        return BancoFirebase(cred, cfg["database_url"]), "firebase"
    if segredo("textkey"):  # formato antigo do projeto
        return BancoFirebase(json.loads(segredo("textkey")), segredo("database_url",
                             padrao="https://armario-1e784-default-rtdb.firebaseio.com/")), "firebase"
    return BancoLocal(RAIZ / "dados" / "banco_local.json"), "local"


def banco():
    return _conectar()[0]


def modo_demonstracao() -> bool:
    return _conectar()[1] == "local"


def aviso_modo_local():
    if modo_demonstracao():
        st.info("🧪 **Modo de teste:** nenhum Firebase configurado, os dados estão em "
                "`dados/banco_local.json`. Veja o README para ligar o Firebase.", icon="ℹ️")


# ---------------------------------------------------------------- fotos
@st.cache_data(ttl=300, show_spinner=False)
def _fotos_extra():
    return banco().get("imagens_extra") or {}


def limpar_cache_fotos():
    _fotos_extra.clear()


def foto(item: dict):
    """Foto enviada pelo painel tem prioridade; senão usa a da pasta imagens/."""
    extra = _fotos_extra().get(item["id"])
    if extra:
        return base64.b64decode(extra)
    arq = item.get("imagem")
    if arq and (PASTA_IMAGENS / arq).exists():
        return str(PASTA_IMAGENS / arq)
    return None


def foto_para_base64(arquivo_enviado) -> str:
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(arquivo_enviado)).convert("RGB")
    img = ImageOps.pad(img, (480, 480), color=(240, 242, 246))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=75, optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


# ---------------------------------------------------------------- aparência
def etiqueta_status(item: dict, em_analise: dict) -> str:
    st_ = item.get("status")
    if st_ == ITEM_DISPONIVEL and item["id"] in em_analise:
        return ":orange-background[⏳ Em análise]"
    if st_ == ITEM_DISPONIVEL:
        return ":green-background[✔ Disponível]"
    if st_ == ITEM_EMPRESTADO:
        prev = item.get("devolucao_prevista")
        return ":red-background[Emprestado" + (f" até {fmt_data(prev)}" if prev else "") + "]"
    if st_ == ITEM_MANUTENCAO:
        return ":gray-background[🔧 Em manutenção]"
    return ":gray-background[Indisponível]"


CSS = """
<style>
div[data-testid="stVerticalBlockBorderWrapper"] img {border-radius: 8px;}
.bloco-cartao h4 {margin-bottom: 0;}
</style>
"""


def estilo():
    st.markdown(CSS, unsafe_allow_html=True)
