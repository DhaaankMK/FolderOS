"""
core/vfs.py
===========

Sistema de Arquivos Virtual (Virtual File System - VFS) do FolderOS.

Responsabilidade:
    Garantir que todo e qualquer acesso a arquivos feito pelo Kernel ou
    pelos módulos de aplicação ocorra EXCLUSIVAMENTE dentro da pasta raiz
    do projeto ("sandbox"). Nenhuma operação de leitura, escrita, criação
    ou remoção pode escapar dessa raiz, mesmo que o caminho fornecido
    contenha tentativas de travessia de diretório (ex: "../../etc/passwd").

Este módulo utiliza exclusivamente pathlib e a biblioteca padrão do
Python, não exigindo nenhuma dependência externa.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Iterator, Union

PathLike = Union[str, Path]


class ViolacaoDeSandboxError(Exception):
    """Lançada quando uma operação tenta acessar um caminho fora da raiz do FolderOS."""


class VirtualFileSystem:
    """
    Camada de abstração de acesso a arquivos, restrita à pasta raiz do FolderOS.

    Todas as operações recebem caminhos RELATIVOS à raiz do sistema.
    Internamente, cada caminho é resolvido e validado para garantir que
    permanece dentro da raiz antes de qualquer operação de I/O.
    """

    def __init__(self, raiz: PathLike):
        self.raiz: Path = Path(raiz).expanduser().resolve()
        self.raiz.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Resolução e validação de caminhos
    # ------------------------------------------------------------------
    def resolver(self, caminho_relativo: PathLike) -> Path:
        """
        Converte um caminho relativo em um caminho absoluto, validando
        que o resultado final está contido dentro da raiz da sandbox.

        Levanta ViolacaoDeSandboxError caso o caminho resolvido escape da raiz.
        """
        candidato = (self.raiz / caminho_relativo).resolve()

        try:
            candidato.relative_to(self.raiz)
        except ValueError:
            raise ViolacaoDeSandboxError(
                f"Acesso negado: o caminho '{caminho_relativo}' resolve para "
                f"fora da sandbox do FolderOS ({self.raiz})."
            )
        return candidato

    # ------------------------------------------------------------------
    # Operações de leitura
    # ------------------------------------------------------------------
    def existe(self, caminho_relativo: PathLike) -> bool:
        return self.resolver(caminho_relativo).exists()

    def ler_texto(self, caminho_relativo: PathLike, encoding: str = "utf-8") -> str:
        return self.resolver(caminho_relativo).read_text(encoding=encoding)

    def ler_bytes(self, caminho_relativo: PathLike) -> bytes:
        return self.resolver(caminho_relativo).read_bytes()

    def listar(self, caminho_relativo: PathLike = ".") -> Iterator[Path]:
        destino = self.resolver(caminho_relativo)
        if not destino.is_dir():
            raise NotADirectoryError(f"'{caminho_relativo}' não é um diretório.")
        for item in destino.iterdir():
            yield item.relative_to(self.raiz)

    # ------------------------------------------------------------------
    # Operações de escrita
    # ------------------------------------------------------------------
    def escrever_texto(
        self, caminho_relativo: PathLike, conteudo: str, encoding: str = "utf-8"
    ) -> None:
        destino = self.resolver(caminho_relativo)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(conteudo, encoding=encoding)

    def escrever_bytes(self, caminho_relativo: PathLike, conteudo: bytes) -> None:
        destino = self.resolver(caminho_relativo)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(conteudo)

    def criar_diretorio(self, caminho_relativo: PathLike) -> None:
        self.resolver(caminho_relativo).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Operações de remoção e movimentação
    # ------------------------------------------------------------------
    def remover_arquivo(self, caminho_relativo: PathLike) -> None:
        destino = self.resolver(caminho_relativo)
        if destino.exists():
            destino.unlink()

    def remover_diretorio(self, caminho_relativo: PathLike) -> None:
        destino = self.resolver(caminho_relativo)
        if destino.exists():
            shutil.rmtree(destino)

    def mover(self, origem_relativa: PathLike, destino_relativo: PathLike) -> None:
        origem = self.resolver(origem_relativa)
        destino = self.resolver(destino_relativo)
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(origem), str(destino))

    def copiar(self, origem_relativa: PathLike, destino_relativo: PathLike) -> None:
        origem = self.resolver(origem_relativa)
        destino = self.resolver(destino_relativo)
        destino.parent.mkdir(parents=True, exist_ok=True)
        if origem.is_dir():
            shutil.copytree(origem, destino, dirs_exist_ok=True)
        else:
            shutil.copy2(origem, destino)

    # ------------------------------------------------------------------
    # Conveniência
    # ------------------------------------------------------------------
    def caminho_absoluto(self, caminho_relativo: PathLike) -> Path:
        """Retorna o caminho absoluto validado, útil para passar a APIs externas."""
        return self.resolver(caminho_relativo)
