"""
core/module_loader.py
======================

Carregador dinâmico de módulos de aplicação do FolderOS.

Cada "app" do FolderOS é um arquivo .py dentro da pasta /Apps que
expõe, no mínimo, a seguinte interface (contrato de aplicação):

    METADADOS: dict
        {
            "nome": "Nome de Exibição",
            "versao": "1.0.0",
            "descricao": "Texto curto descritivo",
        }

    def criar_janela(master, vfs, registry) -> objeto janela (customtkinter.CTkToplevel)
        Função obrigatória, chamada pelo Kernel para instanciar a
        interface do app. Recebe:
            master   -> janela raiz do Kernel (customtkinter.CTk)
            vfs      -> instância de VirtualFileSystem (sandbox)
            registry -> instância de SystemRegistry (estado persistente)
        Deve retornar o objeto de janela criado (CTkToplevel), que o
        Kernel passará a gerenciar (foco, fechamento, ciclo de vida).

Antes de qualquer importação, o ModuleLoader aciona o SecurityManager
para uma varredura heurística do código-fonte. Módulos com padrões de
alto risco não são bloqueados automaticamente (para não impedir usos
legítimos), mas geram um alerta registrado e podem ser recusados de
acordo com a política de segurança configurada (modo estrito).
"""

from __future__ import annotations

import importlib.util
import sys
import types
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from core.security import SecurityManager


@dataclass
class AplicacaoCarregada:
    nome_arquivo: str
    caminho: Path
    modulo: types.ModuleType
    metadados: dict = field(default_factory=dict)


class ErroDeCarregamentoError(Exception):
    """Lançada quando um módulo de aplicação não pode ser carregado com segurança."""


class ModuleLoader:
    """
    Responsável por descobrir, validar e importar dinamicamente os
    módulos de aplicação localizados em /Apps.
    """

    def __init__(self, pasta_apps: Path, security_manager: SecurityManager, modo_estrito: bool = False):
        self.pasta_apps = Path(pasta_apps)
        self.security_manager = security_manager
        self.modo_estrito = modo_estrito
        self._cache: dict[str, AplicacaoCarregada] = {}

    # ------------------------------------------------------------------
    def descobrir_apps(self) -> list[Path]:
        """Retorna a lista de arquivos .py elegíveis dentro de /Apps (ignora arquivos iniciados por '_')."""
        if not self.pasta_apps.is_dir():
            return []
        return sorted(
            arquivo
            for arquivo in self.pasta_apps.glob("*.py")
            if not arquivo.name.startswith("_")
        )

    # ------------------------------------------------------------------
    def carregar(self, caminho_modulo: Path, forcar_recarregar: bool = False) -> AplicacaoCarregada:
        """
        Carrega (ou recupera do cache) um módulo de aplicação, após
        executar a análise heurística de segurança.
        """
        chave_cache = str(caminho_modulo.resolve())
        if not forcar_recarregar and chave_cache in self._cache:
            return self._cache[chave_cache]

        # 1) Análise heurística antes de importar o código.
        alertas = self.security_manager.analisar_modulo(caminho_modulo)
        if alertas:
            mensagem = (
                f"Padrões suspeitos encontrados em '{caminho_modulo.name}': "
                + "; ".join(alertas)
            )
            self.security_manager.registrar_evento("ALERTA", mensagem)
            if self.modo_estrito:
                self.security_manager.colocar_em_quarentena(caminho_modulo, mensagem)
                raise ErroDeCarregamentoError(
                    f"Módulo '{caminho_modulo.name}' foi colocado em quarentena "
                    f"(modo estrito ativo). Motivos: {alertas}"
                )

        # 2) Verificação de integridade contra a baseline (se existir).
        caminho_relativo = str(caminho_modulo.relative_to(self.pasta_apps.parent))
        if not self.security_manager.verificar_integridade(caminho_relativo, caminho_modulo):
            mensagem = f"Integridade comprometida: '{caminho_modulo.name}' foi modificado desde o último registro."
            self.security_manager.registrar_evento("CRITICO", mensagem)
            if self.modo_estrito:
                self.security_manager.colocar_em_quarentena(caminho_modulo, mensagem)
                raise ErroDeCarregamentoError(mensagem)

        # 3) Importação dinâmica real do módulo.
        nome_modulo = f"folderos_app_{caminho_modulo.stem}"
        especificacao = importlib.util.spec_from_file_location(nome_modulo, caminho_modulo)
        if especificacao is None or especificacao.loader is None:
            raise ErroDeCarregamentoError(f"Não foi possível criar especificação para '{caminho_modulo.name}'.")

        modulo = importlib.util.module_from_spec(especificacao)
        sys.modules[nome_modulo] = modulo
        try:
            especificacao.loader.exec_module(modulo)
        except Exception as erro:
            del sys.modules[nome_modulo]
            self.security_manager.registrar_evento(
                "ERRO", f"Falha ao executar '{caminho_modulo.name}': {erro}"
            )
            raise ErroDeCarregamentoError(
                f"Erro ao importar o módulo '{caminho_modulo.name}': {erro}"
            ) from erro

        if not hasattr(modulo, "criar_janela"):
            raise ErroDeCarregamentoError(
                f"O módulo '{caminho_modulo.name}' não implementa a função obrigatória 'criar_janela'."
            )

        # 4) Atualiza a baseline de integridade após carregamento bem-sucedido.
        self.security_manager.atualizar_baseline(caminho_relativo, caminho_modulo)

        aplicacao = AplicacaoCarregada(
            nome_arquivo=caminho_modulo.name,
            caminho=caminho_modulo,
            modulo=modulo,
            metadados=getattr(modulo, "METADADOS", {}),
        )
        self._cache[chave_cache] = aplicacao
        return aplicacao
