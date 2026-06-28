#!/usr/bin/env python3
"""
install_deps.py
================

INSTALAÇÃO MANUAL (OPCIONAL) das dependências do FolderOS.

Desde a versão atual, o próprio `kernel.py` detecta automaticamente
se as dependências estão ausentes e as instala sozinho, exibindo uma
tela de configuração inicial na primeira execução — não é necessário
rodar este script manualmente em uso normal.

Este script é mantido como alternativa para:
    - Pré-instalar as dependências antes de distribuir a pasta do
      FolderOS (ex: preparar um pendrive já configurado).
    - Reinstalar/reparar ./libs manualmente, caso necessário.
    - Ambientes onde a tela gráfica de configuração não é desejada.

Instala tudo DENTRO da pasta do projeto (./libs), em vez de alterar o
Python global da máquina, preservando a portabilidade total do
sistema.

Uso:
    python install_deps.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent
PASTA_LIBS = RAIZ_PROJETO / "libs"
ARQUIVO_REQUISITOS = RAIZ_PROJETO / "requirements.txt"


def instalar_dependencias() -> None:
    PASTA_LIBS.mkdir(parents=True, exist_ok=True)

    if not ARQUIVO_REQUISITOS.exists():
        print(f"[FolderOS] Arquivo '{ARQUIVO_REQUISITOS.name}' não encontrado em {RAIZ_PROJETO}.")
        sys.exit(1)

    comando = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--target",
        str(PASTA_LIBS),
        "-r",
        str(ARQUIVO_REQUISITOS),
    ]

    print(f"[FolderOS] Instalando dependências locais em: {PASTA_LIBS}")
    print(f"[FolderOS] Comando: {' '.join(comando)}\n")

    resultado = subprocess.run(comando)
    if resultado.returncode != 0:
        print("\n[FolderOS] Falha na instalação das dependências. Verifique a saída do pip acima.")
        sys.exit(resultado.returncode)

    print("\n[FolderOS] Dependências instaladas com sucesso em ./libs.")
    print("[FolderOS] Você já pode executar: python kernel.py")


if __name__ == "__main__":
    instalar_dependencias()
