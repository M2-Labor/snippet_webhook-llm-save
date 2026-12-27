"""Servidor webhook que recebe texto, classifica via LLM e persiste em CSV."""

from __future__ import annotations

import csv
import json
import os
import re
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Literal

from openai import APIError, OpenAI
from pydantic import BaseModel, Field, ValidationError

CSV_PATH = Path("resultados.csv")
CSV_HEADER = ["timestamp", "texto", "categoria", "confianca"]
MODELO = os.environ.get("MODELO", "deepseek/deepseek-v4.1-flash-1214")


class Classificacao(BaseModel):
    """Schema esperado da resposta do LLM."""

    categoria: Literal["urgente", "normal", "spam"]
    confianca: float = Field(ge=0.0, le=1.0)


def _extrair_json(texto: str) -> str:
    """Remove cercas de markdown e texto antes/depois do JSON."""
    texto = texto.strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", texto)
    if match:
        texto = match.group(1).strip()
    inicio = texto.find("{")
    fim = texto.rfind("}")
    if inicio != -1 and fim != -1 and fim > inicio:
        return texto[inicio : fim + 1]
    return texto


def _cliente() -> OpenAI:
    """Retorna cliente OpenAI apontando para OpenRouter."""
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY não definida no ambiente")
    return OpenAI(base_url="https://openrouter.ai/api/v1", api_key=api_key)


def classificar(cliente: OpenAI, texto: str) -> Classificacao:
    """Classifica texto via LLM e valida o JSON contra o schema Pydantic."""
    resposta = cliente.chat.completions.create(
        model=MODELO,
        messages=[
            {
                "role": "system",
                "content": (
                    "Classifique a mensagem do cliente. "
                    "Responda APENAS com JSON válido, sem texto antes ou depois: "
                    '{"categoria": "urgente|normal|spam", "confianca": 0.0-1.0}'
                ),
            },
            {"role": "user", "content": texto},
        ],
        response_format={"type": "json_object"},
        temperature=0,
    )
    conteudo = resposta.choices[0].message.content
    if not conteudo:
        raise ValueError("LLM retornou conteúdo vazio")
    dados = json.loads(_extrair_json(conteudo))
    return Classificacao.model_validate(dados)


def salvar_csv(texto: str, classificacao: Classificacao) -> None:
    """Anexa uma linha ao CSV (cria com header se não existir)."""
    novo = not CSV_PATH.exists()
    with CSV_PATH.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if novo:
            writer.writerow(CSV_HEADER)
        writer.writerow([
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            texto,
            classificacao.categoria,
            f"{classificacao.confianca:.2f}",
        ])


class WebhookHandler(BaseHTTPRequestHandler):
    """Handler que aceita POST em /webhook, processa e responde JSON."""

    def do_POST(self) -> None:
        if self.path != "/webhook":
            self._responder(404, {"erro": "rota não encontrada"})
            return

        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b""

        try:
            payload = json.loads(raw.decode("utf-8"))
            texto = payload.get("texto")
            if not texto or not isinstance(texto, str):
                raise ValueError("campo 'texto' ausente ou inválido")
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as e:
            self._responder(400, {"erro": str(e)})
            return

        try:
            classificacao = classificar(_cliente(), texto)
            salvar_csv(texto, classificacao)
            resultado = {
                "texto": texto,
                "categoria": classificacao.categoria,
                "confianca": classificacao.confianca,
            }
            print(f"WEBHOOK PROCESSADO: {json.dumps(resultado, ensure_ascii=False)}", flush=True)
            self._responder(200, resultado)
        except (APIError, ValueError, ValidationError) as e:
            print(f"[ERRO] {e}", flush=True)
            self._responder(500, {"erro": str(e)})

    def _responder(self, status: int, body: dict) -> None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args) -> None:
        """Silencia log padrão do http.server."""
        pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    print(f"Servidor ouvindo em http://localhost:{port} (Ctrl+C para parar)", flush=True)
    HTTPServer(("", port), WebhookHandler).serve_forever()