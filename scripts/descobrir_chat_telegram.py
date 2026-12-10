"""
Descobre o chat_id do grupo do Telegram que vai receber os avisos.

1. Adicione o bot ao grupo e mande qualquer mensagem no grupo.
2. Rode (o token NUNCA vai no código):
       TELEGRAM_TOKEN="123:ABC..." python scripts/descobrir_chat_telegram.py
3. Copie o id (de grupo começa com -100...) para [telegram] chat_id nos Secrets.
"""
import os
import sys

import requests

token = os.environ.get("TELEGRAM_TOKEN")
if not token:
    sys.exit("Defina a variável de ambiente TELEGRAM_TOKEN com o token do bot.")

resp = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=10).json()
if not resp.get("ok"):
    sys.exit(f"Erro do Telegram: {resp}")

vistos = {}
for upd in resp["result"]:
    msg = upd.get("message") or upd.get("my_chat_member") or upd.get("channel_post") or {}
    chat = msg.get("chat")
    if chat:
        vistos[chat["id"]] = chat.get("title") or chat.get("username") or chat.get("first_name")

if not vistos:
    print("Nenhuma mensagem encontrada. Mande uma mensagem no grupo e rode de novo.")
for chat_id, nome in vistos.items():
    print(f"{chat_id}\t{nome}")
