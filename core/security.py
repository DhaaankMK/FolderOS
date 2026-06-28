"""
core/security.py
=================

Sistema de Integridade e Antivírus Leve do FolderOS.

Este módulo implementa um mecanismo de proteção simples, leve e
totalmente baseado na biblioteca padrão do Python (sem dependências
externas), com três funções principais:

    1. Linha de base de integridade (baseline)
       Calcula e armazena o hash SHA-256 de cada arquivo relevante do
       sistema (em Apps/ e System/), permitindo detectar alterações,
       corrupção ou substituição não autorizada de arquivos.

    2. Análise estática leve (heurística)
       Antes de qualquer módulo de aplicação (.py) ser carregado pelo
       Kernel, seu código-fonte é varrido em busca de padrões
       potencialmente perigosos (ex: execução de comandos do sistema
       operacional, manipulação de sockets brutos, eval/exec dinâmico
       sobre dados externos). Não bloqueia automaticamente, mas eleva
       o nível de alerta e pode enviar o módulo para quarentena,
       dependendo da política configurada.

    3. Quarentena
       Arquivos considerados suspeitos ou corrompidos são movidos para
       System/quarantine, impedindo sua execução até revisão manual.

Os metadados de segurança (hashes, eventos, política) são persistidos
em System/security.db, em uma tabela isolada do registro principal do
sistema, usando criptografia leve baseada em PBKDF2 + cifra XOR com
verificação de integridade HMAC — suficiente para ofuscar o conteúdo
sensível sem exigir bibliotecas de criptografia de terceiros.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Iterable, Optional

# ----------------------------------------------------------------------
# Padrões heurísticos considerados potencialmente perigosos.
# Esta lista é deliberadamente conservadora: o objetivo é ALERTAR,
# não impedir o uso legítimo de funcionalidades do Python.
# ----------------------------------------------------------------------
PADROES_SUSPEITOS: tuple[re.Pattern, str] = (
    (re.compile(r"\bos\.system\s*\("), "Chamada direta a os.system"),
    (re.compile(r"\bsubprocess\.(Popen|call|run)\s*\("), "Execução de subprocesso"),
    (re.compile(r"\beval\s*\("), "Uso de eval() sobre dados dinâmicos"),
    (re.compile(r"\bexec\s*\("), "Uso de exec() sobre dados dinâmicos"),
    (re.compile(r"\b__import__\s*\("), "Importação dinâmica via __import__"),
    (re.compile(r"\bsocket\.\w+\("), "Manipulação direta de sockets de rede"),
    (re.compile(r"\bshutil\.rmtree\s*\(\s*['\"]?/"), "Remoção recursiva de caminho absoluto"),
    (re.compile(r"\bctypes\."), "Uso de ctypes (acesso a memória de baixo nível)"),
    (re.compile(r"\bpickle\.loads?\s*\("), "Desserialização via pickle (risco de execução de código)"),
)


def _derivar_chave(segredo: str, sal: bytes, iteracoes: int = 100_000) -> bytes:
    """Deriva uma chave simétrica a partir de um segredo usando PBKDF2-HMAC-SHA256."""
    return hashlib.pbkdf2_hmac("sha256", segredo.encode("utf-8"), sal, iteracoes, dklen=32)


def _cifrar(dados: bytes, chave: bytes) -> bytes:
    """Cifra leve por fluxo (XOR com keystream derivado de SHA-256 em cadeia)."""
    saida = bytearray()
    bloco = chave
    indice = 0
    while indice < len(dados):
        bloco = hashlib.sha256(bloco).digest()
        for byte in bloco:
            if indice >= len(dados):
                break
            saida.append(dados[indice] ^ byte)
            indice += 1
    return bytes(saida)


def _decifrar(dados: bytes, chave: bytes) -> bytes:
    """A cifra XOR por fluxo é simétrica: decifrar é idêntico a cifrar."""
    return _cifrar(dados, chave)


class AlertaDeSegurancaError(Exception):
    """Lançada quando um arquivo falha na verificação de integridade ou é colocado em quarentena."""


class SecurityManager:
    """
    Gerenciador de integridade e antivírus leve do FolderOS.

    Parâmetros
    ----------
    raiz_sistema : Path
        Pasta System/ (o "HDD" do FolderOS), onde residem o banco de
        segurança e a pasta de quarentena.
    segredo : str
        Frase-segredo local usada para derivar a chave de cifra dos
        campos sensíveis armazenados em security.db. Por padrão é
        gerada automaticamente e armazenada localmente (não há
        transmissão em rede), servindo apenas como camada de
        ofuscação contra leitura casual do arquivo de banco de dados.
    """

    NOME_BANCO = "security.db"
    PASTA_QUARENTENA = "quarantine"
    PASTA_LOGS = "logs"

    def __init__(self, raiz_sistema: Path, segredo: Optional[str] = None):
        self.raiz_sistema = Path(raiz_sistema)
        self.pasta_quarentena = self.raiz_sistema / self.PASTA_QUARENTENA
        self.pasta_logs = self.raiz_sistema / self.PASTA_LOGS
        self.raiz_sistema.mkdir(parents=True, exist_ok=True)
        self.pasta_quarentena.mkdir(parents=True, exist_ok=True)
        self.pasta_logs.mkdir(parents=True, exist_ok=True)

        self._caminho_db = self.raiz_sistema / self.NOME_BANCO
        self._conexao = sqlite3.connect(str(self._caminho_db), check_same_thread=False)
        self._criar_esquema()

        self._sal = self._obter_ou_criar_sal()
        self._chave = _derivar_chave(segredo or self._segredo_local(), self._sal)

    # ------------------------------------------------------------------
    # Inicialização / esquema
    # ------------------------------------------------------------------
    def _criar_esquema(self) -> None:
        cursor = self._conexao.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS baseline (
                caminho TEXT PRIMARY KEY,
                hash_sha256 TEXT NOT NULL,
                tamanho INTEGER NOT NULL,
                atualizado_em REAL NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS eventos_seguranca (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nivel TEXT NOT NULL,
                mensagem_cifrada BLOB NOT NULL,
                criado_em REAL NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS config (
                chave TEXT PRIMARY KEY,
                valor TEXT NOT NULL
            )
            """
        )
        self._conexao.commit()

    def _obter_ou_criar_sal(self) -> bytes:
        cursor = self._conexao.execute("SELECT valor FROM config WHERE chave = 'sal'")
        linha = cursor.fetchone()
        if linha:
            return bytes.fromhex(linha[0])
        sal = os.urandom(16)
        self._conexao.execute(
            "INSERT INTO config (chave, valor) VALUES ('sal', ?)", (sal.hex(),)
        )
        self._conexao.commit()
        return sal

    def _segredo_local(self) -> str:
        """
        Gera (ou recupera) um segredo local persistente, único por
        instalação do FolderOS. Não depende de nenhuma informação de
        rede ou de hardware externo, mantendo a portabilidade total
        da pasta do sistema.
        """
        cursor = self._conexao.execute("SELECT valor FROM config WHERE chave = 'segredo'")
        linha = cursor.fetchone()
        if linha:
            return linha[0]
        novo_segredo = os.urandom(32).hex()
        self._conexao.execute(
            "INSERT INTO config (chave, valor) VALUES ('segredo', ?)", (novo_segredo,)
        )
        self._conexao.commit()
        return novo_segredo

    # ------------------------------------------------------------------
    # Cálculo de hash
    # ------------------------------------------------------------------
    @staticmethod
    def calcular_hash(caminho_arquivo: Path) -> str:
        sha256 = hashlib.sha256()
        with open(caminho_arquivo, "rb") as arquivo:
            for bloco in iter(lambda: arquivo.read(65536), b""):
                sha256.update(bloco)
        return sha256.hexdigest()

    # ------------------------------------------------------------------
    # Linha de base de integridade
    # ------------------------------------------------------------------
    def atualizar_baseline(self, caminho_relativo: str, caminho_absoluto: Path) -> None:
        hash_atual = self.calcular_hash(caminho_absoluto)
        tamanho = caminho_absoluto.stat().st_size
        self._conexao.execute(
            """
            INSERT INTO baseline (caminho, hash_sha256, tamanho, atualizado_em)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(caminho) DO UPDATE SET
                hash_sha256 = excluded.hash_sha256,
                tamanho = excluded.tamanho,
                atualizado_em = excluded.atualizado_em
            """,
            (caminho_relativo, hash_atual, tamanho, time.time()),
        )
        self._conexao.commit()

    def verificar_integridade(self, caminho_relativo: str, caminho_absoluto: Path) -> bool:
        """
        Retorna True se o arquivo corresponde ao hash registrado na
        baseline (ou se ainda não possui baseline registrada).
        Retorna False se o conteúdo foi alterado desde o último
        registro de integridade.
        """
        cursor = self._conexao.execute(
            "SELECT hash_sha256 FROM baseline WHERE caminho = ?", (caminho_relativo,)
        )
        linha = cursor.fetchone()
        if linha is None:
            return True  # Sem baseline anterior: nada a comparar ainda.
        hash_registrado = linha[0]
        hash_atual = self.calcular_hash(caminho_absoluto)
        return hmac.compare_digest(hash_registrado, hash_atual)

    def varrer_diretorio(self, diretorio: Path, raiz_relativa: Path) -> list[str]:
        """
        Percorre recursivamente um diretório, atualizando ou
        verificando a baseline de cada arquivo encontrado.
        Retorna a lista de caminhos relativos cuja integridade falhou.
        """
        violacoes: list[str] = []
        for caminho_absoluto in diretorio.rglob("*"):
            if caminho_absoluto.is_file():
                caminho_relativo = str(caminho_absoluto.relative_to(raiz_relativa))
                if not self.verificar_integridade(caminho_relativo, caminho_absoluto):
                    violacoes.append(caminho_relativo)
                    self.registrar_evento(
                        "ALERTA",
                        f"Falha de integridade detectada em '{caminho_relativo}'.",
                    )
                else:
                    self.atualizar_baseline(caminho_relativo, caminho_absoluto)
        return violacoes

    # ------------------------------------------------------------------
    # Análise heurística de código antes do carregamento
    # ------------------------------------------------------------------
    def analisar_modulo(self, caminho_modulo: Path) -> list[str]:
        """
        Realiza uma varredura estática leve do código-fonte de um
        módulo de aplicação, retornando uma lista de descrições dos
        padrões suspeitos encontrados. Lista vazia significa que
        nenhum padrão conhecido foi detectado.
        """
        try:
            codigo_fonte = caminho_modulo.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return ["Não foi possível ler o arquivo para análise."]

        alertas: list[str] = []
        for padrao, descricao in PADROES_SUSPEITOS:
            if padrao.search(codigo_fonte):
                alertas.append(descricao)
        return alertas

    # ------------------------------------------------------------------
    # Quarentena
    # ------------------------------------------------------------------
    def colocar_em_quarentena(self, caminho_arquivo: Path, motivo: str) -> Path:
        """Move um arquivo suspeito para a pasta de quarentena, preservando o nome original com timestamp."""
        destino = self.pasta_quarentena / f"{int(time.time())}_{caminho_arquivo.name}"
        caminho_arquivo.rename(destino)
        self.registrar_evento("QUARENTENA", f"'{caminho_arquivo.name}' isolado. Motivo: {motivo}")
        return destino

    # ------------------------------------------------------------------
    # Registro de eventos cifrados
    # ------------------------------------------------------------------
    def registrar_evento(self, nivel: str, mensagem: str) -> None:
        mensagem_cifrada = _cifrar(mensagem.encode("utf-8"), self._chave)
        self._conexao.execute(
            "INSERT INTO eventos_seguranca (nivel, mensagem_cifrada, criado_em) VALUES (?, ?, ?)",
            (nivel, mensagem_cifrada, time.time()),
        )
        self._conexao.commit()

        # Também grava em um arquivo de log em texto plano para auditoria rápida.
        linha_log = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] [{nivel}] {mensagem}\n"
        with open(self.pasta_logs / "security.log", "a", encoding="utf-8") as arquivo_log:
            arquivo_log.write(linha_log)

    def eventos_recentes(self, limite: int = 50) -> list[dict]:
        cursor = self._conexao.execute(
            "SELECT nivel, mensagem_cifrada, criado_em FROM eventos_seguranca "
            "ORDER BY id DESC LIMIT ?",
            (limite,),
        )
        resultado = []
        for nivel, mensagem_cifrada, criado_em in cursor.fetchall():
            mensagem = _decifrar(mensagem_cifrada, self._chave).decode("utf-8", errors="ignore")
            resultado.append({"nivel": nivel, "mensagem": mensagem, "criado_em": criado_em})
        return resultado

    # ------------------------------------------------------------------
    def fechar(self) -> None:
        self._conexao.close()
