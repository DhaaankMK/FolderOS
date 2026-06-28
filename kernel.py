#!/usr/bin/env python3
"""
kernel.py
=========

Ponto de entrada único do FolderOS — um sistema operacional portátil
que roda inteiramente dentro de uma pasta específica, com uma Área de
Trabalho no estilo clássico do Windows (ícones, barra de tarefas,
menu Iniciar e relógio).

Fluxo de inicialização:
    1. Resolve a raiz portátil do projeto (pathlib, sem caminhos
       absolutos fixos) e adiciona ./libs ao sys.path.
    2. Verifica se as dependências de interface (customtkinter) já
       estão disponíveis. Se NÃO estiverem, exibe automaticamente uma
       tela de configuração inicial (core.bootstrap) que instala tudo
       localmente em ./libs, sem exigir nenhuma ação manual do
       usuário e sem afetar o Python global da máquina.
    3. Após garantir as dependências, constrói o Kernel completo:
       VirtualFileSystem, SystemRegistry, SecurityManager,
       ProcessManager, ModuleLoader, WindowManager e a Área de
       Trabalho (core.desktop).

Uso:
    python kernel.py
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

# ----------------------------------------------------------------------
# 1) Resolução da raiz portátil do projeto.
# ----------------------------------------------------------------------
RAIZ_PROJETO = Path(__file__).resolve().parent
PASTA_LIBS = RAIZ_PROJETO / "libs"
PASTA_APPS = RAIZ_PROJETO / "Apps"
PASTA_SYSTEM = RAIZ_PROJETO / "System"
ARQUIVO_REQUISITOS = RAIZ_PROJETO / "requirements.txt"

for pasta in (PASTA_APPS, PASTA_SYSTEM, PASTA_SYSTEM / "quarantine", PASTA_SYSTEM / "logs", PASTA_LIBS):
    pasta.mkdir(parents=True, exist_ok=True)

# ----------------------------------------------------------------------
# 2) Disponibiliza dependências locais (./libs) antes de qualquer
#    outro import que dependa delas (ex: customtkinter).
#    IMPORTANTE: nenhum import de customtkinter ocorre neste ponto do
#    arquivo — apenas dentro de _iniciar_area_de_trabalho(), chamado
#    DEPOIS de core.bootstrap garantir a instalação.
# ----------------------------------------------------------------------
if str(PASTA_LIBS) not in sys.path:
    sys.path.insert(0, str(PASTA_LIBS))
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

from core import bootstrap  # noqa: E402 - depende apenas de tkinter puro, seguro de importar já


def _iniciar_area_de_trabalho() -> "FolderOSKernel":
    """
    Chamada somente depois que core.bootstrap garante que
    'customtkinter' está disponível (instalado globalmente ou
    localmente em ./libs). Todos os imports que dependem da interface
    gráfica ficam isolados aqui dentro, propositalmente.

    Retorna a instância do Kernel construída (útil para testes
    automatizados); em uso normal via main(), o valor de retorno é
    simplesmente ignorado.
    """
    import importlib

    importlib.invalidate_caches()  # garante que pacotes recém-instalados em ./libs sejam reconhecidos

    import customtkinter as ctk
    from tkinter import messagebox

    from core.vfs import VirtualFileSystem
    from core.registry import SystemRegistry
    from core.security import SecurityManager
    from core.process_manager import ProcessManager
    from core.module_loader import ModuleLoader, ErroDeCarregamentoError
    from core.window_manager import WindowManager
    from core.desktop import AreaDeTrabalho, BarraDeTarefas

    class FolderOSKernel:
        """Classe principal que orquestra todos os subsistemas do FolderOS."""

        def __init__(self) -> None:
            # Subsistemas de dados e segurança.
            self.vfs = VirtualFileSystem(RAIZ_PROJETO)
            self.registry = SystemRegistry(PASTA_SYSTEM / "registry.db")
            self.security = SecurityManager(PASTA_SYSTEM)

            # Varredura de integridade inicial (silenciosa, apenas registra alertas).
            violacoes = self.security.varrer_diretorio(PASTA_APPS, RAIZ_PROJETO)
            if violacoes:
                self.security.registrar_evento(
                    "ALERTA",
                    f"{len(violacoes)} arquivo(s) com integridade alterada na inicialização: {violacoes}",
                )

            # Subsistemas de execução.
            self.process_manager = ProcessManager(on_erro=self._tratar_erro_de_app)
            self.module_loader = ModuleLoader(PASTA_APPS, self.security, modo_estrito=False)

            # ---------------- Interface gráfica (Área de Trabalho) ----------------
            ctk.set_appearance_mode("dark")
            ctk.set_default_color_theme("blue")

            self.root = ctk.CTk()
            self.root.title("FolderOS")
            self.root.geometry("1180x720")
            self.root.minsize(900, 560)
            self.root.protocol("WM_DELETE_WINDOW", self.encerrar)

            self.window_manager = WindowManager(self.root, permitir_multiplas_instancias=False)
            self.window_manager.definir_callback_fechamento(self._ao_fechar_app)
            self.window_manager.definir_callback_mudanca(self._ao_mudar_janelas)

            self._montar_area_de_trabalho()
            self.registry.registrar_evento("KERNEL", "FolderOS inicializado com sucesso.")

        # ------------------------------------------------------------------
        # Construção da Área de Trabalho
        # ------------------------------------------------------------------
        def _montar_area_de_trabalho(self) -> None:
            self.area_de_trabalho = AreaDeTrabalho(self.root)
            self.area_de_trabalho.pack(side="top", fill="both", expand=True)

            self.barra_de_tarefas = BarraDeTarefas(
                self.root,
                window_manager=self.window_manager,
                obter_apps=self._listar_apps_para_menu,
                ao_atualizar=self._recarregar_icones,
                ao_abrir_seguranca=self._exibir_eventos_seguranca,
                ao_encerrar=self.encerrar,
            )
            self.barra_de_tarefas.pack(side="bottom", fill="x")

            self._recarregar_icones()

        def _listar_apps_para_menu(self):
            """Retorna [(nome_exibicao, callback_abrir), ...] para o Menu Iniciar e os ícones do desktop."""
            apps_encontrados = self.module_loader.descobrir_apps()
            resultado = []
            for caminho_app in apps_encontrados:
                nome_exibicao = caminho_app.stem.replace("_", " ").title()
                resultado.append((nome_exibicao, lambda c=caminho_app: self._abrir_app(c)))
            return resultado

        def _recarregar_icones(self) -> None:
            apps = self._listar_apps_para_menu()
            self.area_de_trabalho.definir_icones(apps)
            if not apps:
                self.registry.registrar_evento("KERNEL", "Nenhum app encontrado em /Apps.")

        # ------------------------------------------------------------------
        # Abertura de aplicações (Module Loader + Window Manager)
        # ------------------------------------------------------------------
        def _abrir_app(self, caminho_app: Path) -> None:
            try:
                aplicacao = self.module_loader.carregar(caminho_app)
            except ErroDeCarregamentoError as erro:
                messagebox.showerror("Falha ao carregar aplicação", str(erro))
                self.registry.registrar_evento("ERRO", f"Falha ao carregar '{caminho_app.name}': {erro}")
                return

            nome_app = aplicacao.metadados.get("nome", caminho_app.stem)

            def fabrica_janela():
                return aplicacao.modulo.criar_janela(self.root, self.vfs, self.registry)

            try:
                self.window_manager.abrir(nome_app, fabrica_janela, titulo=nome_app)
                self.registry.registrar_evento("APP", f"Aplicação '{nome_app}' aberta.")
            except Exception as erro:  # noqa: BLE001 - isolamento de falhas de apps de terceiros
                detalhes = traceback.format_exc()
                self.security.registrar_evento("ERRO", f"Exceção ao abrir '{nome_app}': {detalhes}")
                messagebox.showerror("Erro na aplicação", f"'{nome_app}' encontrou um erro:\n{erro}")

        def _ao_fechar_app(self, nome_app: str) -> None:
            self.registry.registrar_evento("APP", f"Aplicação '{nome_app}' fechada.")

        def _ao_mudar_janelas(self) -> None:
            self.barra_de_tarefas.redesenhar_botoes_janelas()

        def _tratar_erro_de_app(self, nome_app: str, mensagem_erro: str) -> None:
            self.security.registrar_evento("ERRO", f"Tarefa em segundo plano de '{nome_app}' falhou: {mensagem_erro}")

        # ------------------------------------------------------------------
        # Painel de eventos de segurança
        # ------------------------------------------------------------------
        def _exibir_eventos_seguranca(self) -> None:
            janela = ctk.CTkToplevel(self.root)
            janela.title("Eventos de Segurança - FolderOS")
            janela.geometry("640x420")

            area_texto = ctk.CTkTextbox(janela, wrap="word")
            area_texto.pack(fill="both", expand=True, padx=12, pady=12)

            eventos = self.security.eventos_recentes(limite=100)
            if not eventos:
                area_texto.insert("end", "Nenhum evento de segurança registrado até o momento.")
            else:
                for evento in eventos:
                    area_texto.insert("end", f"[{evento['nivel']}] {evento['mensagem']}\n")
            area_texto.configure(state="disabled")

        # ------------------------------------------------------------------
        # Ciclo de vida do Kernel
        # ------------------------------------------------------------------
        def iniciar(self) -> None:
            self.root.mainloop()

        def encerrar(self) -> None:
            self.registry.registrar_evento("KERNEL", "FolderOS encerrado pelo usuário.")
            self.process_manager.encerrar_tudo()
            self.window_manager.fechar_todas()
            self.registry.fechar()
            self.security.fechar()
            self.root.destroy()

    try:
        kernel = FolderOSKernel()
        kernel.iniciar()
        return kernel
    except Exception:
        print("[FolderOS] Erro fatal durante a inicialização do Kernel:")
        traceback.print_exc()
        sys.exit(1)


def main() -> None:
    """
    Garante as dependências (instalando-as automaticamente em ./libs
    na primeira execução, com tela de progresso) e então inicia a
    Área de Trabalho completa do FolderOS.
    """
    bootstrap.garantir_dependencias(
        pasta_libs=PASTA_LIBS,
        arquivo_requisitos=ARQUIVO_REQUISITOS,
        ao_concluir=_iniciar_area_de_trabalho,
        titulo_app="FolderOS",
    )


if __name__ == "__main__":
    main()
