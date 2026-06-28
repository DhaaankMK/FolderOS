"""
core/bootstrap.py
===================

Inicialização automática de dependências do FolderOS.

Este módulo resolve um problema de "ovo e galinha": o FolderOS precisa
de `customtkinter` para desenhar sua Área de Trabalho, mas não pode
exigir que o usuário instale nada manualmente antes da primeira
execução. A solução:

    1. Usa apenas `tkinter` puro (parte da biblioteca padrão do Python,
       sempre disponível, sem necessidade de instalação) para exibir
       uma tela de "Configurando o FolderOS..." com barra de progresso.
    2. Em uma thread separada, executa `pip install --target ./libs`
       a partir de requirements.txt, mantendo a interface responsiva.
    3. Ao concluir, fecha a tela de configuração e entrega o controle
       de volta ao Kernel, que então importa `customtkinter` (já
       disponível em ./libs) e constrói a Área de Trabalho completa.

Este módulo NUNCA importa `customtkinter`, propositalmente: ele deve
funcionar mesmo no primeiro segundo de vida do sistema, antes de
qualquer dependência externa existir.
"""

from __future__ import annotations

import importlib
import importlib.util
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from typing import Callable, Optional


def dependencias_disponiveis() -> bool:
    """
    Verifica se a dependência principal da interface gráfica
    (`customtkinter`) já pode ser importada — seja porque está
    instalada globalmente, seja porque já foi instalada localmente
    em ./libs (que deve ter sido adicionada a sys.path antes desta
    chamada, pelo próprio kernel.py).
    """
    importlib.invalidate_caches()
    return importlib.util.find_spec("customtkinter") is not None


def _executar_pip_install(pasta_libs: Path, arquivo_requisitos: Path, fila: "queue.Queue"):
    """Executa o pip install em segundo plano, repassando cada linha de saída para a fila de eventos."""
    pasta_libs.mkdir(parents=True, exist_ok=True)

    if not arquivo_requisitos.exists():
        fila.put(("erro", f"Arquivo '{arquivo_requisitos.name}' não encontrado."))
        return

    comando = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--target",
        str(pasta_libs),
        "-r",
        str(arquivo_requisitos),
    ]

    try:
        processo = subprocess.Popen(
            comando,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
    except Exception as erro:
        fila.put(("erro", f"Não foi possível iniciar o pip: {erro}"))
        return

    if processo.stdout is not None:
        for linha in processo.stdout:
            fila.put(("log", linha.rstrip()))

    codigo_saida = processo.wait()
    fila.put(("fim", codigo_saida))


def executar_instalacao_com_splash(
    pasta_libs: Path,
    arquivo_requisitos: Path,
    ao_concluir: Callable[[], None],
    titulo_app: str = "FolderOS",
) -> None:
    """
    Exibe uma janela de configuração inicial (tkinter puro) enquanto
    instala as dependências em segundo plano. Ao final, destrói a
    janela e chama `ao_concluir()` — que deve construir a Área de
    Trabalho real (já com customtkinter disponível).
    """
    splash = tk.Tk()
    splash.title(f"{titulo_app} - Configuração Inicial")
    splash.geometry("480x260")
    splash.resizable(False, False)
    splash.configure(bg="#10121c")

    # Centraliza a janela na tela.
    splash.update_idletasks()
    largura, altura = 480, 260
    x = (splash.winfo_screenwidth() // 2) - (largura // 2)
    y = (splash.winfo_screenheight() // 2) - (altura // 2)
    splash.geometry(f"{largura}x{altura}+{x}+{y}")

    titulo = tk.Label(
        splash,
        text=titulo_app,
        font=("Segoe UI", 22, "bold"),
        fg="#ffffff",
        bg="#10121c",
    )
    titulo.pack(pady=(28, 4))

    subtitulo = tk.Label(
        splash,
        text="Preparando o sistema pela primeira vez...",
        font=("Segoe UI", 11),
        fg="#9aa0c8",
        bg="#10121c",
    )
    subtitulo.pack(pady=(0, 18))

    estilo = ttk.Style(splash)
    try:
        estilo.theme_use("default")
    except Exception:
        pass
    estilo.configure("FolderOS.Horizontal.TProgressbar", troughcolor="#1c1f33", background="#3b6fe0")

    barra_progresso = ttk.Progressbar(
        splash, mode="indeterminate", length=380, style="FolderOS.Horizontal.TProgressbar"
    )
    barra_progresso.pack(pady=8)
    barra_progresso.start(12)

    rotulo_status = tk.Label(
        splash,
        text="Instalando dependências locais em ./libs ...",
        font=("Consolas", 9),
        fg="#6f7699",
        bg="#10121c",
        wraplength=420,
        justify="left",
    )
    rotulo_status.pack(pady=(14, 0), padx=20, fill="x")

    fila: "queue.Queue" = queue.Queue()
    thread = threading.Thread(
        target=_executar_pip_install,
        args=(pasta_libs, arquivo_requisitos, fila),
        daemon=True,
    )
    thread.start()

    estado = {"concluido": False}

    def verificar_fila() -> None:
        try:
            while True:
                tipo, valor = fila.get_nowait()
                if tipo == "log":
                    texto_curto = (valor[-72:]) if len(valor) > 72 else valor
                    if texto_curto.strip():
                        rotulo_status.configure(text=texto_curto)
                elif tipo == "erro":
                    barra_progresso.stop()
                    rotulo_status.configure(text=f"Erro: {valor}", fg="#ff6b6b")
                    estado["concluido"] = True
                    return
                elif tipo == "fim":
                    barra_progresso.stop()
                    if valor == 0:
                        rotulo_status.configure(text="Concluído. Iniciando o FolderOS...", fg="#7CFC9E")
                        estado["concluido"] = True
                        splash.after(400, finalizar_com_sucesso)
                        return
                    else:
                        rotulo_status.configure(
                            text=f"Falha na instalação (código {valor}). Verifique sua conexão e tente novamente.",
                            fg="#ff6b6b",
                        )
                        estado["concluido"] = True
                        return
        except queue.Empty:
            pass

        if not estado["concluido"]:
            splash.after(150, verificar_fila)

    def finalizar_com_sucesso() -> None:
        splash.destroy()
        ao_concluir()

    splash.after(150, verificar_fila)
    splash.mainloop()


def garantir_dependencias(
    pasta_libs: Path,
    arquivo_requisitos: Path,
    ao_concluir: Callable[[], None],
    titulo_app: str = "FolderOS",
) -> None:
    """
    Função de conveniência chamada pelo kernel.py: verifica se as
    dependências já estão disponíveis e, em caso negativo, dispara a
    instalação automática com tela de progresso antes de prosseguir.
    """
    if dependencias_disponiveis():
        ao_concluir()
    else:
        executar_instalacao_com_splash(pasta_libs, arquivo_requisitos, ao_concluir, titulo_app)
