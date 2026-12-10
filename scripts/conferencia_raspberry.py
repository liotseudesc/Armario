"""
Conferência do armário com a câmera do Raspberry Pi lendo os QR codes das etiquetas.

Antes de rodar:
  1. No painel admin, aba "Conferência", clique em "Iniciar conferência".
  2. No Raspberry:
       sudo apt install libzbar0
       pip install firebase-admin opencv-python pyzbar
  3. Copie a chave do Firebase (o .json da conta de serviço) para o Raspberry,
     FORA da pasta do repositório, e rode:
       python conferencia_raspberry.py --chave ~/chaves/armario.json

  Sem monitor (headless)? Use --sem-janela.

Cada código lido é gravado em auditoria_atual/conferidos/<ID>, e o painel
mostra o progresso (ligue "Atualizar sozinho" na aba Conferência).
"""
import argparse
import re
import time

import cv2
import firebase_admin
from firebase_admin import credentials, db
from pyzbar import pyzbar

URL_PADRAO = "https://armario-1e784-default-rtdb.firebaseio.com/"
INTERVALO_MESMO_ITEM = 5  # segundos sem repetir o mesmo item


def achar_id(codigo: str, ids):
    cod = re.sub(r"\s+", "", codigo).upper()
    if cod in ids:
        return cod
    for i in sorted(ids, key=len, reverse=True):  # IOTPOT1 antes de IOTP1
        if re.search(rf"(^|[^A-Z0-9]){i}($|[^A-Z0-9])", cod):
            return i
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chave", required=True, help="arquivo .json da conta de serviço do Firebase")
    ap.add_argument("--url", default=URL_PADRAO)
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--sem-janela", action="store_true")
    a = ap.parse_args()

    firebase_admin.initialize_app(credentials.Certificate(a.chave), {"databaseURL": a.url})
    if not db.reference("auditoria_atual").get():
        print("⚠️  Nenhuma conferência aberta. Clique em 'Iniciar conferência' no painel primeiro.")
        return

    inventario = db.reference("inventario").get() or {}
    ids = set(inventario)
    ultimo = {}
    cap = cv2.VideoCapture(a.camera)
    if not cap.isOpened():
        print("Não consegui abrir a câmera.")
        return
    print(f"{len(ids)} itens no inventário. Mostre os QR codes para a câmera (q para sair).")

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.2)
                continue
            for cod in pyzbar.decode(frame):
                texto = cod.data.decode("utf-8", errors="ignore").strip()
                id_item = achar_id(texto, ids)
                if not id_item:
                    if ultimo.get(texto, 0) + INTERVALO_MESMO_ITEM < time.time():
                        print(f"⚠️  '{texto}' não está cadastrado")
                        ultimo[texto] = time.time()
                    continue
                if ultimo.get(id_item, 0) + INTERVALO_MESMO_ITEM > time.time():
                    continue
                ultimo[id_item] = time.time()
                db.reference(f"auditoria_atual/conferidos/{id_item}").set(time.strftime("%Y-%m-%d %H:%M"))
                print(f"✅ {id_item} — {inventario[id_item]['nome']}")
                x, y, w, h = cod.rect
                cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 200, 0), 3)
            if not a.sem_janela:
                cv2.imshow("Conferencia - Armario IoT (q para sair)", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
