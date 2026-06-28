"""
Pacote core do FolderOS.

Este pacote contém todos os subsistemas do Kernel:
    - vfs               -> Sistema de Arquivos Virtual (sandbox)
    - registry          -> Registro do Sistema (configurações persistentes)
    - security          -> Sistema de integridade / antivírus leve
    - module_loader     -> Carregador dinâmico de módulos de aplicação
    - process_manager   -> Gerenciador de processos assíncronos
    - window_manager     -> Gerenciador de ciclo de vida de janelas (GUI)

Nenhum destes módulos depende de instalação global de bibliotecas.
Todas as dependências externas (ex: customtkinter) devem residir em ./libs,
conforme definido pelo script install_deps.py na raiz do projeto.
"""

__version__ = "1.0.0"
