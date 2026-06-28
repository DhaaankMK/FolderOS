"""
core/registry.py
=================

Registro do Sistema do FolderOS.

Implementa um pequeno banco de chave/valor persistente, baseado em
SQLite (módulo padrão do Python, sem dependências externas), que
armazena toda a configuração e o estado do Kernel:

    - Apps instalados e seus metadados
    - Preferências de janelas (posição, tamanho, foco)
    - Configurações gerais do sistema
    - Histórico de eventos relevantes

O arquivo físico reside em System/registry.db, dentro da sandbox
gerenciada pelo VirtualFileSystem, garantindo portabilidade total:
basta copiar a pasta do FolderOS para outro computador para levar
todo o estado do sistema junto.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional


class SystemRegistry:
    """Registro persistente de configuração e estado do FolderOS."""

    def __init__(self, caminho_db: Path):
        self.caminho_db = Path(caminho_db)
        self.caminho_db.parent.mkdir(parents=True, exist_ok=True)
        self._conexao = sqlite3.connect(str(self.caminho_db), check_same_thread=False)
        self._conexao.execute("PRAGMA journal_mode=WAL;")
        self._criar_esquema()

    # ------------------------------------------------------------------
    def _criar_esquema(self) -> None:
        cursor = self._conexao.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS registro (
                chave TEXT PRIMARY KEY,
                valor TEXT NOT NULL,
                atualizado_em REAL NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS eventos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                categoria TEXT NOT NULL,
                mensagem TEXT NOT NULL,
                criado_em REAL NOT NULL
            )
            """
        )
        self._conexao.commit()

    # ------------------------------------------------------------------
    # Chave / valor
    # ------------------------------------------------------------------
    def definir(self, chave: str, valor: Any) -> None:
        valor_serializado = json.dumps(valor, ensure_ascii=False)
        self._conexao.execute(
            """
            INSERT INTO registro (chave, valor, atualizado_em)
            VALUES (?, ?, ?)
            ON CONFLICT(chave) DO UPDATE SET
                valor = excluded.valor,
                atualizado_em = excluded.atualizado_em
            """,
            (chave, valor_serializado, time.time()),
        )
        self._conexao.commit()

    def obter(self, chave: str, padrao: Optional[Any] = None) -> Any:
        cursor = self._conexao.execute(
            "SELECT valor FROM registro WHERE chave = ?", (chave,)
        )
        linha = cursor.fetchone()
        if linha is None:
            return padrao
        return json.loads(linha[0])

    def remover(self, chave: str) -> None:
        self._conexao.execute("DELETE FROM registro WHERE chave = ?", (chave,))
        self._conexao.commit()

    def todas_as_chaves(self) -> list[str]:
        cursor = self._conexao.execute("SELECT chave FROM registro")
        return [linha[0] for linha in cursor.fetchall()]

    # ------------------------------------------------------------------
    # Log de eventos do sistema
    # ------------------------------------------------------------------
    def registrar_evento(self, categoria: str, mensagem: str) -> None:
        self._conexao.execute(
            "INSERT INTO eventos (categoria, mensagem, criado_em) VALUES (?, ?, ?)",
            (categoria, mensagem, time.time()),
        )
        self._conexao.commit()

    def eventos_recentes(self, limite: int = 50) -> list[tuple]:
        cursor = self._conexao.execute(
            "SELECT categoria, mensagem, criado_em FROM eventos "
            "ORDER BY id DESC LIMIT ?",
            (limite,),
        )
        return cursor.fetchall()

    # ------------------------------------------------------------------
    def fechar(self) -> None:
        self._conexao.close()
