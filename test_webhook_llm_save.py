"""Testes offline de webhook_llm_save.py — LLM mockado, CSV em tmp."""

import json
import threading
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path

import pytest
from pydantic import ValidationError

import webhook_llm_save as mod


def test_salvar_csv_cria_header_e_anexa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    csv_path = tmp_path / "resultados.csv"
    monkeypatch.setattr(mod, "CSV_PATH", csv_path)
    mod.salvar_csv("primeiro", mod.Classificacao(categoria="urgente", confianca=0.9))
    mod.salvar_csv("segundo", mod.Classificacao(categoria="spam", confianca=0.2))
    linhas = csv_path.read_text(encoding="utf-8").splitlines()
    assert linhas[0] == ",".join(mod.CSV_HEADER)
    assert len(linhas) == 3
    assert ",primeiro,urgente,0.90" in linhas[1]
    assert ",segundo,spam,0.20" in linhas[2]


def test_extrair_json() -> None:
    texto = 'texto ```json\n{"categoria": "spam", "confianca": 0.4}\n``` fim'
    assert mod._extrair_json(texto) == '{"categoria": "spam", "confianca": 0.4}'


def test_classificacao_valida_limites() -> None:
    with pytest.raises(ValidationError):
        mod.Classificacao(categoria="urgente", confianca=-0.1)


def test_cliente_sem_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        mod._cliente()


def _post(porta: int, caminho: str, corpo: bytes) -> tuple[int, dict]:
    req = urllib.request.Request(
        f"http://127.0.0.1:{porta}{caminho}",
        data=corpo,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_handler_processa_e_persiste(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    csv_path = tmp_path / "resultados.csv"
    monkeypatch.setattr(mod, "CSV_PATH", csv_path)
    monkeypatch.setattr(mod, "_cliente", lambda: object())
    monkeypatch.setattr(
        mod,
        "classificar",
        lambda cliente, texto: mod.Classificacao(categoria="urgente", confianca=0.9),
    )
    servidor = HTTPServer(("127.0.0.1", 0), mod.WebhookHandler)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    try:
        porta = servidor.server_address[1]
        status, body = _post(porta, "/webhook", json.dumps({"texto": "pedido atrasou"}).encode())
        assert status == 200
        assert body["categoria"] == "urgente"
        assert ",pedido atrasou,urgente,0.90" in csv_path.read_text(encoding="utf-8")
    finally:
        servidor.shutdown()
        servidor.server_close()


def test_handler_rejeita_payload_invalido(monkeypatch: pytest.MonkeyPatch) -> None:
    servidor = HTTPServer(("127.0.0.1", 0), mod.WebhookHandler)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    try:
        porta = servidor.server_address[1]
        status, body = _post(porta, "/webhook", b"isto nao e json")
        assert status == 400
        assert "erro" in body
        status, _body = _post(porta, "/outra", b"{}")
        assert status == 404
    finally:
        servidor.shutdown()
        servidor.server_close()
