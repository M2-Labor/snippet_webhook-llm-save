"""Setup + demo end-to-end do snippet webhook-llm-save em um comando.

Cria venv, instala requirements, sobe o servidor em background, envia 3 POSTs
de teste, imprime o CSV gerado e encerra o servidor.

Uso:
    python run.py
"""

from __future__ import annotations

import json
import os
import socket
import subprocess  # nosec B404 - bootstrap local cria .venv e roda o alvo
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

VENV_DIR = Path(".venv")
REQUIREMENTS = Path("requirements.txt")
SERVER_SCRIPT = Path("webhook_llm_save.py")
CSV_PATH = Path("resultados.csv")

CASOS_TESTE = [
    {"texto": "meu pedido atrasou 5 dias e ninguém responde"},
    {"texto": "qual o horário de funcionamento?"},
    {"texto": "PROMOÇÃO IMPERDÍVEL clique aqui e ganhe prêmio"},
]


def _venv_python(venv_dir: Path) -> Path:
    """Retorna o caminho do interpretador dentro do venv."""
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _ensure_venv() -> Path:
    """Cria o venv se não existir."""
    if VENV_DIR.exists():
        print(f"[setup] venv já existe em {VENV_DIR}/")
        return VENV_DIR
    print(f"[setup] criando venv em {VENV_DIR}/ ...")
    subprocess.check_call([sys.executable, "-m", "venv", str(VENV_DIR)])  # nosec B603 - args fixos
    return VENV_DIR


def _install_requirements(py: Path) -> None:
    """Instala requirements.txt no venv."""
    if not REQUIREMENTS.exists():
        print(f"[setup] aviso: {REQUIREMENTS} não encontrado, pulando pip install")
        return
    print("[setup] instalando dependências ...")
    subprocess.check_call(  # nosec B603 - args fixos do bootstrap
        [str(py), "-m", "pip", "install", "-q",
         "--disable-pip-version-check", "-r", str(REQUIREMENTS)]
    )


def _wait_server(port: int, timeout: float = 10.0) -> None:
    """Aguarda o servidor aceitar conexões na porta."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("localhost", port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"servidor não respondeu em {timeout}s")


def _post_json(url: str, payload: dict) -> tuple[int, dict]:
    """Envia POST JSON e retorna (status, body)."""
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # nosec B310 - localhost de teste
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def main() -> None:
    """Orquestra: venv -> install -> server -> POSTs -> CSV -> stop."""
    if not os.environ.get("OPENROUTER_API_KEY"):
        sys.exit("Defina OPENROUTER_API_KEY no ambiente (veja .env.example)")

    if CSV_PATH.exists():
        CSV_PATH.unlink()
        print(f"[setup] CSV antigo removido: {CSV_PATH}")

    venv_dir = _ensure_venv()
    py = _venv_python(venv_dir)
    _install_requirements(py)

    port = int(os.environ.get("PORT", "8000"))
    env = os.environ.copy()
    env["PORT"] = str(port)

    print(f"[run] subindo servidor em background (porta {port}) ...")
    server = subprocess.Popen([str(py), "-u", str(SERVER_SCRIPT)], env=env)  # nosec B603 - args fixos

    try:
        _wait_server(port)
        print(f"[run] servidor pronto em http://localhost:{port}\n")

        for i, caso in enumerate(CASOS_TESTE, 1):
            print(f"[{i}/{len(CASOS_TESTE)}] POST {json.dumps(caso, ensure_ascii=False)}")
            status, body = _post_json(f"http://localhost:{port}/webhook", caso)
            print(f"       → {status} {json.dumps(body, ensure_ascii=False)}\n")

        time.sleep(0.5)  # dar tempo do CSV ser escrito

        if CSV_PATH.exists():
            print(f"[run] conteúdo de {CSV_PATH}:")
            print(CSV_PATH.read_text(encoding="utf-8"))
        else:
            print(f"[aviso] {CSV_PATH} não foi criado")

    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
        print("[run] servidor encerrado")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f"[erro] comando falhou com código {e.returncode}")
    except Exception as e:  # noqa: BLE001 (handler top-level do CLI)
        sys.exit(f"[erro] {e}")