"""
core/process_manager.py
=========================

Gerenciador de Processos do FolderOS.

Cada aplicação carregada pode executar rotinas potencialmente
bloqueantes (laços de espera, leitura de arquivos grandes, cálculos
pesados). Para impedir que isso congele o Kernel ou a interface
gráfica principal, este módulo executa essas rotinas em threads
isoladas, daemon por padrão, com captura de exceções centralizada.

A interface gráfica (customtkinter / Tkinter) não é thread-safe para
criação de widgets fora da thread principal. Por esse motivo, este
gerenciador é usado para a LÓGICA de cada app (processamento,
operações de I/O, tarefas em segundo plano), enquanto a CRIAÇÃO de
janelas continua ocorrendo na thread principal, sob coordenação do
WindowManager. Tarefas que realmente precisem de isolamento de
memória completo podem ser despachadas via multiprocessing, através
do método `executar_em_processo`.
"""

from __future__ import annotations

import multiprocessing
import threading
import time
import traceback
from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass
class TarefaInfo:
    id_tarefa: str
    nome_app: str
    thread: Optional[threading.Thread] = None
    processo: Optional[multiprocessing.Process] = None
    iniciada_em: float = field(default_factory=time.time)
    finalizada: bool = False
    erro: Optional[str] = None


class ProcessManager:
    """
    Gerencia a execução assíncrona de tarefas de aplicações,
    isolando falhas individuais e mantendo o Kernel responsivo.
    """

    def __init__(self, on_erro: Optional[Callable[[str, str], None]] = None):
        """
        on_erro: callback opcional chamado como on_erro(nome_app, mensagem_erro)
        sempre que uma tarefa falhar, permitindo que o Kernel notifique
        o usuário ou registre o evento no sistema de segurança/registro.
        """
        self._tarefas: dict[str, TarefaInfo] = {}
        self._lock = threading.Lock()
        self._on_erro = on_erro
        self._contador = 0

    # ------------------------------------------------------------------
    def _proximo_id(self, nome_app: str) -> str:
        with self._lock:
            self._contador += 1
            return f"{nome_app}-{self._contador}-{int(time.time() * 1000)}"

    # ------------------------------------------------------------------
    def executar_em_thread(
        self, nome_app: str, funcao: Callable[..., None], *args, **kwargs
    ) -> str:
        """
        Executa `funcao(*args, **kwargs)` em uma thread daemon isolada.
        Qualquer exceção é capturada e reportada via callback `on_erro`,
        sem derrubar o restante do Kernel.
        """
        id_tarefa = self._proximo_id(nome_app)
        info = TarefaInfo(id_tarefa=id_tarefa, nome_app=nome_app)

        def alvo_protegido():
            try:
                funcao(*args, **kwargs)
            except Exception as erro:  # noqa: BLE001 - isolamento intencional de qualquer falha do app
                info.erro = f"{erro}\n{traceback.format_exc()}"
                if self._on_erro:
                    self._on_erro(nome_app, str(erro))
            finally:
                info.finalizada = True

        thread = threading.Thread(target=alvo_protegido, name=f"FolderOS-{id_tarefa}", daemon=True)
        info.thread = thread
        with self._lock:
            self._tarefas[id_tarefa] = info
        thread.start()
        return id_tarefa

    # ------------------------------------------------------------------
    def executar_em_processo(
        self, nome_app: str, funcao: Callable[..., None], *args, **kwargs
    ) -> str:
        """
        Executa a função em um processo separado (isolamento total de
        memória). Recomendado apenas para tarefas pesadas de CPU que
        não precisem interagir diretamente com a interface gráfica.
        Atenção: a função e seus argumentos precisam ser "picklable".
        """
        id_tarefa = self._proximo_id(nome_app)
        info = TarefaInfo(id_tarefa=id_tarefa, nome_app=nome_app)

        processo = multiprocessing.Process(
            target=funcao, args=args, kwargs=kwargs, name=f"FolderOS-{id_tarefa}", daemon=True
        )
        info.processo = processo
        with self._lock:
            self._tarefas[id_tarefa] = info
        processo.start()
        return id_tarefa

    # ------------------------------------------------------------------
    def status(self, id_tarefa: str) -> Optional[TarefaInfo]:
        return self._tarefas.get(id_tarefa)

    def tarefas_ativas(self) -> list[TarefaInfo]:
        with self._lock:
            return [info for info in self._tarefas.values() if not info.finalizada]

    def encerrar_tudo(self, timeout: float = 2.0) -> None:
        """Aguarda brevemente o término das threads/processos ativos durante o desligamento do Kernel."""
        with self._lock:
            tarefas = list(self._tarefas.values())
        for info in tarefas:
            if info.thread and info.thread.is_alive():
                info.thread.join(timeout=timeout)
            if info.processo and info.processo.is_alive():
                info.processo.join(timeout=timeout)
                if info.processo.is_alive():
                    info.processo.terminate()
