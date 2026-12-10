"""Aviso no Telegram quando chega um pedido novo (opcional)."""
import html

import requests


def enviar_telegram(token: str, chat_id: str, texto_html: str) -> bool:
    if not token or not chat_id:
        return False
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data={"chat_id": chat_id, "text": texto_html, "parse_mode": "HTML",
                  "disable_web_page_preview": True},
            timeout=8,
        )
        return r.ok
    except requests.RequestException:
        return False  # o pedido já foi salvo; a falha no aviso não pode travar o site


def mensagem_novo_pedido(pedido: dict, link_admin: str = "") -> str:
    e = html.escape
    itens = "\n".join(f"  • {e(n)} (<code>{e(i)}</code>)" for i, n in pedido["itens_nomes"].items())
    msg = (
        f"🔔 <b>Novo pedido de empréstimo</b> — <code>{e(pedido['protocolo'])}</code>\n\n"
        f"👤 {e(pedido['nome'])} ({e(pedido.get('vinculo', ''))})\n"
        f"🎓 Matrícula: {e(pedido['matricula'])}\n"
        f"📦 Itens:\n{itens}\n"
        f"📅 {e(pedido['data_retirada'])} → {e(pedido['data_devolucao_prevista'])}\n"
        f"📝 {e(pedido['finalidade'][:300])}"
    )
    if link_admin:
        msg += f"\n\n👉 <a href=\"{e(link_admin)}\">Abrir painel</a>"
    return msg
