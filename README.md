# 📦 Armário IoT — Empréstimo de materiais

Site em Streamlit para controlar o empréstimo dos materiais do projeto.

- **Qualquer pessoa** abre o link, vê os materiais separados pelas mesmas categorias da planilha
  (Módulos, Atuadores, Potência, Sensores, Conectividade, Equipamentos), com foto e situação,
  monta um pedido com um ou mais itens e recebe um **protocolo**.
- **Bolsista ou coordenação** entram no painel com usuário e senha e **aprovam ou recusam**
  (a recusa exige motivo, que o solicitante vê). Recebem aviso no Telegram a cada pedido novo.
- O solicitante acompanha o pedido com **protocolo + matrícula**.
- O painel registra **devoluções** (inclusive parciais e itens que voltaram com defeito),
  **empréstimos presenciais**, mostra **atrasos**, permite **cadastrar/editar itens e fotos**,
  baixar **histórico em CSV** e fazer a **conferência do armário** (leitor USB, digitação ou Raspberry).

## Como funciona um pedido

```
Disponível ──(pedido)──> Em análise ──(aprovar)──> Emprestado ──(devolução)──> Disponível
                              │                                     └─(voltou com defeito)─> Em manutenção
                              └──(recusar / cancelar)──> Disponível
```

Enquanto um item está "em análise" ninguém mais consegue pedir o mesmo item, e a aprovação
confere de novo se tudo continua disponível (evita duas pessoas aprovarem o mesmo item).

## Estrutura

```
app.py                      # arquivo principal (o Streamlit Cloud roda este)
paginas/
  catalogo.py               # catálogo público + pedido
  meu_pedido.py             # acompanhar pedido
  admin.py                  # painel (login)
nucleo/
  config.py                 # categorias e status
  servicos.py               # regras de negócio (sem Streamlit, testável)
  banco.py                  # Firebase ou JSON local, mesma interface
  auth.py                   # senha com hash PBKDF2
  notificacao.py            # Telegram
  interface.py              # conexão, fotos, etiquetas de status
dados/inventario_inicial.json   # gerado da planilha
imagens/                    # fotos dos itens (extraídas da planilha)
scripts/
  importar_planilha.py      # planilha .xlsx -> inventario_inicial.json + imagens/
  gerar_hash_senha.py       # cria a senha dos admins
  gerar_etiquetas.py        # PDF de etiquetas com QR code
  conferencia_raspberry.py  # conferência com câmera no Raspberry
  descobrir_chat_telegram.py
tests/test_servicos.py      # testes das regras
firebase.rules.json         # regras do banco (bloqueia acesso direto)
```

## Rodar no seu PC (sem Firebase)

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
streamlit run app.py
```

Sem `secrets.toml`, o site entra em **modo de teste**: os dados ficam em `dados/banco_local.json`
e o painel tem um botão "Entrar como administrador de teste". Na aba **Inventário**, clique em
**Sincronizar agora** para carregar os itens da planilha.

Testes das regras: `python -m pytest -q`

## Colocar no ar (Streamlit Community Cloud)

1. **Firebase** (Realtime Database que você já criou):
   - Em *Realtime Database → Regras*, cole o conteúdo de `firebase.rules.json` e publique.
     O site usa a conta de serviço (que ignora as regras), então ninguém de fora consegue ler
     os dados dos alunos direto pela URL do banco.
   - Em *Configurações do projeto → Contas de serviço*, gere uma **nova chave privada** (.json).
     Guarde fora da pasta do projeto.
2. **Senhas dos admins**: `python scripts/gerar_hash_senha.py` (uma vez para cada pessoa).
3. **Telegram** (opcional): crie um token novo no @BotFather, coloque o bot no grupo e rode
   `TELEGRAM_TOKEN="..." python scripts/descobrir_chat_telegram.py` para achar o `chat_id`.
4. Suba o projeto para o GitHub (confira `git status`: **nenhum `.json` de chave nem `secrets.toml`**).
5. Em [share.streamlit.io](https://share.streamlit.io) → *Create app* → escolha o repositório,
   arquivo principal `app.py`.
6. Em *Advanced settings → Secrets*, cole o conteúdo baseado em `.streamlit/secrets.toml.exemplo`.
7. Abra o site → **Administração** → aba **Inventário** → **Sincronizar agora**.

O link `https://SEU-APP.streamlit.app` é o que vai no README do GitHub / para os alunos.
O painel fica em `https://SEU-APP.streamlit.app/admin`.

## Atualizar a partir da planilha

```bash
python scripts/importar_planilha.py caminho/material.xlsx
git add dados imagens && git commit -m "Atualiza inventário" && git push
```

Depois, no painel: **Inventário → Sincronizar agora**. Itens novos entram; nos existentes só
categoria e foto mudam (e a descrição, se estiver vazia). Nome, status e empréstimos ficam como estão.

> ⚠️ **A numeração da planilha não é a das etiquetas coladas nos itens.** Quem manda é a
> etiqueta (é ela que está no banco). O arquivo `dados/mapa_etiquetas.json` liga cada ID de
> etiqueta à linha da planilha de onde vêm descrição, categoria e foto. Para um item novo,
> acrescente uma linha nesse mapa antes de rodar o script.

A importação lê as fotos que estão **dentro das células** da coluna "Imagem" e entende as
anotações da planilha:

| Na planilha | No sistema |
|---|---|
| nome na coluna ao lado da foto (ex.: "Leo") | Emprestado, com essa pessoa |
| "(Emprestada Fulano)" no nome | Emprestado, com Fulano |
| "(Em uso no X)" no nome | Indisponível, obs. "Em uso no X" |
| "(emprestada?)" na descrição | Indisponível, obs. "Conferir" |
| "TESTAR" na descrição | Em manutenção |

Itens cadastrados direto pelo painel não precisam da planilha (a foto enviada fica no Firebase).

## Etiquetas e conferência

- `python scripts/gerar_etiquetas.py` gera `etiquetas.pdf` (QR com o ID). Para um item novo:
  `python scripts/gerar_etiquetas.py "IOTA0=Servo SG90"`.
- Na aba **Conferência**: *Iniciar conferência*, depois bipe as etiquetas. Um **leitor USB de
  QR/código de barras** funciona em qualquer PC (ele "digita" o ID e aperta Enter no campo).
  Itens emprestados não contam como sumidos. Ao final, *Finalizar e salvar relatório*.
- Raspberry com câmera: veja as instruções no topo de `scripts/conferencia_raspberry.py`.

## Ideias para depois

- E-mail automático ao solicitante quando o pedido for aprovado/recusado e lembrete 1 dia antes
  do prazo (SMTP com senha de app, ou um bot no Telegram para o aluno).
- Agenda de reservas por data (hoje o item fica preso desde o pedido até a devolução).
- Login dos alunos com conta Google institucional (`st.login`, OIDC).
