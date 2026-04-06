import requests

TOKEN = "8150001486:AAGB2CsnHpkLwU73hA6G3R7srEp7peLm-5Y"
url = f"https://api.telegram.org/bot{TOKEN}/getUpdates"

response = requests.get(url).json()
print(response) 
# Procure pelo campo 'id' dentro de 'chat' que começa com um sinal de menos (-)