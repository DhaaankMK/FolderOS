"""
core/desktop.py
=================

Área de Trabalho do FolderOS — réplica conceitual da experiência
clássica do Windows, construída inteiramente com customtkinter:

    - Papel de parede (fundo em gradiente sólido, sem dependência de
      arquivos de imagem externos, mantendo o sistema 100% portátil).
    - Ícones de aplicativos organizados em grade, com abertura por
      duplo clique.
    - Barra de Tarefas fixada na parte inferior, com:
          * Botão "Iniciar" (abre o Menu Iniciar)
          * Botões das janelas abertas (clique para minimizar/restaurar)
          * Relógio em tempo real
    - Menu Iniciar: lista todos os apps disponíveis e ações do sistema
      (Atualizar, Eventos de Segurança, Encerrar).

Este módulo não conhece a lógica de negócio do Kernel: ele recebe
callbacks (funções) para cada ação, mantendo um acoplamento mínimo e
testável.
"""

from __future__ import annotations

import time
import tkinter as tk
from pathlib import Path
from typing import Callable, Optional

import customtkinter as ctk

from core.window_manager import JanelaApp, WindowManager

COR_PAPEL_DE_PAREDE_TOPO = "#1b2447"
COR_PAPEL_DE_PAREDE_BASE = "#0a0d1f"
COR_BARRA_DE_TAREFAS = "#11142b"
COR_BOTAO_INICIAR = "#2f5fd6"
COR_BOTAO_INICIAR_HOVER = "#3d6fe8"
COR_ICONE_FUNDO = "#2a3568"
COR_ICONE_TEXTO = "#e7e9f5"
COR_TASK_BUTTON_ATIVO = "#26305c"
COR_TASK_BUTTON_MINIMIZADO = "#171b35"


class PapelDeParede(tk.Canvas):
    """
    Canvas com um gradiente vertical simples, usado como papel de
    parede da Área de Trabalho. Gerado proceduralmente (sem arquivos
    de imagem), preservando a portabilidade total do FolderOS.
    """

    def __init__(self, master, **kwargs):
        super().__init__(master, highlightthickness=0, bd=0, **kwargs)
        self.bind("<Configure>", self._redesenhar)

    def _redesenhar(self, evento=None) -> None:
        self.delete("gradiente")
        largura = self.winfo_width()
        altura = self.winfo_height()
        if largura <= 1 or altura <= 1:
            return

        cor_topo = self.winfo_rgb(COR_PAPEL_DE_PAREDE_TOPO)
        cor_base = self.winfo_rgb(COR_PAPEL_DE_PAREDE_BASE)
        passos = max(altura // 4, 1)

        for i in range(passos):
            proporcao = i / passos
            r = int(cor_topo[0] + (cor_base[0] - cor_topo[0]) * proporcao) >> 8
            g = int(cor_topo[1] + (cor_base[1] - cor_topo[1]) * proporcao) >> 8
            b = int(cor_topo[2] + (cor_base[2] - cor_topo[2]) * proporcao) >> 8
            cor = f"#{r:02x}{g:02x}{b:02x}"
            y0 = int(altura * proporcao)
            y1 = int(altura * (proporcao + 1 / passos)) + 1
            self.create_rectangle(0, y0, largura, y1, fill=cor, outline=cor, tags="gradiente")

        self.tag_lower("gradiente")


class IconeDesktop(ctk.CTkFrame):
    """Um único ícone de aplicativo na Área de Trabalho, com abertura por duplo clique."""

    def __init__(self, master, nome_exibicao: str, ao_abrir: Callable[[], None], **kwargs):
        super().__init__(master, width=92, height=92, fg_color="transparent", **kwargs)
        self.ao_abrir = ao_abrir

        quadro_icone = ctk.CTkFrame(self, width=56, height=56, corner_radius=12, fg_color=COR_ICONE_FUNDO)
        quadro_icone.pack(pady=(4, 4))
        quadro_icone.pack_propagate(False)

        letras = "".join(parte[0] for parte in nome_exibicao.split()[:2]).upper() or "?"
        rotulo_letras = ctk.CTkLabel(
            quadro_icone, text=letras, font=ctk.CTkFont(size=18, weight="bold"), text_color=COR_ICONE_TEXTO
        )
        rotulo_letras.pack(expand=True)

        rotulo_nome = ctk.CTkLabel(
            self, text=nome_exibicao, font=ctk.CTkFont(size=11), text_color=COR_ICONE_TEXTO, wraplength=88
        )
        rotulo_nome.pack()

        for widget in (self, quadro_icone, rotulo_letras, rotulo_nome):
            widget.bind("<Double-Button-1>", lambda _evento: self.ao_abrir())
            widget.bind("<Button-1>", self._selecionar)

    def _selecionar(self, _evento=None) -> None:
        # Feedback visual simples de seleção (estilo "clique único destaca o ícone").
        self.configure(fg_color="#1f2a55")
        self.after(180, lambda: self.configure(fg_color="transparent"))


class AreaDeTrabalho(ctk.CTkFrame):
    """
    Contêiner principal da Área de Trabalho: papel de parede ao fundo
    e a grade de ícones de aplicativos por cima.
    """

    ICONES_POR_COLUNA = 6

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.papel_de_parede = PapelDeParede(self, bg=COR_PAPEL_DE_PAREDE_BASE)
        self.papel_de_parede.place(relx=0, rely=0, relwidth=1, relheight=1)

        self.grade_icones = ctk.CTkFrame(self, fg_color="transparent")
        self.grade_icones.place(x=18, y=18)

    def definir_icones(self, apps: list[tuple[str, Callable[[], None]]]) -> None:
        """
        Redesenha a grade de ícones. `apps` é uma lista de tuplas
        (nome_exibicao, callback_ao_clicar_duas_vezes).
        """
        for widget in self.grade_icones.winfo_children():
            widget.destroy()

        for indice, (nome_exibicao, callback) in enumerate(apps):
            coluna = indice // self.ICONES_POR_COLUNA
            linha = indice % self.ICONES_POR_COLUNA
            icone = IconeDesktop(self.grade_icones, nome_exibicao, callback)
            icone.grid(row=linha, column=coluna, padx=6, pady=6, sticky="n")


class BotaoDaBarra(ctk.CTkButton):
    """Botão individual da Barra de Tarefas, representando uma janela aberta ou minimizada."""

    def __init__(self, master, item: JanelaApp, ao_clicar: Callable[[], None], **kwargs):
        cor = COR_TASK_BUTTON_MINIMIZADO if item.minimizada else COR_TASK_BUTTON_ATIVO
        super().__init__(
            master,
            text=item.titulo[:22],
            width=160,
            height=34,
            corner_radius=6,
            fg_color=cor,
            hover_color=COR_BOTAO_INICIAR_HOVER,
            anchor="w",
            command=ao_clicar,
            **kwargs,
        )


class MenuIniciar(ctk.CTkToplevel):
    """
    Menu Iniciar do FolderOS: uma janela sem decoração posicionada
    acima do botão "Iniciar", listando os apps disponíveis e as
    ações principais do sistema.
    """

    def __init__(
        self,
        master,
        apps: list[tuple[str, Callable[[], None]]],
        ao_atualizar: Callable[[], None],
        ao_abrir_seguranca: Callable[[], None],
        ao_encerrar: Callable[[], None],
        posicao: tuple[int, int],
    ):
        super().__init__(master)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(fg_color=COR_BARRA_DE_TAREFAS)
        self.geometry(f"300x420+{posicao[0]}+{posicao[1]}")

        cabecalho = ctk.CTkLabel(
            self, text="FolderOS", font=ctk.CTkFont(size=16, weight="bold"), text_color=COR_ICONE_TEXTO
        )
        cabecalho.pack(pady=(14, 8), padx=16, anchor="w")

        lista_apps = ctk.CTkScrollableFrame(self, fg_color="transparent", width=270, height=270)
        lista_apps.pack(padx=12, pady=4, fill="both", expand=True)

        if not apps:
            ctk.CTkLabel(lista_apps, text="Nenhum app em /Apps.", text_color="gray60").pack(pady=12)
        else:
            for nome_exibicao, callback in apps:
                def comando(c=callback):
                    self.destroy()
                    c()

                ctk.CTkButton(
                    lista_apps,
                    text=nome_exibicao,
                    anchor="w",
                    fg_color="transparent",
                    hover_color=COR_TASK_BUTTON_ATIVO,
                    command=comando,
                ).pack(fill="x", pady=2)

        separador = ctk.CTkFrame(self, height=1, fg_color="#2a2f55")
        separador.pack(fill="x", padx=12, pady=8)

        def comando_atualizar():
            self.destroy()
            ao_atualizar()

        def comando_seguranca():
            self.destroy()
            ao_abrir_seguranca()

        def comando_encerrar():
            self.destroy()
            ao_encerrar()

        ctk.CTkButton(self, text="Atualizar Apps", anchor="w", fg_color="transparent",
                      hover_color=COR_TASK_BUTTON_ATIVO, command=comando_atualizar).pack(fill="x", padx=12, pady=2)
        ctk.CTkButton(self, text="Eventos de Segurança", anchor="w", fg_color="transparent",
                      hover_color=COR_TASK_BUTTON_ATIVO, command=comando_seguranca).pack(fill="x", padx=12, pady=2)
        ctk.CTkButton(self, text="Encerrar FolderOS", anchor="w", fg_color="transparent",
                      hover_color="#7a2f3f", text_color="#ff8a8a", command=comando_encerrar).pack(
            fill="x", padx=12, pady=(2, 14)
        )

        # Fecha o menu automaticamente ao perder o foco (clique fora dele).
        self.bind("<FocusOut>", lambda _e: self._fechar_com_seguranca())
        self.after(80, lambda: self.focus_force())

    def _fechar_com_seguranca(self) -> None:
        try:
            self.destroy()
        except Exception:
            pass


class BarraDeTarefas(ctk.CTkFrame):
    """
    Barra de Tarefas fixada na parte inferior da tela: botão Iniciar,
    botões das janelas abertas/minimizadas e relógio em tempo real.
    """

    def __init__(
        self,
        master,
        window_manager: WindowManager,
        obter_apps: Callable[[], list[tuple[str, Callable[[], None]]]],
        ao_atualizar: Callable[[], None],
        ao_abrir_seguranca: Callable[[], None],
        ao_encerrar: Callable[[], None],
        **kwargs,
    ):
        super().__init__(master, height=48, corner_radius=0, fg_color=COR_BARRA_DE_TAREFAS, **kwargs)
        self.window_manager = window_manager
        self.obter_apps = obter_apps
        self.ao_atualizar = ao_atualizar
        self.ao_abrir_seguranca = ao_abrir_seguranca
        self.ao_encerrar = ao_encerrar
        self._menu_iniciar: Optional[MenuIniciar] = None

        self.botao_iniciar = ctk.CTkButton(
            self,
            text="Iniciar",
            width=96,
            height=36,
            corner_radius=6,
            fg_color=COR_BOTAO_INICIAR,
            hover_color=COR_BOTAO_INICIAR_HOVER,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._alternar_menu_iniciar,
        )
        self.botao_iniciar.pack(side="left", padx=8, pady=6)

        self.area_botoes_janelas = ctk.CTkFrame(self, fg_color="transparent")
        self.area_botoes_janelas.pack(side="left", padx=8, fill="y")

        self.relogio = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=13), text_color=COR_ICONE_TEXTO)
        self.relogio.pack(side="right", padx=18)

        self._atualizar_relogio()
        self.redesenhar_botoes_janelas()

    # ------------------------------------------------------------------
    def _atualizar_relogio(self) -> None:
        agora = time.strftime("%H:%M:%S - %d/%m/%Y")
        self.relogio.configure(text=agora)
        self.after(1000, self._atualizar_relogio)

    # ------------------------------------------------------------------
    def redesenhar_botoes_janelas(self) -> None:
        for widget in self.area_botoes_janelas.winfo_children():
            widget.destroy()

        for item in self.window_manager.todas_as_janelas():
            def ao_clicar(janela=item.janela):
                self.window_manager.alternar_minimizar(janela)

            BotaoDaBarra(self.area_botoes_janelas, item, ao_clicar).pack(side="left", padx=4, pady=6)

    # ------------------------------------------------------------------
    def _alternar_menu_iniciar(self) -> None:
        if self._menu_iniciar is not None and self._menu_iniciar.winfo_exists():
            self._menu_iniciar.destroy()
            self._menu_iniciar = None
            return

        self.update_idletasks()
        x = self.winfo_rootx() + self.botao_iniciar.winfo_x()
        y = self.winfo_rooty() - 420
        self._menu_iniciar = MenuIniciar(
            self.winfo_toplevel(),
            apps=self.obter_apps(),
            ao_atualizar=self.ao_atualizar,
            ao_abrir_seguranca=self.ao_abrir_seguranca,
            ao_encerrar=self.ao_encerrar,
            posicao=(x, y),
        )
