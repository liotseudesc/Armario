"""
Camada de acesso a dados.

Duas implementações com a MESMA interface (get/set/update/push/delete):
  - BancoFirebase: Firebase Realtime Database (produção, no Streamlit Cloud)
  - BancoLocal:    arquivo JSON no disco (para testar no seu PC sem Firebase)

O resto do sistema só conversa com essa interface, então dá para trocar
de banco sem mexer nas regras de negócio.

Estrutura no banco:
  inventario/<ID>            -> item
  solicitacoes/<PROTOCOLO>   -> pedido de empréstimo
  imagens_extra/<ID>         -> foto enviada pelo painel (base64)
  auditoria_atual            -> conferência em andamento
  historico_auditorias/<id>  -> relatórios de conferência
"""
import copy
import json
import threading
import uuid
from pathlib import Path


def _partes(caminho: str):
    return [p for p in caminho.strip("/").split("/") if p]


class BancoLocal:
    """Banco em arquivo JSON. Imita o comportamento do Firebase."""

    _trava = threading.Lock()

    def __init__(self, arquivo: Path):
        self.arquivo = Path(arquivo)
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        if not self.arquivo.exists():
            self.arquivo.write_text("{}", encoding="utf-8")

    def _ler(self):
        try:
            return json.loads(self.arquivo.read_text(encoding="utf-8") or "{}")
        except json.JSONDecodeError:
            return {}

    def _gravar(self, dados):
        tmp = self.arquivo.with_suffix(".tmp")
        tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.arquivo)

    @staticmethod
    def _limpar(valor):
        """Firebase não guarda None nem dicionários/listas vazios."""
        if isinstance(valor, dict):
            limpo = {k: BancoLocal._limpar(v) for k, v in valor.items()}
            return {k: v for k, v in limpo.items() if v not in (None, {}, [])}
        if isinstance(valor, list):
            return [BancoLocal._limpar(v) for v in valor]
        return valor

    def get(self, caminho: str):
        no = self._ler()
        for p in _partes(caminho):
            if not isinstance(no, dict) or p not in no:
                return None
            no = no[p]
        return copy.deepcopy(no)

    def set(self, caminho: str, valor):
        with self._trava:
            dados = self._ler()
            partes = _partes(caminho)
            no = dados
            for p in partes[:-1]:
                no = no.setdefault(p, {})
            valor = self._limpar(valor)
            if valor in (None, {}, []):
                no.pop(partes[-1], None)
            else:
                no[partes[-1]] = valor
            self._gravar(dados)

    def update(self, caminho: str, campos: dict):
        with self._trava:
            dados = self._ler()
            no = dados
            for p in _partes(caminho):
                no = no.setdefault(p, {})
            for chave, valor in campos.items():
                # suporta "a/b": valor (atualização em vários níveis, como no Firebase)
                sub = no
                ps = _partes(chave)
                for p in ps[:-1]:
                    sub = sub.setdefault(p, {})
                valor = self._limpar(valor)
                if valor in (None, {}, []):
                    sub.pop(ps[-1], None)
                else:
                    sub[ps[-1]] = valor
            self._gravar(dados)

    def push(self, caminho: str, valor) -> str:
        chave = uuid.uuid4().hex[:12]
        self.set(f"{caminho}/{chave}", valor)
        return chave

    def delete(self, caminho: str):
        self.set(caminho, None)


class BancoFirebase:
    """Firebase Realtime Database via firebase-admin."""

    def __init__(self, credenciais: dict, url: str):
        import firebase_admin
        from firebase_admin import credentials, db

        if not firebase_admin._apps:
            firebase_admin.initialize_app(credentials.Certificate(credenciais), {"databaseURL": url})
        self._db = db

    def _ref(self, caminho):
        return self._db.reference("/" + caminho.strip("/"))

    def get(self, caminho):
        return self._ref(caminho).get()

    def set(self, caminho, valor):
        if valor is None:
            self._ref(caminho).delete()
        else:
            self._ref(caminho).set(valor)

    def update(self, caminho, campos):
        self._ref(caminho).update(campos)

    def push(self, caminho, valor):
        return self._ref(caminho).push(valor).key

    def delete(self, caminho):
        self._ref(caminho).delete()
