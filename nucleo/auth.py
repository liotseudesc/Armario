"""Senhas dos administradores guardadas como hash (PBKDF2), nunca em texto puro."""
import hashlib
import hmac
import secrets

ITERACOES = 200_000


def gerar_hash(senha: str) -> str:
    sal = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal), ITERACOES).hex()
    return f"pbkdf2${ITERACOES}${sal}${h}"


def conferir_senha(senha: str, guardado: str) -> bool:
    try:
        _, it, sal, h = guardado.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal), int(it)).hex()
        return hmac.compare_digest(calc, h)
    except (ValueError, AttributeError):
        return False


def autenticar(admins: dict, usuario: str, senha: str):
    """admins = st.secrets['admins'] -> {usuario: {nome, papel, senha_hash}}"""
    dados = admins.get((usuario or "").strip().lower())
    if dados and conferir_senha(senha, dados.get("senha_hash", "")):
        return {"usuario": usuario.strip().lower(), "nome": dados.get("nome", usuario),
                "papel": dados.get("papel", "bolsista")}
    return None
