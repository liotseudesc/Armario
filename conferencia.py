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

ref_inv = db.reference('inventario')

def bipar_na_conferencia(id_lido):
    item_ref = ref_inv.child(id_lido)
    item_data = item_ref.get()
    
    if item_data:
        # Marca como conferido e registra o horário exato
        item_ref.update({
            "conferido": True,
            "ultima_conferencia": time.strftime("%d/%m/%Y %H:%M")
        })
        print(f"✅ Item Conferido: {item_data['nome']}")
    else:
        print(f"⚠️ ID {id_lido} não cadastrado no sistema!")

# Loop da Câmera
cap = cv2.VideoCapture(0)
print("Aguardando leitura de QR Codes para conferência...")

while True:
    _, frame = cap.read()
    barcodes = pyzbar.decode(frame)
    for bc in barcodes:
        id_detectado = bc.data.decode('utf-8').strip()
        bipar_na_conferencia(id_detectado)
        time.sleep(1.5) # Delay curto para não ler o mesmo item várias vezes

    cv2.imshow("Modo Conferência - UDESC", frame)
    if cv2.waitKey(1) & 0xFF == ord('q'): break