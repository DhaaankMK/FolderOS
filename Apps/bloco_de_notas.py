"""
Apps/bloco_de_notas.py
========================

Aplicação de exemplo do FolderOS: um bloco de notas simples que
demonstra o contrato obrigatório de uma aplicação:

    - METADADOS (dict)
    - criar_janela(master, vfs, registry) -> CTkToplevel

O conteúdo digitado é salvo dentro da sandbox do VirtualFileSystem,
em System/logs/notas.txt, nunca fora da raiz do FolderOS.
"""

from __future__ import annotations

import customtkinter as ctk

METADADOS = {
    "nome": "Bloco de Notas",
    "versao": "1.0.0",
    "descricao": "Editor de texto simples com salvamento na sandbox do FolderOS.",
}

CAMINHO_RELATIVO_NOTAS = "System/logs/notas.txt"


def criar_janela(master, vfs, registry):
    """
    Função obrigatória chamada pelo Kernel.

    master   -> janela raiz do Kernel (ctk.CTk)
    vfs      -> VirtualFileSystem (sandbox de arquivos)
    registry -> SystemRegistry (estado persistente)
    """
    janela = ctk.CTkToplevel(master)
    janela.title(METADADOS["nome"])
    janela.geometry("520x420")

    area_texto = ctk.CTkTextbox(janela, wrap="word")
    area_texto.pack(fill="both", expand=True, padx=12, pady=(12, 6))

    if vfs.existe(CAMINHO_RELATIVO_NOTAS):
        area_texto.insert("end", vfs.ler_texto(CAMINHO_RELATIVO_NOTAS))

    barra_inferior = ctk.CTkFrame(janela, fg_color="transparent")
    barra_inferior.pack(fill="x", padx=12, pady=(0, 12))

    rotulo_status = ctk.CTkLabel(barra_inferior, text="", text_color="gray60")
    rotulo_status.pack(side="left")

    def salvar():
        conteudo = area_texto.get("1.0", "end-1c")
        vfs.escrever_texto(CAMINHO_RELATIVO_NOTAS, conteudo)
        registry.registrar_evento("APP", "Notas salvas pelo Bloco de Notas.")
        rotulo_status.configure(text="Salvo com sucesso.")

    ctk.CTkButton(barra_inferior, text="Salvar", width=100, command=salvar).pack(side="right")

    return janela
