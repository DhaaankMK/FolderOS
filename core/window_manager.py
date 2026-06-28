"""
core/window_manager.py
========================

Gerenciador de Janelas do FolderOS.

Responsável por todo o ciclo de vida das janelas das aplicações,
construídas sobre customtkinter:

    - Abertura   -> instancia a janela através do ModuleLoader e a
                    registra para rastreamento.
    - Foco       -> traz uma janela já aberta para frente.
    - Minimizar  -> oculta a janela e a representa como um botão
                    "recolhido" na barra de tarefas (estilo Windows).
    - Restaurar  -> traz de volta uma janela minimizada.
    - Fechamento -> destrói a janela e libera os recursos associados.

Sempre que o conjunto de janelas (ou seu estado) muda, o callback de
mudança é disparado, permitindo que a Barra de Tarefas (core/desktop.py)
se redesenhe automaticamente, sem necessidade de sondagem (polling).

Este módulo SEMPRE opera na thread principal da interface gráfica,
pois Tkinter (base do customtkinter) não é thread-safe.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

try:
    import customtkinter as ctk
except ImportError as erro:  # pragma: no cover - mensagem amigável de portabilidade
    raise ImportError(
        "A biblioteca 'customtkinter' não foi encontrada. O Kernel deveria "
        "tê-la instalado automaticamente via core.bootstrap antes de importar "
        "este módulo. Execute 'python kernel.py' normalmente."
    ) from erro


@dataclass
class JanelaApp:
    nome_app: str
    janela: "ctk.CTkToplevel"
    minimizada: bool = False
    titulo: str = field(default="")


class WindowManager:
    """Gerencia abertura, foco, minimização e fechamento das janelas das aplicações do FolderOS."""

    def __init__(self, master: "ctk.CTk", permitir_multiplas_instancias: bool = False):
        self.master = master
        self.permitir_multiplas_instancias = permitir_multiplas_instancias
        self._janelas: dict[str, list[JanelaApp]] = {}
        self._on_fechar_callback: Optional[Callable[[str], None]] = None
        self._on_mudanca_callback: Optional[Callable[[], None]] = None

    # ------------------------------------------------------------------
    def definir_callback_fechamento(self, callback: Callable[[str], None]) -> None:
        """Notifica o Kernel sempre que uma janela de app for fechada (para registro/log)."""
        self._on_fechar_callback = callback

    def definir_callback_mudanca(self, callback: Callable[[], None]) -> None:
        """
        Notifica quem estiver interessado (tipicamente a Barra de
        Tarefas) sempre que uma janela for aberta, minimizada,
        restaurada ou fechada, para que a UI possa se redesenhar.
        """
        self._on_mudanca_callback = callback

    def _notificar_mudanca(self) -> None:
        if self._on_mudanca_callback:
            self._on_mudanca_callback()

    # ------------------------------------------------------------------
    def abrir(
        self, nome_app: str, fabrica_janela: Callable[[], "ctk.CTkToplevel"], titulo: Optional[str] = None
    ) -> "ctk.CTkToplevel":
        """
        Abre uma nova janela de aplicação. Se `permitir_multiplas_instancias`
        for False e já existir uma janela aberta (ou minimizada) para o
        mesmo app, essa janela existente é restaurada/focada em vez de
        uma nova ser criada.
        """
        instancias_existentes = self._janelas.get(nome_app, [])

        if not self.permitir_multiplas_instancias and instancias_existentes:
            item_existente = instancias_existentes[0]
            self.restaurar(item_existente.janela)
            return item_existente.janela

        nova_janela = fabrica_janela()
        titulo_final = titulo or nome_app
        item = JanelaApp(nome_app=nome_app, janela=nova_janela, titulo=titulo_final)

        nova_janela.protocol(
            "WM_DELETE_WINDOW",
            lambda: self._fechar_interno(nome_app, nova_janela),
        )
        self._janelas.setdefault(nome_app, []).append(item)
        self.focar(nova_janela)
        self._notificar_mudanca()
        return nova_janela

    # ------------------------------------------------------------------
    def focar(self, janela: "ctk.CTkToplevel") -> None:
        try:
            janela.deiconify()
            janela.lift()
            janela.focus_force()
        except Exception:
            pass  # A janela pode já ter sido destruída; ignoramos silenciosamente.

    # ------------------------------------------------------------------
    def minimizar(self, janela: "ctk.CTkToplevel") -> None:
        """Oculta a janela (estilo "minimizar para a barra de tarefas")."""
        item = self._localizar_item(janela)
        if item is None:
            return
        try:
            janela.withdraw()
        except Exception:
            pass
        item.minimizada = True
        self._notificar_mudanca()

    def restaurar(self, janela: "ctk.CTkToplevel") -> None:
        """Restaura uma janela minimizada e a traz para frente."""
        item = self._localizar_item(janela)
        if item is not None:
            item.minimizada = False
        self.focar(janela)
        self._notificar_mudanca()

    def alternar_minimizar(self, janela: "ctk.CTkToplevel") -> None:
        """Usado pelos botões da barra de tarefas: minimiza se estiver visível, restaura se estiver minimizada."""
        item = self._localizar_item(janela)
        if item is None:
            return
        if item.minimizada:
            self.restaurar(janela)
        else:
            self.minimizar(janela)

    def _localizar_item(self, janela: "ctk.CTkToplevel") -> Optional[JanelaApp]:
        for instancias in self._janelas.values():
            for item in instancias:
                if item.janela is janela:
                    return item
        return None

    # ------------------------------------------------------------------
    def _fechar_interno(self, nome_app: str, janela: "ctk.CTkToplevel") -> None:
        instancias = self._janelas.get(nome_app, [])
        self._janelas[nome_app] = [item for item in instancias if item.janela is not janela]
        try:
            janela.destroy()
        finally:
            if self._on_fechar_callback:
                self._on_fechar_callback(nome_app)
            self._notificar_mudanca()

    def fechar_todas(self, nome_app: Optional[str] = None) -> None:
        """Fecha todas as janelas de um app específico, ou de todos os apps se `nome_app` for None."""
        nomes = [nome_app] if nome_app else list(self._janelas.keys())
        for nome in nomes:
            for instancia in list(self._janelas.get(nome, [])):
                self._fechar_interno(nome, instancia.janela)

    # ------------------------------------------------------------------
    def apps_abertos(self) -> list[str]:
        return [nome for nome, instancias in self._janelas.items() if instancias]

    def todas_as_janelas(self) -> list[JanelaApp]:
        """Retorna a lista plana de todas as janelas (abertas e minimizadas), usada pela Barra de Tarefas."""
        resultado: list[JanelaApp] = []
        for instancias in self._janelas.values():
            resultado.extend(instancias)
        return resultado
