"""Constantes do sistema: categorias (iguais às da planilha) e status."""

# Ordem e prefixos iguais aos da planilha "material.xlsx".
# O prefixo é usado para gerar o próximo ID quando um item novo é cadastrado.
CATEGORIAS = {
    "Módulos": {"prefixo": "IOTM", "icone": "🧠"},
    "Atuadores": {"prefixo": "IOTA", "icone": "⚙️"},
    "Potência": {"prefixo": "IOTPOT", "icone": "🔌"},
    "Sensores": {"prefixo": "IOTP", "icone": "🌡️"},
    "Conectividade": {"prefixo": "IOTC", "icone": "📡"},
    "Equipamentos": {"prefixo": "IOTEQP", "icone": "🔊"},
}

# Status de um ITEM do inventário
ITEM_DISPONIVEL = "disponivel"
ITEM_EMPRESTADO = "emprestado"
ITEM_MANUTENCAO = "manutencao"
ITEM_INDISPONIVEL = "indisponivel"

STATUS_ITEM = {
    ITEM_DISPONIVEL: "Disponível",
    ITEM_EMPRESTADO: "Emprestado",
    ITEM_MANUTENCAO: "Em manutenção / teste",
    ITEM_INDISPONIVEL: "Indisponível",
}

# Status de uma SOLICITAÇÃO
PED_PENDENTE = "pendente"
PED_APROVADO = "aprovado"      # aprovado = material entregue / em posse do solicitante
PED_RECUSADO = "recusado"
PED_DEVOLVIDO = "devolvido"
PED_CANCELADO = "cancelado"

STATUS_PEDIDO = {
    PED_PENDENTE: "⏳ Aguardando análise",
    PED_APROVADO: "✅ Aprovado (em empréstimo)",
    PED_RECUSADO: "❌ Recusado",
    PED_DEVOLVIDO: "📥 Devolvido",
    PED_CANCELADO: "🚫 Cancelado pelo solicitante",
}

VINCULOS = [
    "Aluno(a) de graduação",
    "Aluno(a) de pós-graduação",
    "Bolsista do projeto",
    "Professor(a) / Servidor(a)",
    "Externo(a)",
]

# Prazo máximo de empréstimo que o solicitante pode escolher (dias)
PRAZO_MAXIMO_DIAS = 60

FUSO = "America/Sao_Paulo"
