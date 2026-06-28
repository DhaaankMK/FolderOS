# FolderOS 📁
O FolderOS é um sistema operacional experimental e 100% portátil, projetado para rodar inteiramente dentro de um único diretório. Diferente de aplicações tradicionais, o FolderOS atua como um ambiente de execução (sandbox) modular, permitindo o gerenciamento de processos, arquivos e uma interface de usuário personalizada, tudo sem depender de instalações globais no sistema hospedeiro.

---

## 🛠️ Tecnologias Utilizadas
A arquitetura do FolderOS foi construída sobre os pilares da portabilidade e modularidade:

Linguagem: [Python 3.x](https://www.python.org/)

Interface Gráfica (GUI): [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) (para um visual moderno e elegante)

Runtime Portátil: Estrutura baseada em Python embeddable (permite execução em qualquer máquina sem instalação prévia).

Gerenciamento de Processos: Módulos nativos threading e subprocess para isolamento de tarefas.

Sistema de Arquivos: pathlib para garantir a integridade do ambiente em qualquer diretório de origem.

---

## ⚙️ Como Funciona
O FolderOS não é apenas um software, mas um runtime que cria sua própria hierarquia de sistema:

Sandboxing: Toda a operação é restrita à pasta raiz do projeto. Isso permite que você carregue seu "sistema" em um pendrive e o execute em qualquer computador Windows com total isolamento.

Execução Modular: O sistema utiliza um carregador dinâmico para importar módulos (/Apps) em tempo de execução, permitindo que você adicione ou remova funcionalidades sem recompilar o core.

Gerenciamento de Memória: O Kernel monitora o ciclo de vida de cada processo filho, garantindo que o travamento de um módulo não comprometa a estabilidade do "sistema" principal.

Portabilidade de Configuração: Todas as preferências de usuário, logs e estados são armazenados localmente, garantindo uma experiência persistente onde quer que a pasta esteja.

---

## 📦 Funcionalidades Principais
[x] Kernel Centralizado: Gerenciamento robusto de janelas e eventos.

[x] Estrutura Portátil: Sistema de arquivos virtual que suporta movimentação entre diferentes drives.

[x] Carregamento Dinâmico: Sistema de plugins estilo "hot-swap" para novos aplicativos.

[x] Sandbox Interna: Proteção de diretório para evitar leitura/escrita fora da pasta raiz.

[x] Design Adaptativo: Interface inspirada em conceitos modernos de OS, rodando via renderização leve de GUI.

---

## 👥 Créditos
Este projeto é desenvolvido e mantido por:

[DhaaankMK] – Desenvolvedor Líder, Arquiteto de Sistemas e entusiasta de low-level development.

---

## ⚠️ Isenção de Responsabilidade (Disclaimer)
O FolderOS é um projeto de pesquisa e desenvolvimento de sistemas operacionais experimentais. Ao utilizar esta ferramenta, você concorda que:

Uso Educacional: A ferramenta é destinada ao aprendizado de arquitetura de sistemas e manipulação de processos.

Ambiente Controlado: Embora projetado para isolamento, o autor não se responsabiliza por comportamentos inesperados em sistemas legados ou permissões de rede que o script possa tentar acessar.

Status do Projeto: O FolderOS é um software experimental (Alpha). Bugs e instabilidades são esperados durante o desenvolvimento.

---

## ⚖️ Licença e Termos de Uso
Este projeto está disponível sob a licença "Source Available":

Uso Pessoal: Sinta-se livre para clonar, estudar e modificar o código para fins de aprendizado e prototipagem.

Proibição Comercial: Não é permitida a venda deste projeto ou sua distribuição como um produto comercial fechado sem autorização expressa.

Atribuição: Sempre mantenha os créditos originais ao autor em qualquer fork ou derivação do projeto.

---

*FolderOS © 2026 - Evoluindo o conceito de portabilidade de software.*
