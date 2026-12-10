"""
Gera o hash da senha de um administrador para colar nos Secrets do Streamlit.

Uso:  python scripts/gerar_hash_senha.py
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nucleo.auth import gerar_hash  # noqa: E402

usuario = input("Usuário (ex.: bolsista, coordenadora): ").strip().lower()
nome = input("Nome que aparece no sistema: ").strip()
senha = getpass.getpass("Senha: ")
if senha != getpass.getpass("Repita a senha: "):
    sys.exit("As senhas não conferem.")

print("\nCole isto nos Secrets:\n")
print(f"[admins.{usuario}]")
print(f'nome = "{nome}"')
print('papel = "bolsista"   # ou "coordenacao"')
print(f'senha_hash = "{gerar_hash(senha)}"')
