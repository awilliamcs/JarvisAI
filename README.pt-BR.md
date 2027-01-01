<div align="center">

# Jarvis IA

<p><b>Agentes especialistas e quatro skills que levam uma alteração do card (Jira ou issue do GitHub) até a entrega.</b></p>

<p>
  <img src="https://img.shields.io/badge/license-MIT-2563eb" alt="MIT license">
  <img src="https://img.shields.io/badge/Claude%20Code-compatible-7c3aed" alt="Claude Code compatible">
  <img src="https://img.shields.io/badge/GitHub%20Copilot-compatible-16a34a" alt="GitHub Copilot compatible">
  <img src="https://img.shields.io/badge/OpenAI%20Codex-compatible-0ea5e9" alt="OpenAI Codex compatible">
  <img src="https://img.shields.io/badge/Google%20Antigravity-compatible-ea4335" alt="Google Antigravity compatible">
  <img src="https://img.shields.io/badge/Agent%20Skills-standard-475569" alt="Agent Skills standard">
</p>

<p><a href="README.md">English</a> · <b>Português</b></p>

**Versão:** 2.22 · [CHANGELOG](CHANGELOG.pt-BR.md) · `/jarvis version` mostra a versão instalada

</div>

**Índice**

<!-- toc -->

| Tema | Seções |
| --- | --- |
| **Começar** | [Pré-requisitos](#pré-requisitos) · [Primeiro uso em 5 minutos](#primeiro-uso-em-5-minutos) |
| **As skills** | [jarvis - o roteador](#jarvis---o-roteador) · [jarvis-dev - desenvolvimento guiado por especificação](#jarvis-dev---desenvolvimento-guiado-por-especificação) · [jarvis-docs - documentação de um sistema](#jarvis-docs---documentação-de-um-sistema) · [jarvis-sdlc - um card sem ninguém no teclado](#jarvis-sdlc---um-card-sem-ninguém-no-teclado) |
| **O projeto** | [Documentação](#documentação) · [Instalação](#instalação) · [Agentes](#agentes) |
| **Desenvolvimento** | [Como contribuir](#como-contribuir) · [Autor](#autor) |

<!-- /toc -->

O Jarvis IA ajuda no desenvolvimento de software: um fluxo que trabalha desde a criação do card, especificação e refinamento até a entrega final.

Time de 60 agentes especialistas e quatro skills, compatível com **Claude Code**, **GitHub Copilot** (VS Code, Copilot CLI), **OpenAI Codex** ([documents/pt-BR/codex.md](documents/pt-BR/codex.md)) e **Google Antigravity** ([documents/pt-BR/antigravity.md](documents/pt-BR/antigravity.md)), e com qualquer harness que siga o padrão Agent Skills. As skills e os agentes são escritos em inglês; tudo o que o Jarvis gera sai no idioma configurado por empresa (inglês por padrão).

**O que ele faz e por quê, em linguagem simples:** a [Wiki](https://github.com/awilliamcs/JarvisAI/wiki) (em inglês) - as regras que o Jarvis impõe, as funcionalidades, as etapas e os estados de um card e como as partes se conectam.

| Skill | O que faz |
| ----- | --------- |
| `jarvis` | Roteador: você indica o agente ou o Jarvis escolhe um ou mais especialistas. Um pedido que altera código passa por uma triagem: resposta direta, fluxo compacto (`/jarvis quick`) ou o `jarvis-dev` completo - [mais](#jarvis---o-roteador) |
| `jarvis-dev` | Desenvolvimento de uma feature guiado por especificação: Constitution → Specify → Plan → Tasks → Execute (teste primeiro) → Validation → testes de aceitação → push → Entrega, cada etapa fechada por um gate determinístico - [mais](#jarvis-dev---desenvolvimento-guiado-por-especificação) |
| `jarvis-docs` | Documentação de um sistema inteiro: As-Is por engenharia reversa do código, To-Be para uma migração, sync depois de uma alteração, publicação local ou no Confluence - [mais](#jarvis-docs---documentação-de-um-sistema) |
| `jarvis-sdlc` | Um card (Jira ou issue do GitHub) do planejamento ao pull request sem ninguém no teclado: as pessoas respondem o planejamento e aprovam, um orquestrador em Python faz o resto - [mais](#jarvis-sdlc---um-card-sem-ninguém-no-teclado) |
| `jarvis-test` | Em breve |

<p align="center">
  <img src="documents/assets/overview.pt-BR.png" alt="Jarvis IA: as quatro skills e o que elas compartilham" width="880">
  <br><sub><em>Jarvis IA: as quatro skills e o que elas compartilham</em></sub>
</p>

> **Deixe com a cara da sua empresa.** Duas propriedades opcionais por empresa adaptam o fluxo sem mexer nas skills: os [agentes personalizados](documents/pt-BR/jarvis-dev.md#agentes-personalizados-por-empresa) rodam a checagem própria da empresa no fim de uma etapa, e os [guardrails](documents/pt-BR/jarvis-dev.md#guardrails-por-empresa) são as regras que valem em todas as etapas do `jarvis-dev` e do `jarvis-sdlc`. Exemplos prontos para copiar: [documents/examples/](documents/examples/).

## Pré-requisitos

| Ferramenta | Para quê | Observação |
| ---------- | -------- | ---------- |
| Python 3 | Setup, gates, estatísticas e painel | Só biblioteca padrão, nada para instalar. Os hooks das skills chamam `python3`: no Windows, confira se `python3 --version` responde |
| Git | Commits por tarefa, diff da feature, push | - |
| PowerShell 7 (`pwsh`) | Cliente do Jira (`setups/jira/jira.ps1`) e `setups/jarvis/set-artifacts-dir.ps1` | No Windows, o Windows PowerShell 5.1 que já vem instalado também serve; no Linux e no macOS, [instale o `pwsh`](https://learn.microsoft.com/powershell/scripting/install/installing-powershell). Sem Jira, não é necessário |
| `gh` (GitHub CLI) | Revisão de Pull Request (`code-reviewer`, `github-pr`); leitura de issues do GitHub quando a ferramenta não tem o MCP do GitHub | Opcional |
| O que os projetos da empresa precisam para subir (ex.: Docker) | [Testes de aceitação](documents/pt-BR/jarvis-dev.md#etapa-testes-de-aceitação): os comandos do arquivo de testes da empresa sobem cada projeto | Só para empresa com arquivo de testes |

O desenvolvimento e os testes são feitos no Windows; os exemplos de caminho usam `C:\`. Em Linux e macOS, use caminhos do seu sistema (`~/jarvis-artifacts`).

## Primeiro uso em 5 minutos

```bash
# 1. Clone e rode o setup unificado (pergunta só o que faltar; Enter vazio = não usar aquela ferramenta)
python setups/setup.py

# 2. Reinicie o terminal e o editor (variáveis de ambiente novas)

# 3. Confira
python setups/setup.py --show
python scripts/jarvis_paths.py

# 4. Use
#   /jarvis agents                           → lista os agentes
#   /jarvis-dev implementa o card NN-1234   → fluxo SDD completo a partir do Jira
```

A configuração fica num **arquivo de uso**, fora do repositório: `<install.project_dir>/jarvis.config.json` ou, sem `install.project_dir`, `~/.jarvis/config.json`. O setup o cria a partir do [`setups/jarvis.config.example.json`](setups/jarvis.config.example.json) (o modelo, sem credenciais) e, a cada execução seguinte, acrescenta as propriedades novas da versão sem mexer no que você preencheu. Editar um parâmetro vale na hora. Cada **empresa** tem a sua origem de cards (Jira ou [GitHub Issues](documents/pt-BR/github-issues.md)), o seu diretório de artefatos, idioma e credenciais; o Jira e o Confluence são acessados [primeiro pelo MCP da Atlassian da sua ferramenta e, como alternativa, pela API REST](documents/pt-BR/atlassian-access.md). Todas as opções, os scripts avulsos e os problemas comuns: [documents/pt-BR/setup.md](documents/pt-BR/setup.md).

## jarvis - o roteador

Indique o agente no prompt ("usa o postgres-dba") ou deixe o Jarvis escolher um ou mais dos 60 especialistas. Um pedido que altera código passa por uma triagem: uma resposta **direta** de um agente quando nenhum código do repositório muda; o **fluxo compacto** (`/jarvis quick`) para uma alteração pequena, de até três arquivos - spec inline, tarefas, execução com teste primeiro e um commit por tarefa, Validation e push, com uma única pergunta; ou o **`jarvis-dev`** completo.

```
/jarvis cria um endpoint FastAPI de upload de avatar      # o Jarvis escolhe os agentes
/jarvis postgres-dba analisa essa query lenta             # agente indicado (nome ou apelido)
/jarvis system-architect+infra-cost-estimator migrar pro EKS?
/jarvis revisa minhas alterações antes do PR              # code-reviewer (modo Local)
/jarvis revisa https://github.com/org/repo/pull/142       # code-reviewer (modo PR)
/jarvis corrige o limite de 100 linhas da exportação CSV  # altera código, pequeno: fluxo compacto (quick)
/jarvis quick adiciona o filtro por status na listagem    # fluxo compacto, nomeado
/jarvis agents                                            # lista os agentes disponíveis
/jarvis docs documenta o monolito antes da migração       # fluxo de documentação (jarvis-docs)
/jarvis evals candidates                                  # manutenção do próprio Jarvis: falhas reais que podem virar casos de eval
```

<p align="center">
  <img src="documents/assets/triage.pt-BR.png" alt="jarvis: as três raias de um pedido" width="760">
  <br><sub><em>jarvis: as três raias de um pedido</em></sub>
</p>

Saiba mais: todos os agentes em [documents/agents.md](documents/agents.md); o fluxo compacto em [documents/pt-BR/jarvis-dev.md](documents/pt-BR/jarvis-dev.md#fluxo-compacto); as regras do roteador no [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide) da Wiki.

## jarvis-dev - desenvolvimento guiado por especificação

Toda sessão pergunta a empresa e depois leva a feature por Constitution → Specify → Plan (opcional) → Tasks → Execute → Validation → testes de aceitação → push → Entrega. Cada etapa termina num gate determinístico e numa pergunta; os testes de cada tarefa são vistos falhando antes de o código ser escrito; um Verifier independente e uma revisão da feature inteira (negócio e código, até 5 rodadas de correção automática) vêm antes do push; a Entrega escreve o texto do pull request. Um painel local mostra a execução: etapas, tempo, tokens e custo estimado.

```
/jarvis-dev implementa o card NN-1234                   # feature completa a partir de um card do Jira
/jarvis-dev especifica a feature exportar pedidos em CSV  # sem card
/jarvis-dev avanço automático, implementa o card NN-1234  # sem parar em cada etapa
/jarvis-dev resume                                      # continua de onde parou
```

<p align="center">
  <img src="documents/assets/dev-flow.pt-BR.png" alt="jarvis-dev: as etapas de uma feature" width="880">
  <br><sub><em>jarvis-dev: as etapas de uma feature</em></sub>
</p>

Saiba mais: [documents/pt-BR/jarvis-dev.md](documents/pt-BR/jarvis-dev.md) - todas as linhas de prompt, o diretório dos artefatos, como o fluxo garante qualidade, as etapas Validation, Testes de aceitação e Entrega, os agentes personalizados e os guardrails. As etapas e as suas regras em linguagem simples: [Flows and states](https://github.com/awilliamcs/JarvisAI/wiki/Flows-and-states) e [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide) da Wiki.

## jarvis-docs - documentação de um sistema

Documenta um sistema inteiro, independente de como ele é desenvolvido: **As-Is** (o que existe, por engenharia reversa do código - a base antes de uma migração, ex.: monolito → microserviços), **To-Be** (arquitetura alvo, decisões, contratos, plano de migração, uma especificação e um runbook por serviço), **sync** (só o que uma alteração afetou) e **publish** (Local ou Confluence, sempre perguntado). Os documentos ficam fora do repositório, versionados por execução, no idioma da empresa.

<p align="center">
  <img src="documents/assets/docs-flow.pt-BR.png" alt="jarvis-docs: modos e etapas de uma execução" width="880">
  <br><sub><em>jarvis-docs: modos e etapas de uma execução</em></sub>
</p>

Saiba mais: [documents/pt-BR/jarvis-docs.md](documents/pt-BR/jarvis-docs.md). Um exemplo real do que ele produz: a [Wiki](https://github.com/awilliamcs/JarvisAI/wiki) deste repositório é a documentação As-Is do próprio Jarvis IA.

## jarvis-sdlc - um card sem ninguém no teclado

Leva um card - do Jira ou uma issue do GitHub - do planejamento ao pull request num runner. As pessoas ficam onde importam: respondem as perguntas do planejamento - todas antes do desenvolvimento, numa thread do Slack ou nos comentários do card -, um aprovador nomeado dá o OK e uma pessoa revisa e faz o merge do pull request. Depois do OK o desenvolvimento não para por uma decisão: segue a recomendada e a lista no pull request e no card. Um orquestrador em Python, não o LLM, conduz o fluxo e roda os mesmos gates do `jarvis-dev`; funciona com Claude Code, Codex, Copilot CLI e Antigravity CLI. Os cards podem ser captados do quadro do Jira ou do GitHub Projects da empresa. Tudo fica desligado até uma empresa ligar.

<p align="center">
  <img src="documents/assets/sdlc-card-flow.pt-BR.png" alt="jarvis-sdlc: um card do planejamento ao pull request" width="760">
  <br><sub><em>jarvis-sdlc: um card do planejamento ao pull request</em></sub>
</p>

Saiba mais: [documents/pt-BR/sdlc.md](documents/pt-BR/sdlc.md) (como funciona, configuração, comandos) e [documents/pt-BR/sdlc-setup.md](documents/pt-BR/sdlc-setup.md) (uma empresa, passo a passo); as peças: [GitHub Actions](setups/github/README.pt-BR.md), [ponte do Slack](setups/slack/README.pt-BR.md) e [painel central](setups/dashboard/README.pt-BR.md). A vida de um card e as suas paradas: [Flows and states](https://github.com/awilliamcs/JarvisAI/wiki/Flows-and-states) da Wiki.

## Documentação

**Wiki** (em inglês) - o que o Jarvis IA faz, as regras que impõe e por quê, escrita para leitores de produto, QA, operação e engenharia: [github.com/awilliamcs/JarvisAI/wiki](https://github.com/awilliamcs/JarvisAI/wiki)

| Página | Leia para |
| --- | --- |
| [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide) | entender cada regra em linguagem simples: o que decide, por quê e o que acontece quando não é cumprida |
| [Functional catalog](https://github.com/awilliamcs/JarvisAI/wiki/Functional-catalog) | ver o que o Jarvis faz: funcionalidades e casos de uso |
| [Flows and states](https://github.com/awilliamcs/JarvisAI/wiki/Flows-and-states) | acompanhar as jornadas, as etapas e os estados de um card |
| [Architecture](https://github.com/awilliamcs/JarvisAI/wiki/Architecture) | ter a visão geral: as partes e como se conectam |
| [Domain](https://github.com/awilliamcs/JarvisAI/wiki/Domain) | conhecer os conceitos e o glossário |
| [Security](https://github.com/awilliamcs/JarvisAI/wiki/Security) | saber quem pode fazer o quê e para onde vai cada credencial |
| [APIs and integrations](https://github.com/awilliamcs/JarvisAI/wiki/APIs-and-integrations) | ver as conexões com Jira, GitHub, Slack, as ferramentas de IA e os painéis |
| [Home](https://github.com/awilliamcs/JarvisAI/wiki/Home) | as doze páginas |

Os guias abaixo existem em inglês e em português; as referências que os agentes e as skills leem existem só em inglês.

**Guias**

| Documento | O que cobre | English | Português |
| --- | --- | --- | --- |
| jarvis-dev | O fluxo guiado por especificação em detalhe: linhas de prompt, o fluxo compacto, o diretório dos artefatos, como a qualidade é garantida, as etapas Validation, Testes de aceitação e Entrega, os agentes personalizados e os guardrails | [jarvis-dev.md](documents/jarvis-dev.md) | [jarvis-dev.md](documents/pt-BR/jarvis-dev.md) |
| jarvis-docs | O fluxo de documentação: linhas de prompt, os pacotes, o diretório da documentação e a publicação | [jarvis-docs.md](documents/jarvis-docs.md) | [jarvis-docs.md](documents/pt-BR/jarvis-docs.md) |
| Setup | O que fazer uma vez por máquina, os scripts de setup, o arquivo de configuração e as rotinas que o `jarvis-dev` executa sozinho | [setup.md](documents/setup.md) | [setup.md](documents/pt-BR/setup.md) |
| jarvis-sdlc | Como funciona o fluxo sem ninguém no teclado: as ferramentas, os blocos de configuração, os comandos, os estados do card e os limites | [sdlc.md](documents/sdlc.md) | [sdlc.md](documents/pt-BR/sdlc.md) |
| Evals | Como os prompts do próprio Jarvis são medidos: os três tipos de caso, quando rodam, o gate de versão, como uma falha real vira um caso e como os modelos são comparados nos mesmos casos | [evals.md](documents/evals.md) | [evals.md](documents/pt-BR/evals.md) |
| Feedback da revisão | O que as pessoas escrevem na revisão dos pull requests do fluxo vira lição, candidato de eval e sugestão para as diretrizes da memória do projeto | [pr-feedback.md](documents/pr-feedback.md) | [pr-feedback.md](documents/pt-BR/pr-feedback.md) |
| ai-memory | Memória de longo prazo por empresa (opcional, desligada por padrão): servidor Docker local ou remoto, o que o Jarvis consulta e publica, backup, segurança e o que não foi exercitado | [memory.md](documents/pt-BR/memory.md) |
| Configuração do jarvis-sdlc | Uma empresa do zero até o primeiro card, passo a passo: Jira, o intake dos cards, GitHub e, opcionalmente, Slack | [sdlc-setup.md](documents/sdlc-setup.md) | [sdlc-setup.md](documents/pt-BR/sdlc-setup.md) |
| OpenAI Codex | Instalação para o Codex, o que difere do Claude Code e o que ainda não foi verificado contra a ferramenta real | [codex.md](documents/codex.md) | [codex.md](documents/pt-BR/codex.md) |
| Google Antigravity | Instalação para o Antigravity (app, IDE, CLI `agy`), o que difere do Claude Code, o driver `agy` do jarvis-sdlc e o que não foi verificado | [antigravity.md](documents/antigravity.md) | [antigravity.md](documents/pt-BR/antigravity.md) |
| Acesso à Atlassian | MCP da ferramenta primeiro, API REST como alternativa: a verificação que todo agente e skill faz antes de acessar o Jira ou o Confluence | [atlassian-access.md](documents/atlassian-access.md) | [atlassian-access.md](documents/pt-BR/atlassian-access.md) |
| GitHub Issues | Uma empresa cujos cards são issues do GitHub em vez de cards do Jira: configuração, como citar uma issue (`GH-123`), canais de leitura, segurança e as labels do `jarvis-sdlc` | [github-issues.md](documents/github-issues.md) | [github-issues.md](documents/pt-BR/github-issues.md) |
| API do Jira | O canal alternativo: como os agentes acessam o Jira com o e-mail e o token da empresa, e o cliente `jira.ps1` | [jira-api.md](documents/jira-api.md) | [jira-api.md](documents/pt-BR/jira-api.md) |
| API do Confluence | Como o `jarvis-docs` publica no Confluence (`publish_docs.py`) | [confluence-api.md](documents/confluence-api.md) | [confluence-api.md](documents/pt-BR/confluence-api.md) |

**Componentes do jarvis-sdlc** (`setups/`)

| Documento | O que cobre | English | Português |
| --- | --- | --- | --- |
| GitHub Actions | Os cinco workflows do repositório de código, como iniciar um comando, variáveis e segredos do repositório, Copilot, Codex e Antigravity | [README.md](setups/github/README.md) | [README.pt-BR.md](setups/github/README.pt-BR.md) |
| Ponte do Slack | Opcional. O serviço que transforma menções ao bot em `plan`, `answer` e `approve`: quem é autenticado, o app do Slack, o token do GitHub, como executar e os limites | [README.md](setups/slack/README.md) | [README.pt-BR.md](setups/slack/README.pt-BR.md) |
| Painel central | A página opcional com todos os cards: rodar o servidor, apontar as execuções para ele e o que é enviado | [README.md](setups/dashboard/README.md) | [README.pt-BR.md](setups/dashboard/README.pt-BR.md) |

**Referências** (só em inglês)

| Documento | O que cobre |
| --- | --- |
| [documents/agents.md](documents/agents.md) | Cada um dos 60 agentes: o que faz, quando usar, o que entrega e com quem combina (gerado) |
| [documents/agents-index.md](documents/agents-index.md) | Uma linha por agente; o que o `jarvis-dev` lê no Tasks (gerado) |
| [documents/examples/custom-agent-example.md](documents/examples/custom-agent-example.md) | Agente personalizado de uma empresa, pronto para copiar: revisão de segurança no fim da Validation |
| [documents/examples/guardrails-example.md](documents/examples/guardrails-example.md) | Arquivo de guardrails de uma empresa, pronto para copiar |
| [documents/ref-memory-templates.md](documents/ref-memory-templates.md) | Esqueletos dos arquivos da memória do projeto, usados pelo `project-memory-keeper` |
| [documents/ref-postgres-diagnostics.md](documents/ref-postgres-diagnostics.md) | Queries de diagnóstico do PostgreSQL, usadas pelo `postgres-dba` |
| [documents/ref-sqlserver-diagnostics.md](documents/ref-sqlserver-diagnostics.md) | Queries de diagnóstico do SQL Server, usadas pelo `sqlserver-dba` |
| [documents/ref-cache-search-examples.md](documents/ref-cache-search-examples.md) | Modelos de saída de cache e busca, usados pelo `cache-search-engineer` |
| [skills/jarvis/SKILL.md](skills/jarvis/SKILL.md) | O roteador: catálogo de agentes, triagem e o fluxo compacto |
| [skills/jarvis-dev/SKILL.md](skills/jarvis-dev/SKILL.md) | O fluxo SDD; o processo de cada etapa está em [references/](skills/jarvis-dev/references/) |
| [skills/jarvis-docs/SKILL.md](skills/jarvis-docs/SKILL.md) | O fluxo de documentação; etapas, contrato de escrita, publicação e sync em [references/](skills/jarvis-docs/references/) |
| [skills/jarvis-sdlc/SKILL.md](skills/jarvis-sdlc/SKILL.md) | O fluxo sem ninguém no teclado; contrato, política e um prompt por etapa em [references/](skills/jarvis-sdlc/references/) |

## Instalação

**Como plugin** - aponte o Claude Code ou o Copilot para este repositório (ambos reconhecem `.claude-plugin/plugin.json`).

**Sem plugin** - `python setups/setup.py` (recomendado) ou diretamente:

```bash
python setups/install.py --target claude  --scope project --project /caminho/do/projeto
python setups/install.py --target copilot --scope project --project /caminho/do/projeto
python setups/install.py --target codex   --scope user        # ~/.agents (skills) e ~/.codex (agentes, hooks)
python setups/install.py --target antigravity --scope user    # ~/.gemini/config (skills, subagentes, hooks.json)
python setups/install.py --target all     --scope user        # ~/.claude, ~/.copilot, ~/.agents, ~/.codex e ~/.gemini/config
```

Como chamar as skills depois de instalar:

| Ferramenta | Chamada | Antes do primeiro uso |
| --- | --- | --- |
| Claude Code | `/jarvis ...` (como plugin, também `/jarvis:jarvis`) | Não mantenha o plugin e uma instalação `--scope user` ao mesmo tempo ([setup.md](documents/pt-BR/setup.md#2-instalar-skills-e-agentes)) |
| GitHub Copilot | `/jarvis ...` no chat do VS Code ou no Copilot CLI | - |
| OpenAI Codex | `$jarvis ...`, `$jarvis-dev ...` | Rode `/hooks` uma vez para confiar nos hooks do Jarvis; libere a pasta de artefatos e a rede ([codex.md](documents/pt-BR/codex.md)) |
| Google Antigravity | `/jarvis ...`, `/jarvis-dev ...` numa conversa nova | Libere a pasta de artefatos, `python`/`git` e a rede ([antigravity.md](documents/pt-BR/antigravity.md)) |

Onde cada ferramenta recebe as skills, os agentes e os hooks: [documents/pt-BR/setup.md](documents/pt-BR/setup.md#2-instalar-skills-e-agentes).

## Agentes

Cada um dos 60 agentes - o que faz, quando usar, o que entrega e com quais agentes se combina: [documents/agents.md](documents/agents.md); uma linha por agente em [documents/agents-index.md](documents/agents-index.md).

## Como contribuir

Como propor uma alteração, as verificações antes de um pull request, os testes do próprio Jarvis, a versão e a estrutura do repositório: [CONTRIBUTING.pt-BR.md](CONTRIBUTING.pt-BR.md). Uma falha de segurança: [SECURITY.pt-BR.md](SECURITY.pt-BR.md).

## Autor

Criado e mantido por **Andrew Souza** ([LinkedIn](https://www.linkedin.com/in/andrewwcs)): Tech Lead e Engenheiro de Software Sênior, com mais de 15 anos construindo sistemas SaaS e corporativos em .NET e C# e mestrado em Inteligência Artificial. Constrói fluxos de agentes de IA com LLMs e Claude Code para times de desenvolvimento, em torno do desenvolvimento orientado a especificação.

E sim, o nome é uma homenagem ao J.A.R.V.I.S., o assistente de IA do Homem de Ferro nos filmes da Marvel. O projeto nasceu da vontade de um fã de ter o próprio Jarvis ajudando no dia a dia do desenvolvimento. É um projeto de fã, independente e sem nenhum vínculo oficial com a Marvel.

Todas as skills do Jarvis IA se apoiam em quatro bases: estudos do mestrado em Inteligência Artificial, casos de uso reais em times de desenvolvimento, o método de Spec-Driven Development (SDD) do [specdriven.ai](https://specdriven.ai/), que dá forma ao fluxo do `jarvis-dev`, e o [The AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook).

Distribuído sob a [licença MIT](LICENSE).
