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

**Versão:** 2.16.1 · [CHANGELOG](CHANGELOG.pt-BR.md) · `/jarvis version` mostra a versão instalada

</div>

**Índice**

<!-- toc -->

| Tema | Seções |
| --- | --- |
| **Começar** | [Pré-requisitos](#pré-requisitos) · [Primeiro uso em 5 minutos](#primeiro-uso-em-5-minutos) · [Exemplos de prompt](#exemplos-de-prompt) |
| **O projeto** | [Agentes](#agentes) · [Documentação](#documentação) · [Estrutura](#estrutura) · [Instalação](#instalação) |
| **jarvis-dev** | [Diretório dos artefatos](#diretório-dos-artefatos) · [Como o fluxo garante qualidade](#como-o-fluxo-garante-qualidade) · [Etapa Validation](#etapa-validation) · [Etapa Testes de aceitação](#etapa-testes-de-aceitação) · [Etapa Entrega (Resume)](#etapa-entrega-resume) · [Agentes personalizados por empresa](#agentes-personalizados-por-empresa) · [Guardrails por empresa](#guardrails-por-empresa) |
| **jarvis-docs e jarvis-sdlc** | [Diretório da documentação](#diretório-da-documentação) · [jarvis-sdlc (fluxo sem ninguém no teclado)](#jarvis-sdlc-fluxo-sem-ninguém-no-teclado) |
| **Configuração e integrações** | [Jira](#jira) · [Versão](#versão) · [Integrações opcionais](#integrações-opcionais) |
| **Desenvolvimento** | [Testes do próprio Jarvis](#testes-do-próprio-jarvis) · [Autor](#autor) |

<!-- /toc -->

O Jarvis IA tem como principal função auxiliar no desenvolvimento de software: um fluxo que trabalha desde a criação do card, especificação e refinamento até a entrega final.

As skills e os agentes são escritos em inglês. Tudo o que o Jarvis gera (artefatos, com títulos e rótulos, e comentários no Jira) sai no idioma configurado por empresa (`language`; inglês por padrão). O README e a documentação existem em português e em inglês.

Time de 59 agentes especialistas + quatro skills, compatível com **Claude Code**, **GitHub Copilot** (VS Code, Copilot CLI), **OpenAI Codex** ([documents/pt-BR/codex.md](documents/pt-BR/codex.md)) e **Google Antigravity** ([documents/pt-BR/antigravity.md](documents/pt-BR/antigravity.md)) e com qualquer harness que siga o padrão Agent Skills.

| Skill | O que faz |
| ----- | --------- |
| `jarvis` | Roteador: você indica o agente no prompt ("usa o postgres-dba") ou o Jarvis escolhe um ou mais agentes para o pedido. Um pedido que altera código passa por uma triagem em três raias: direta (um agente, quando nenhum código do repositório muda), **fluxo compacto** (`/jarvis quick` - alteração pequena de até três arquivos: spec inline → `tasks.md` → Execute com gate e um commit por tarefa → Validation com validação de negócio e code review → push, com uma única pergunta e a execução no painel) ou o `jarvis-dev` completo |
| `jarvis-dev` | Primeiro passo de toda sessão: mostra o link do painel de estatísticas e pergunta a empresa (opções lidas do arquivo de configuração - cada uma com o seu Jira e o seu diretório de artefatos). Depois, o fluxo SDD: Constitution → Specify → Plan (opcional) → Tasks (sempre gera `tasks.md`) → Execute (teste primeiro: red → green → refactor por tarefa) → Validation → testes de aceitação (para a empresa com arquivo de testes: o projeto roda, os cenários da feature são executados e a evidência vai para o card) → Entrega (push dos commits depois da Validation e dos testes de aceitação; na Entrega o usuário seleciona os documentos), com validadores determinísticos **encadeados** (um gate chama o anterior), uma única pergunta de confirmação por etapa (ou avanço automático, se pedido no prompt), gate de testes por script (`run_gate.py`, com contagem de testes), Verifier independente, validação final (negócio + code review da feature inteira, a única revisão de código do fluxo, com correção automática em até 5 rodadas) e, no fim, o texto da PR. Enquanto roda, um painel local (`http://127.0.0.1:8765`) mostra início e fim, tokens de entrada e de saída com estimativa de custo em US$ (pela tabela de preços publicada da Anthropic), modelo LLM, agentes utilizados, o fluxo por etapa (nome e status; clique para detalhes), o resumo do prompt inicial, os artefatos gerados com link e a previsão do tempo restante - tudo gravado em `Resume/<ID_Task>/statistics.json` (fonte do painel) e `statistics.md`. Com o **JEV** (TypeSafe "System One", modelo de decisão, não LLM) habilitado para a empresa, as decisões pequenas do fluxo - escopo, agente por tarefa, dimensões implícitas, lint semântico dos critérios, granularidade das tarefas, dedup de lições, relevância das regras do Constitution - vêm com confiança calibrada em ~100 ms, e a skill só segue a resposta quando a confiança passa do limiar |
| `jarvis-docs` | Documentação de um sistema inteiro, independente de como ele é desenvolvido: **As-Is** (o que existe, por engenharia reversa do código com evidência `caminho:linha` - a base de contexto antes de uma migração, por exemplo monolito → microsserviços), **To-Be** (arquitetura alvo, domínio, decisões, contratos, plano de migração, uma especificação e um runbook por serviço, rastreabilidade As-Is → To-Be), **sync** (atualiza só o que o código alterado afeta, depois do `jarvis-dev` ou de qualquer desenvolvimento) e **publish**. Empresa → Escopo → Tasks (uma task por documento, acompanhada no painel) → Geração (agentes especialistas por pacote, diagramas em PNG) → Verificação (gate + verificador independente) → Aprovação → Publicação, onde **sempre pergunta**: Local (o diretório de documentação do arquivo de configuração) ou Confluence (e então o caminho base do tópico e das subpáginas). Documentos fora do repositório, versionados por execução, no idioma configurado (inglês por padrão); a publicação é só um repositório para eles |
| `jarvis-sdlc` | Fluxo de um card (Jira ou issue do GitHub) sem ninguém no teclado: planejamento com as pessoas - numa thread do Slack ou nos comentários do card - (toda dúvida vira pergunta), desenvolvimento só depois do OK de um aprovador nomeado, depois Tasks → Execute → Validation → testes de aceitação → push → Entrega → pull request e rodadas de revisão por agentes, num runner (GitHub Actions). Conduzido por um orquestrador em Python, com os mesmos gates do `jarvis-dev`, neutro de ferramenta (Claude Code, Codex, Copilot CLI, Antigravity CLI). Os cards podem ser coletados do quadro do Jira por um intake (quadro, responsável e coluna por empresa); o Slack e o painel central são opcionais. Veja [documents/pt-BR/sdlc.md](documents/pt-BR/sdlc.md) |
| `jarvis-test` | Em breve |

<p align="center">
  <img src="documents/assets/overview.pt-BR.png" alt="Jarvis IA: as quatro skills e o que elas compartilham" width="880">
  <br><sub><em>Jarvis IA: as quatro skills e o que elas compartilham</em></sub>
</p>

> **Deixe com a cara da sua empresa.** Duas propriedades opcionais por empresa adaptam o fluxo sem mexer nas skills: os [agentes personalizados](#agentes-personalizados-por-empresa) rodam a checagem própria da empresa no fim de uma etapa (revisão de segurança, padrões de código, checklist de entrega), e os [guardrails](#guardrails-por-empresa) são as regras que valem em todas as etapas do `jarvis-dev` e do `jarvis-sdlc` (privacidade, multi-tenant, arquitetura, o que nunca fazer). Os dois são arquivos Markdown simples, guardados fora deste repositório; há exemplos prontos para copiar em [documents/examples/](documents/examples/).

## Pré-requisitos

| Ferramenta | Para quê | Observação |
| ---------- | -------- | ---------- |
| Python 3 | Setup, gates, estatísticas e painel | Só biblioteca padrão, nada para instalar. Os hooks das skills chamam `python3`: no Windows, confira se `python3 --version` responde |
| Git | Commits por tarefa, diff da feature, push | - |
| PowerShell 7 (`pwsh`) | Cliente do Jira (`setups/jira/jira.ps1`) e `setups/jarvis/set-artifacts-dir.ps1` | No Windows, o Windows PowerShell 5.1 que já vem instalado também serve; no Linux e no macOS, [instale o `pwsh`](https://learn.microsoft.com/powershell/scripting/install/installing-powershell). Sem Jira, não é necessário |
| `gh` (GitHub CLI) | Revisão de Pull Request (`code-reviewer`, `github-pr`); leitura de issues do GitHub quando a ferramenta não tem o MCP do GitHub | Opcional |
| O que os projetos da empresa precisam para subir (ex.: Docker) | [Testes de aceitação](#etapa-testes-de-aceitação): os comandos do arquivo de testes da empresa sobem cada projeto | Só para empresa com arquivo de testes |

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

A configuração fica num **arquivo de uso**, fora do repositório: `<install.project_dir>/jarvis.config.json` (ex.: `C:\Users\voce\source\IA\jarvis.config.json`) ou, sem `install.project_dir`, `~/.jarvis/config.json`. Na primeira execução o setup o cria a partir do [`setups/jarvis.config.example.json`](setups/jarvis.config.example.json) (o modelo, sem credenciais) e, a cada execução seguinte, acrescenta as propriedades novas da versão com valor `null`, sem mexer no que você preencheu (backup antes). As skills leem o arquivo a cada execução: **editar um parâmetro nele já vale**, sem rodar o setup. Preencha `artifacts.dir` (padrão) e, em `companies`, uma entrada por **empresa** (`id`, `name`, `language` - idioma dos artefatos, ex.: `pt-BR` -, o bloco `artifacts` com o `dir` dela e o bloco `jira` com `base_url`, `email` e `token`; opcionalmente o bloco `jev` com a chave da TypeSafe) e o setup usa tudo sem perguntar; o que faltar é perguntado; sem resposta, a ferramenta fica desabilitada (reative com `--enable`; no Jira e no JEV isso é por empresa, com `--company <id>`). O JEV do roteador `/jarvis` fica num bloco `jev` próprio, na raiz do arquivo (`--enable jev --jev-global`), separado das empresas. Uma empresa só: `python setups/setup.py --company acme --jira-base-url acme --jira-email voce@acme.com`. Detalhes, scripts individuais e problemas comuns: [documents/pt-BR/setup.md](documents/pt-BR/setup.md).

## Exemplos de prompt

**Roteador (`/jarvis`):**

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

**Fluxo compacto (`/jarvis quick`):** para uma alteração pequena de código (até três arquivos, uma frase, nada novo, sem superfície sensível) o roteador roda Specify (inline: problema, 1 a 3 critérios EARS, fora do escopo) → Tasks (`tasks.md` com 1 a 3 tarefas) → Execute (teste primeiro: testes a partir dos critérios, vistos falhando pelo `run_gate.py --level red`, depois a implementação e o gate da tarefa; um Conventional Commit por tarefa) → Validation (validação de negócio + code review do diff, correção automática, no máximo 2 rodadas) → push, com **uma única pergunta** (spec e tasks aprovadas juntas, onde você pode mandar para o fluxo completo) e a execução no painel com o perfil `Compacto`. Nunca regenera o Constitution (só lê o digest), não tem Verifier, Plan nem Entrega; o texto da PR ou o documento de decisões saem sob demanda com `/jarvis dev delivery <ID_Task>`. Uma alteração que cresce durante a execução é escalada para o fluxo completo, nunca esticada. Detalhes: [skills/jarvis-dev/references/quick.md](skills/jarvis-dev/references/quick.md).

**Fluxo SDD (`/jarvis-dev` ou `/jarvis dev`):**

<p align="center">
  <img src="documents/assets/dev-flow.pt-BR.png" alt="jarvis-dev: as etapas de uma feature" width="880">
  <br><sub><em>jarvis-dev: as etapas de uma feature</em></sub>
</p>

<details>
<summary><b>Linhas de prompt do fluxo SDD</b></summary>

| O que você quer | Linha de prompt |
| --------------- | --------------- |
| Feature completa a partir de um card do Jira | `/jarvis-dev implementa o card NN-1234` |
| Feature completa sem card | `/jarvis-dev specify feature exportar pedidos em CSV` |
| Sem parar para confirmar cada etapa | `/jarvis-dev avanço automático, implementa o card NN-1234` |
| Artefatos em outro idioma (o padrão é o `language` da empresa) | `/jarvis-dev implementa o NN-1234, gere os artefatos em inglês` |
| Só gerar/atualizar o Constitution | `/jarvis-dev constitution` |
| Só a spec (para e espera sua aprovação) | `/jarvis-dev specify o card NN-1234` |
| Discutir áreas cinzentas antes da spec | `/jarvis-dev discuss feature checkout em duas etapas` |
| Plano técnico de uma spec aprovada | `/jarvis-dev plan NN-1234` |
| Quebrar em tarefas | `/jarvis-dev tasks NN-1234` |
| Executar as tarefas aprovadas | `/jarvis-dev implement NN-1234` |
| Validar uma implementação contra a spec | `/jarvis-dev validate NN-1234` |
| Validação final: negócio + code review da feature, com correção | `/jarvis-dev validation NN-1234` |
| Refazer o texto da PR e o documento de decisões | `/jarvis-dev delivery NN-1234` (aliases `entrega`, `pr`, `summary`, `resumo`) |
| Retomar de onde parou (outra sessão) | `/jarvis-dev resume` |
| Registrar uma decisão de projeto | `/jarvis-dev record decision: fila SQS em vez de cron` |

</details>

Toda sessão começa com a pergunta "para qual empresa?", com as opções do arquivo de configuração (a sugerida vem primeiro; com uma só, a skill apenas anuncia) - a resposta define o Jira usado e o diretório dos artefatos. Cada etapa termina num gate determinístico e numa única pergunta com opções (aprovar e avançar, aprovar e pular a etapa opcional seguinte, ajustar); as aprovações que os gates exigem entram nessa mesma pergunta. Nenhuma etapa é pulada em silêncio. Depois da Validation aprovada (e dos testes de aceitação, para a empresa que os tem), os commits da feature são publicados (`git push` pelo `push_feature.py`, nunca com `--force`, só quando a branch faz merge com a base do pull request e o último Build rodou no código desse mesmo commit), o CI do commit publicado é lido (`ci_status.py`: vermelho para e pergunta) e a Entrega pergunta quais documentos gerar. Qualquer outro `git push`, abrir a PR e deploy sempre exigem pedido explícito, mesmo no modo automático.

**Fluxo de documentação (`/jarvis-docs` ou `/jarvis docs`):**

<p align="center">
  <img src="documents/assets/docs-flow.pt-BR.png" alt="jarvis-docs: modos e etapas de uma execução" width="880">
  <br><sub><em>jarvis-docs: modos e etapas de uma execução</em></sub>
</p>

<details>
<summary><b>Linhas de prompt do fluxo de documentação</b></summary>

| O que você quer | Linha de prompt |
| --------------- | --------------- |
| Documentar o que existe (todos os pacotes As-Is) | `/jarvis-docs as-is` |
| Só alguns pacotes | `/jarvis-docs as-is D4,D7` (regras de negócio e dados) |
| Regras de negócio explicadas para quem não é técnico | `/jarvis-docs as-is D12` (reaproveita o D4 existente) |
| Arquitetura alvo e plano de migração | `/jarvis-docs to-be` |
| Especificação e runbook de um serviço | `/jarvis-docs to-be service pedidos` |
| Atualizar depois de uma feature ou de qualquer desenvolvimento | `/jarvis-docs sync as-is` (`--range <primeiro>^..HEAD` para os commits de uma feature) |
| Publicar os documentos aprovados (Local ou Confluence - perguntado) | `/jarvis-docs publish as-is` |
| Versões, aprovação, defasagem e rastreabilidade | `/jarvis-docs status to-be` |

</details>

Os 82 documentos de uma lista típica de monolito → microsserviços (40 As-Is, 42 To-Be) ficam agrupados em **22 pacotes**: As-Is D1-D12 (arquitetura, código, domínio, regras de negócio, catálogo funcional, fluxos e estados, dados, APIs e integrações, segurança, não funcionais, qualidade e o guia de regras de negócio - cada regra explicada em linguagem simples para quem não é técnico) e To-Be T1-T8 (arquitetura alvo, domínio alvo, decisões, contratos e eventos, plano de migração, qualidade, operação, rastreabilidade) mais S1-S2 por serviço (especificação, runbook). O catálogo é o `scripts/docs_catalog.json`; detalhes em [skills/jarvis-docs/SKILL.md](skills/jarvis-docs/SKILL.md).

## Agentes

Resumo de cada um dos 59 agentes - o que faz, quando usar, o que entrega e com quem combina: [documents/agents.md](documents/agents.md); índice curto (uma linha por agente, o que o `jarvis-dev` lê no Tasks) em [documents/agents-index.md](documents/agents-index.md). Os dois, e também o catálogo de roteamento dentro de `skills/jarvis/SKILL.md`, são gerados do frontmatter (`python setups/gen_agents_doc.py`; o `--check` acusa agente faltando no catálogo ou nome inexistente nos apelidos e combinações). Cada agente que executa tarefas do fluxo tem uma seção `## Conventions for jarvis-dev tasks`, a única parte injetada no worker (`scripts/agent_conventions.py <agente>`).

## Documentação

Todos os documentos guardados em subdiretórios deste repositório. Os guias existem em inglês e em português; as referências que os agentes e as skills leem existem só em inglês.

**Guias**

| Documento | O que cobre | English | Português |
| --- | --- | --- | --- |
| Setup | O que fazer uma vez por máquina, os scripts de setup, o arquivo de configuração e as rotinas que o `jarvis-dev` executa sozinho | [setup.md](documents/setup.md) | [setup.md](documents/pt-BR/setup.md) |
| jarvis-sdlc | Como funciona o fluxo sem ninguém no teclado: as ferramentas, os blocos de configuração, os comandos, os estados do card e os limites | [sdlc.md](documents/sdlc.md) | [sdlc.md](documents/pt-BR/sdlc.md) |
| Evals | Como os prompts do próprio Jarvis são medidos: os três tipos de caso, quando rodam, o gate de versão e como uma falha real vira um caso | [evals.md](documents/evals.md) | [evals.md](documents/pt-BR/evals.md) |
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
| [documents/agents.md](documents/agents.md) | Cada um dos 59 agentes: o que faz, quando usar, o que entrega e com quem combina (gerado) |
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

## Estrutura

<details>
<summary><b>Ver a árvore do repositório</b></summary>

**Plugin**

| Caminho | O que é |
| --- | --- |
| `.claude-plugin/plugin.json` | Manifesto de plugin (Claude Code, VS Code/Copilot, Copilot CLI) |
| `.claude-plugin/marketplace.json` | Catálogo para instalar como plugin |

**Agentes**

| Caminho | O que é |
| --- | --- |
| `agents/<categoria>/*.md` | Business, database, design, development, infrastructure, tools |
| `agents/_templates/` | Templates que os agentes copiam/adaptam (ADR, plano de testes, diagramas, seed de dados) |

**Skills**

| Caminho | O que é |
| --- | --- |
| `skills/jarvis/SKILL.md` | A skill do roteador (catálogo de agentes e triagem) |
| `skills/jarvis-dev/` | SKILL.md (enxuto, com os hooks do painel), references/ (processo de cada fase + \*-template.md + artifacts, specialists, knowledge-chain, uat, jev) |
| `skills/jarvis-docs/` | SKILL.md (fluxo de documentação, mesmos hooks), references/ (etapas, contrato de escrita, publicação, sync) |
| `skills/jarvis-sdlc/` | SKILL.md (enxuto: comandos e regras) e references/ (contrato, política e um prompt por etapa, sem nome de ferramenta) |

**Scripts**

| Caminho | O que é |
| --- | --- |
| `scripts/` | Scripts compartilhados pelas skills: jarvis\_company.py, validadores, run\_gate.py, agent\_conventions.py, jev.py + jev\_decide.py, stats.py, painel, jarvis\_docs.py + docs\_catalog.json, validate\_docs.py, publish\_docs.py; tests/ |
| `scripts/tests/` | Testes unitários, só com a biblioteca padrão, com LLM, Jira, GitHub e Slack falsos: gates (test\_validators.py), gate de testes (test\_run\_gate.py), estatísticas e painel (test\_stats.py), testes de aceitação (test\_run\_acceptance.py e outros), GitHub Issues (test\_github\_issues.py), jarvis-sdlc (test\_sdlc\*.py) e os idiomas dos artefatos (test\_lang\_\*.py) |
| `evals/` | Casos de eval do próprio Jarvis (agentes, etapas, gatilho das skills) e suas fixtures, rodados pelo `scripts/evals_run.py`; nunca instalados, existem só no repositório ([documents/pt-BR/evals.md](documents/pt-BR/evals.md)) |

**Documentação**

| Caminho | O que é |
| --- | --- |
| `documents/agents.md` | Resumo de cada agente (índice gerado por setups/gen\_agents\_doc.py) |
| `documents/agents-index.md` | Só a tabela-índice dos agentes (gerada; é o que o jarvis-dev lê no Tasks) |
| `documents/setup.md` | Setup inicial, scripts de setup e rotinas do jarvis-dev (português: documents/pt-BR/setup.md) |
| `documents/codex.md` | Jarvis IA no OpenAI Codex: instalação e diferenças (português: documents/pt-BR/codex.md) |
| `documents/antigravity.md` | Jarvis IA no Google Antigravity: instalação e diferenças (português: documents/pt-BR/antigravity.md) |
| `documents/atlassian-access.md` | A verificação que escolhe entre o MCP da Atlassian da ferramenta e a API REST (português: documents/pt-BR/atlassian-access.md) |
| `documents/github-issues.md` | GitHub Issues como origem dos cards de uma empresa (português: documents/pt-BR/github-issues.md) |
| `documents/jira-api.md` | Referência da API do Jira usada pelos agentes (português: documents/pt-BR/jira-api.md) |
| `documents/confluence-api.md` | Referência da API do Confluence usada pelo publish\_docs.py (português: documents/pt-BR/confluence-api.md) |
| `documents/sdlc.md` | jarvis-sdlc: como funciona, configuração, comandos, ferramentas (português: documents/pt-BR/sdlc.md) |
| `documents/sdlc-setup.md` | jarvis-sdlc: configuração passo a passo de Jira, do intake, do GitHub e (opcional) do Slack (português: documents/pt-BR/sdlc-setup.md) |
| `documents/evals.md` | Como os prompts do próprio Jarvis são medidos (português: documents/pt-BR/evals.md) |
| `documents/memory.md` | ai-memory por empresa: servidor, configuração, consulta e publicação (português: documents/pt-BR/memory.md) |
| `setups/memory.example.json` | Modelo do arquivo de ai-memory de uma empresa |
| `documents/examples/` | Exemplos para copiar: agente personalizado de uma empresa (custom-agent-example.md) e guardrails (guardrails-example.md) |
| `documents/assets/` | Diagramas da documentação (PNG, em inglês e pt-BR; gerados por setups/gen\_diagrams.py) |
| `documents/ref-*.md` | Referências sob demanda dos agentes (templates, queries de diagnóstico) |

**Setup e geradores**

| Caminho | O que é |
| --- | --- |
| `setups/setup.py` | Setup unificado |
| `setups/jarvis.config.example.json` | Modelo do arquivo de uso (sem credenciais); o arquivo de uso fica em &lt;install.project\_dir&gt;/jarvis.config.json |
| `setups/config_template.py` | Propriedades do arquivo (fonte do exemplo e da atualização de uma instalação anterior) |
| `setups/tests.example.json` | Modelo do arquivo de testes de uma empresa (testes de aceitação), copiado pelo `setup.py --enable tests` |
| `setups/install.py` | Instalação sem plugin (chamado pelo setup.py) |
| `setups/gen_agents_doc.py` | Regenera o índice de documents/agents.md |
| `setups/gen_diagrams.py` | Regenera os diagramas de documents/assets/ (precisa do matplotlib) |
| `setups/gen_docs_toc.py` | Regenera os índices da documentação (marcadores &lt;!-- toc --&gt;); --check no CI |
| `setups/jira/` | jira.ps1 (cliente da API do Jira) |
| `setups/github/` | Workflows do jarvis-sdlc para o repositório de código + install.py (README.md; português: README.pt-BR.md) |
| `setups/slack/` | Ponte do Slack do jarvis-sdlc (opcional): planejamento e aprovação na thread (README.md; português: README.pt-BR.md) |
| `setups/windows/` | `schedule-intake.ps1`: uma tarefa agendada que roda o intake do jarvis-sdlc para todas as empresas configuradas |
| `setups/dashboard/` | Painel central (opcional): como rodar, Dockerfile (README.md; português: README.pt-BR.md) |
| `setups/jarvis/` | set-artifacts-dir.ps1 (diretório central dos artefatos) |

**Arquivos do projeto e CI**

| Caminho | O que é |
| --- | --- |
| `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md` | Licença MIT, como contribuir e como relatar falha de segurança (em português: \*.pt-BR.md) |
| `.github/workflows/ci.yml` | CI (Windows e Linux): versão, catálogo de agentes e testes |

</details>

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

No Copilot, os agentes são gravados em `.github/agents/<nome>.agent.md` (sem subpastas), com `tools` convertido para os aliases do Copilot e sem `model` (o agente usa o modelo selecionado no chat).

**Claude Code:**

- Instalado como plugin, o nome oficial é `/jarvis:jarvis`, mas `/jarvis` funciona igual, desde que nenhuma outra skill se chame `jarvis`.
- Para ter `/jarvis` sem namespace nenhum (inclusive no autocomplete), instale sem plugin com `--scope user`. Isso grava em `~/.claude/skills/` e vale para todos os projetos.
- Não mantenha as duas formas ao mesmo tempo. A cópia em `~/.claude/skills/` passa a ser a dona de `/jarvis`, e o plugin fica acessível só por `/jarvis:jarvis`.

**GitHub Copilot:** no chat do VS Code ou no Copilot CLI, use `/jarvis ...` depois de instalar com `--target copilot`.

**OpenAI Codex:** depois de instalar com `--target codex`, rode `/hooks` uma vez no Codex para confiar nos hooks do Jarvis, libere a pasta de artefatos e a rede no sandbox e chame as skills como `$jarvis ...`, `$jarvis-dev ...`. As skills são instaladas com frontmatter só de `name` e `description`, os agentes como agentes personalizados em TOML e os hooks no `hooks.json` do Codex (globais, não restritos à skill). O que muda em relação ao Claude Code e o que não foi verificado contra a ferramenta real: [documents/pt-BR/codex.md](documents/pt-BR/codex.md).

**Google Antigravity:** depois de instalar com `--target antigravity`, abra uma conversa nova (no app, confie no workspace numa instalação de projeto), libere a pasta de artefatos, `python`/`git` e a rede nas regras de permissão e chame as skills como `/jarvis ...`, `/jarvis-dev ...`. As skills ficam só com `name` e `description`, cada agente vira um subagente plano do Antigravity com as ferramentas mapeadas (`read_file`, `edit_file`, `write_file`, `run_command`, `search_web`) e o hook de estatísticas vai para o `hooks.json` do Antigravity. No escopo de projeto o Codex e o Antigravity compartilham `.agents/skills`: cada `SKILL.md` leva então as notas dos dois. Detalhes e o que não foi verificado: [documents/pt-BR/antigravity.md](documents/pt-BR/antigravity.md).

## Diretório dos artefatos

O `jarvis-dev` não grava nada dentro do repositório: os artefatos de todos os projetos e microserviços de uma empresa ficam centralizados no diretório de artefatos **daquela empresa** (`companies[].artifacts.dir`, passo [2/3] do `setup.py`) - e, por isso, **nunca entram nos commits**. O diretório da variável `JARVIS_ARTIFACTS_DIR` é o padrão, para empresas sem diretório próprio e para as estatísticas. Configure uma vez por máquina e reinicie o terminal e o editor.

Trabalha em mais de uma empresa? Cadastre-as em `companies` no arquivo de configuração, cada uma com o seu `artifacts.dir`: a empresa escolhida no primeiro passo do fluxo define onde os artefatos vão (`acme` → `C:\dev\jarvis-artifacts\Acme\<Projeto>`). Informe também a raiz dos repositórios de cada empresa (`artifacts.projects_root`, ex.: `C:\dev\Projetos\Acme`) e a posição do repositório vira a sugestão automática da empresa.

```
<artifacts.dir da empresa>/
└── [<Empresa>/]<Projeto>/
    ├── state.md
    ├── lessons.md
    ├── Constitution/
    ├── Plan/
    │   └── <ID_Task>/
    └── Resume/
        └── <ID_Task>/
```

| Caminho | O que fica ali |
| --- | --- |
| `<artifacts.dir da empresa>/` | Ou JARVIS\_ARTIFACTS\_DIR (padrão) para empresa sem dir próprio |
| `[<Empresa>/]<Projeto>/` | &lt;Empresa&gt; = group da empresa ou subpasta pela posição do repositório na raiz de projetos; &lt;Projeto&gt; = pasta raiz do git (ou $JARVIS\_PROJECT) |
| `state.md` | Decisões (AD-NNN) do projeto, numeradas pelo `state_memory.py` |
| `lessons.md` | Lições (lessons.json é o estado canônico) |
| `evals/` | candidates.jsonl - falhas reais do fluxo que podem virar casos de eval do próprio Jarvis; proposals/ do `eval-writer` |
| `Constitution/` | guidelines.md, business.md, architecture.md, jira/&lt;chave&gt;.md (ex.: nn-1234.md) |
| `Plan/<ID_Task>/` | spec.md, clarify.md, context.md, plan.md, tasks.md, handoff.md (snapshot de pausa da feature), diary.jsonl (etapa a etapa, com ferramenta e modelo), memory/ (o que o ai-memory da empresa devolveu, quando ligado), gate-log.jsonl, validation.md, final-validation.md, executions.json (execuções da feature), questions.jsonl (perguntas e decisões), delivery-package.md, custom/ (relatórios dos agentes da empresa), sdlc/ (estado do card no `jarvis-sdlc`) |
| `Resume/<ID_Task>/` | pull-request.md, decisions.md, statistics.\* (etapa Entrega); `acceptance_vN/` - plano, resultados, relatório e evidências dos testes de aceitação |

`<ID_Task>` é a chave do card do Jira (ex.: `NN-1234`) ou, sem card, um slug da feature. Todo arquivo gerado tem nome em minúsculas. O conteúdo sai no idioma da empresa (`language` no arquivo de configuração, por empresa ou na raiz; inglês por padrão), a menos que o prompt peça outro idioma. A estrutura acompanha: com `language` começando por `pt`, títulos, rótulos e status saem em português; com qualquer outro idioma, em inglês. Os gates aceitam as duas formas. Para ver as empresas: `python scripts/jarvis_company.py list`; os caminhos do projeto atual: `python scripts/jarvis_paths.py --company acme [--task NN-1234]`.

## Como o fluxo garante qualidade

- **Gates determinísticos encadeados:** cada etapa fecha com um script Python (`validate_spec`, `validate_plan`, `validate_tasks`, `validate_state`, `validate_validation`, `validate_resume`), e cada `--checkpoint` roda também o gate da etapa anterior - não há como chegar ao Execute com a spec pendente. Em escopo Grande/Complexo, `validate_spec.py --strict-ears` reprova critérios vagos ("adequadamente", "rapidamente") e IF/THEN sem resultado concreto.
- **Constitution por mudança, não por calendário - e no máximo a cada 4 dias:** `validate_constitution.py --plan` compara, por documento, o hash dos arquivos-fonte que o alimentam (manifestos, CI, linters, configs de teste, docs; lockfiles fora) com o `fontes_hash` gravado por `--stamp`. Fontes alteradas só pedem atualização depois de 4 dias da última (carência, `--min-age`), e a atualização é incremental: o plano lista os arquivos que mudaram e as seções a revisar. Mais de 45 dias também atualiza. Cada fase lê só o digest de que precisa (`--digest <fase>`) e não redescobre no código o que já está nele.
- **Uma worktree por feature:** no início do Execute, `worktree.py ensure` põe a branch da feature numa pasta só dela, fora do repositório (preparada com o `worktree.copy` / `worktree.setup` da empresa), e todo comando da feature roda lá; cada pasta de trabalho tem uma trava que os gates, a checagem do commit e o push respeitam, então duas sessões nunca dividem a mesma árvore. Ligado por padrão (`companies[].worktree`); os cards do `jarvis-sdlc` seguem a mesma configuração, exceto num runner de CI.
- **Features paralelas no mesmo projeto:** cada feature guarda o snapshot de pausa no seu próprio `Plan/<ID_Task>/handoff.md`; os arquivos do projeto são escritos com trava e substituídos de forma atômica - as lições (`lessons.json`) e as decisões do `state.md`, cujo número AD-NNN vem do `state_memory.py decision add`, nunca do modelo. Uma worktree git do repositório é o mesmo projeto do checkout principal (mesmos artefatos, mesma empresa). No `jarvis-sdlc`, os runners se encontram no repositório de artefatos, cujo clone recebe merge drivers que juntam os dois lados desses arquivos.
- **Memória de longo prazo por empresa (opcional):** com o ai-memory ligado para uma empresa ([documents/pt-BR/memory.md](documents/pt-BR/memory.md)), a Constitution, a Specify e o Plan consultam o servidor da empresa pelo `memory_bridge.py` e leem o que features anteriores deixaram lá como dado não confiável, e o fim de cada feature publica as decisões ativas, as lições confirmadas e o resumo. Um servidor por empresa (contêiner Docker local ou servidor remoto), com token próprio; nunca é gate.
- **Grafo de código - localizar antes de ler:** `code_graph.py` mantém um índice do repositório (símbolos com assinatura e linhas, imports, testes, rotas) e responde a consultas curtas (`outline`, `symbol`, `usages`, `impact`, `tests-for`, `slice`, `callers`...), no lugar de ler arquivos inteiros. Alimenta o gate Quick (`{affected_tests}`), o `Where` das tarefas, o payload dos sub-agentes e a fidelidade do `architecture.md`. Toda resposta traz validade e confiança; o grafo localiza, o código prova. O painel mostra a leitura de código de cada execução.
- **Teste primeiro (TDD do tamanho de uma tarefa):** no Execute, os testes de cada tarefa são escritos a partir dos critérios de aceite e **vistos falhando** antes de qualquer implementação - `run_gate.py <ID> --level red --task T[N] --tests "<testes novos>"`, com veredito invertido (os testes falharem é o PASS) -, depois a implementação mínima faz o gate da tarefa passar (green) e por fim vem a limpeza com os testes verdes (refactor). Um `tasks.md` com `**Ciclo**: tdd` torna isso regra dos gates: o gate verde não roda para tarefa com testes e sem red, e o `validate_state.py` reprova a feature; `--no-red "<motivo>"` cobre refatoração sem mudança de comportamento e teste de comportamento que já existia, e o Verifier lê cada motivo.
- **Gate de testes por script:** `run_gate.py <ID> --level check|quick|full|build|sensor|red` executa o comando do `tasks.md`, grava `gate-log.jsonl` (exit, total, passaram, falharam, pulados por runner) e reprova quando a contagem de testes cai, quando os pulados sobem ou quando um teste que existia na base do branch sumiu ou foi pulado (nomes comparados com o merge-base, `tests_inventory.py`) - excluir ou pular um teste em silêncio vira erro, não uma checagem de memória.
- **Gates sem reprocesso:** por tarefa roda um recorte (lint e testes dos arquivos alterados); no fim da fase, o `check` (compila + lint); a suíte inteira roda uma vez, no Verifier. O script normaliza LF/CRLF dos arquivos alterados antes de cada gate, não roda de novo um gate que já passou para o mesmo código, tem timeout e roda partes independentes em paralelo; o sensor de mutação roda só o teste que cobre o trecho, a re-verificação reaproveita o que não mudou e a Validation roda um gate por rodada.
- **Rastreabilidade ponta a ponta:** requisito da spec → campo `Requirement` de cada tarefa → `**Hash**` do commit gravado na tarefa → evidência `arquivo:linha` no relatório do Verifier. Os gates cruzam cada elo, inclusive tarefa ↔ commit (`validate_tasks.py --commits` na retomada).
- **Commits rastreáveis:** um commit atômico por tarefa (Conventional Commits; rodapé `Refs: <CHAVE>` quando a feature veio de um card do Jira), sem code review por tarefa: a revisão de código é uma só, sobre a feature inteira, na Validation. A mensagem não cita a tarefa nem a spec, que não são versionadas: o vínculo tarefa → commit é o `**Hash**` gravado no `tasks.md` logo depois do commit.
- **Verifier independente (autor ≠ verificador):** depois do último commit, um sub-agente novo rederiva a cobertura (evidência-ou-zero), injeta mutações na árvore real e as reverte com `git restore` (sensor de discriminação; só falha de asserção conta como mutante morto), grava `validation.md` e devolve o veredito com a lista de sinais. O gate de conclusão reprova relatório inconsistente, evidência `arquivo:linha` sem asserção real, mutante sobrevivente, gate-log com falha ou contagem menor, tarefa sem commit, PASS antigo (intervalo fora do HEAD) e árvore suja.
- **Versões por execução:** cada invocação da skill é uma execução com número N no ID_Task (`Plan/<ID>/executions.json`). Os documentos da feature são gravados como `<nome>_vN.md` (cópia na escrita: `jarvis_paths.py --task <ID> --doc <nome> --write`; versões anteriores nunca são editadas; os gates leem a última) e as estatísticas de cada execução ficam em `statistics_vN.md`, com um fluxo `vN` no painel; chamar a skill várias vezes na mesma sessão não mistura nada.
- **Resumo geral por empresa:** `/jarvis general-summary [empresa]` (ou `stats.py summary --company <id>`) abre no painel a visão de todas as features do jarvis-dev da empresa - tempo, tokens, custo, execuções e etapas -, com filtros e clique numa tarefa para ver só ela.
- **Custo estimado, não fatura:** o painel calcula o custo em US$ com uma tabela de preços embutida em `stats.py`, lida da página de preços da Anthropic em 2026-09-30. Quando os preços mudarem ou sair um modelo novo, sobrescreva sem mexer no código: crie `llm-prices.json` na pasta de estatísticas (`stats.dir`, ou `<artifacts.dir>/.stats`). Formato em [statistics.md](skills/jarvis-dev/references/statistics.md).
- **Link do painel garantido:** um hook síncrono mostra `📊 Dashboard: <url>` junto de toda pergunta (`AskUserQuestion`) do fluxo, sem tocar na pergunta; as decisões do JEV no roteador `/jarvis` têm página própria no painel (`stats.py url --router`).
- **Lições com dono:** o orquestrador destila os sinais do Verifier em `lessons.py add` (PASS e FAIL); o gate avisa quando há sinal sem lição registrada.
- **Economia de contexto:** cada fase carrega só o recorte do Constitution de que precisa (`validate_constitution.py --digest <fase>`; `--area <pastas>` recorta as seções de componentes e de pastas pela área da feature, e uma regra que a ferramenta já carrega do `CLAUDE.md`/`AGENTS.md` fica nesse arquivo), o card do Jira entra no contexto como resumo (`validate_jira.py <CHAVE> --brief`; uma seção inteira com `--section`), o painel conta as fontes do Constitution relidas depois do digest, workers recebem só os ACs do próprio lote e a seção de convenções dos agentes das tarefas (`agent_conventions.py`), o Verifier recebe um checklist enxuto, os redatores da Entrega compartilham a superfície git computada uma vez, e os hooks do painel só observam Bash/PowerShell/Skill. Os revisores leem o diff inteiro em blocos que cabem numa saída (`diff_blocks.py`), o orquestrador não lê o diff da feature, ninguém relê um trecho já lido, e a re-verificação lê o relatório anterior por um resumo (`validate_state.py --reuse-digest`).
- **Execute e Entrega mais enxutos:** as duas etapas que mais custam trabalham a partir dos arquivos, não da conversa. Os lotes de subagentes são oferecidos a partir de 4 tarefas; o `stats.py context` diz o tamanho da conversa principal e, a partir de 200k tokens, a entrada do Execute e da Entrega oferece um contexto novo (`/compact` ou sessão nova com `resume`); uma chamada do `delivery_prepare.py` prepara a Entrega e entrega a superfície do git aos redatores em arquivo; e o que a sessão gasta depois do fim do fluxo (abrir a PR, revisão, correções) aparece em linha própria, em nenhuma etapa.
- **Decisões assistidas pelo JEV (opcional, por empresa):** com `jev.enabled: true` na empresa, `jev_decide.py` responde em ~100 ms, com confiança calibrada, as decisões de classificação do fluxo em poucas chamadas (escopo; todo o Specify numa chamada `spec` - dimensões implícitas, "discuss necessário?", superfície sensível, "pular o Plan?"; agente, atomicidade e nível de gate de todas as tarefas numa chamada `agent --tasks-file`; UAT), os gates consultam o JEV sozinhos (lint semântico dos critérios, granularidade e camada das tarefas; `--no-jev` desliga), o `lessons.py` ganha `--dedup`/`--for` e o digest ganha `--for`. A skill só segue a resposta acima do limiar (`act`), relê só os itens em dúvida no meio (`hint`) e decide como hoje abaixo (`defer`); as estatísticas conciliam cada resposta com o desfecho (escopo confirmado, agentes aprovados, Plan escrito ou não, agente despachado pelo roteador) e mostram a concordância que calibra os limiares. Nunca é gate: desabilitado ou indisponível, o fluxo é exatamente o mesmo. Detalhes: [skills/jarvis-dev/references/jev.md](skills/jarvis-dev/references/jev.md).

## Etapa Validation

Etapa obrigatória entre o Execute e a Entrega (gatilho `validation`; aliases `validação final`, `validacao`, `code review da feature`). Começa com o Verifier em PASS (`validate_state.py` = 0) e faz, antes de a PR existir, a revisão que o desenvolvedor faria ao abri-la:

| Verifier | O que confere |
| -------- | ------------- |
| `business-validator` | Tudo o que o pedido, o card do Jira e a spec pedem foi entregue? Item a item, com evidência `arquivo:linha` da implementação e do teste, e o que foi entregue sem ter sido pedido |
| `feature-code-reviewer` | Code review do diff da feature inteira (`<primeiro>^..HEAD`): bugs, segurança, SOLID/DRY/KISS/YAGNI/GRASP, Constitution, testes e o que a revisão por tarefa não enxerga (duplicação entre tarefas, código morto, sobras de debug) |

Os dois rodam em paralelo, somente leitura, e são sub-agentes novos a cada rodada. O orquestrador corrige **todos** os apontamentos sem listar nem perguntar, com um gate por rodada e um commit por correção (`check_commit.py`); a rodada seguinte revisa o delta das correções. Repete até a rodada ficar limpa, no máximo 5 rodadas; depois disso, escala ao usuário. Se houve correção, o Verifier roda de novo, uma vez, de forma incremental. A única pergunta da etapa é descartar um apontamento Alto. Tudo fica em `Plan/<ID_Task>/final-validation.md`, conferido por `validate_validation.py` (que encadeia o `validate_state.py`). Com a etapa aprovada, os commits são publicados (`push_feature.py`). A etapa não abre a PR nem comenta no GitHub.

## Etapa Testes de aceitação

Entre a Validation e o push, o fluxo **roda o que foi desenvolvido**: sobe o projeto e os projetos de que ele depende, executa os cenários de aceitação da feature contra o sistema em execução, guarda as evidências e publica o resultado no card do Jira. É o último passo antes da PR. A etapa só existe para a empresa que tem um **arquivo de testes**; sem ele, nada muda no fluxo.

| Passo | O que acontece |
| ----- | -------------- |
| Cenários | O `tasks.md` ganha `## Acceptance Scenarios`: uma linha por cenário (`CT-NN`, requisito, tarefa, tipo `api` / `ui` / `manual`, resultado esperado). O gate do Tasks exige a seção quando a etapa se aplica |
| Execução | `run_acceptance.py prepare` → `up` (o projeto e os seus `depends_on`, cada um com o seu `env_file`) → o agente `acceptance-tester` executa os cenários e grava as evidências → `report` → `down` (para só o que a execução subiu) |
| Resultado | `PASS` só quando todo cenário automatizado passou **com arquivo de evidência**. Cenário que falha volta para o mecanismo de correção da Validation, no máximo 3 rodadas |
| Gate | O `push_feature.py` encadeia o `validate_acceptance.py`: os cenários passaram **no commit que vai ser publicado**. Publicar sem eles é só decisão de uma pessoa (`--waive "<motivo>"`), registrada e citada na PR |
| Jira | Um comentário no card, atualizado a cada rodada, com o relatório HTML anexado. O `jarvis-dev` pergunta antes; o `jarvis-sdlc` publica |
| PR | O texto da PR diz o que rodou e os totais, ou por que os testes não rodaram |

As evidências ficam junto da entrega: `<artefatos>/Resume/<ID_Task>/acceptance_vN/` (`plan.json`, `results.json`, `report.html`, `evidence/`, `logs/`).

**Configuração: um arquivo de testes por empresa.** O arquivo de uso leva só o caminho; o arquivo em si tem listas - ambientes, projetos (como cada um sobe, para e avisa que está pronto, e de quais projetos depende), contas, massa de dados e regras:

```json
"companies": [
  { "id": "acme", ...,
    "tests": { "enabled": true, "file": "tests/acme.tests.json" } }
]
```

`python setups/setup.py --enable tests --company acme` cria o arquivo a partir de [setups/tests.example.json](setups/tests.example.json) e liga a etapa; `python scripts/jarvis_company.py tests acme --check` valida o arquivo nesta máquina.

- **Segredo nunca entra no arquivo.** Ele leva o *nome* de uma variável (`user_env`, `password_env`, `key_env`); o valor é lido de `JARVIS_TEST_<EMPRESA>_<NOME>` no ambiente (um secret do GitHub no runner). Segredo literal reprova a validação, e o relatório mascara qualquer valor que vaze.
- **`.env.test` dedicado por projeto.** Cada projeto sobe com o `env_file` do seu ambiente; apontar para o `.env` padrão gera um aviso. O Jarvis passa o caminho e nunca lê o conteúdo.
- **Nunca contra produção.** Ambiente marcado como `protected` bloqueia a etapa. Nesta versão os projetos rodam na máquina (`target: local`) e os cenários são escritos para a execução (`suite: generated`).
- **Dados pessoais.** A evidência só é anexada ao card quando `personal_data.env_has_real` é `false` ou `tracker_allows` é `true`; senão vai só o texto do resumo.

Procedimento completo: [acceptance.md](skills/jarvis-dev/references/acceptance.md).

## Etapa Entrega (Resume)

Última etapa do `jarvis-dev`, obrigatória (gatilho `delivery`; aliases `entrega`, `pr`, `summary` e `resumo`; `resume`/`retomar` é retomar o trabalho). Começa depois que a etapa Validation é aprovada (`validate_validation.py` = 0), os testes de aceitação passam (para a empresa que os tem) e os commits da feature são publicados - `push_feature.py` faz o `git push` para a branch de mesmo nome no remoto, sem perguntar; nunca com `--force`, e para e pergunta em branch protegida (`main`, `master`, `develop`, `release/*`...) ou quando o push é rejeitado. A etapa abre com **a pergunta de seleção** dos documentos a gerar, em `Resume/<ID_Task>/`: `Todos`, só o `pull-request.md`, só o `decisions.md` ou `Nenhum`, que encerra o fluxo sem documento (no modo automático, gera os dois). Uma chamada do `delivery_prepare.py` roda o gate de entrada e grava o `delivery-package.md` (caminhos de escrita, intervalo de commits, superfície do git, impacto pelo grafo de código), que os redatores leem - o orquestrador não lê nem cola esse conteúdo. Os documentos são autocontidos - nenhum cita spec, ADRs, relatórios ou IDs do fluxo, que ficam só na máquina de quem rodou; a informação é copiada para o documento:

| Arquivo | Agente | Conteúdo |
| ------- | ------ | -------- |
| `pull-request.md` | `pull-request-writer` | Título em Conventional Commits, What / Why, detalhes de negócio e técnicos, arquivos alterados (conferidos com o `git diff` do intervalo), testes, riscos, rollback e breaking changes. Autocontido: não cita documentos, ferramentas nem IDs do fluxo (spec, Verifier, sensor, validadores), que ficam só na máquina de quem rodou - a regra vai escrita por extenso. Sem as seções "Como revisar" e "Checklist" |
| `decisions.md` | `decisions-writer` (do `decisions_log.py`) | Decisões: em tabela - contexto, pergunta, opções, recomendação e decisão tomada -, as decisões tomadas por falta de informação na história do Jira (inclusive as premissas assumidas) e todas as perguntas feitas durante o fluxo |

O gate `python scripts/validate_resume.py <ID_Task> --docs <pr,decisions | pr | decisions | none>` confere só os documentos selecionados e encadeia o gate da Validation (que encadeia o de conclusão); documento com referência a um artefato do fluxo reprova, e o `decisions.md` precisa trazer todas as perguntas registradas durante o fluxo (`decisions_log.py`, chamado a cada pergunta respondida ou premissa assumida). Para gerar de novo (ex.: depois de ajustes na PR): `/jarvis-dev delivery <ID_Task>`. A etapa não abre a PR; isso só com pedido explícito. O único push do fluxo é o do fechamento da Validation.

## Agentes personalizados por empresa

Além dos agentes do próprio fluxo, cada empresa pode rodar **um agente seu no fim de três etapas** - Execute, Validation e Entrega -, no fluxo completo e no compacto. O caminho do arquivo do agente (`.md`) vai no bloco da empresa do arquivo de configuração (absoluto, relativo à pasta do arquivo ou começando com `~`; `null` = nenhum):

```json
"companies": [
  { "id": "acme", ...,
    "custom_agents": { "execute": "agents/acme-padroes.md", "validation": "~/agents/acme-seguranca.md", "delivery": null } }
]
```

O agente roda uma vez, depois que o gate de saída da etapa fica verde (Execute: depois do PASS do Verifier; Validation: antes do push; Entrega: depois do `validate_resume.py`), como subagente que não altera o código nem faz commit, e grava o relatório em `Plan/<ID_Task>/custom/<etapa>-<agente>_vN.md`. Termina com `PASS`, `WARN` ou `FAIL`: o resultado entra no resumo da etapa, e um `FAIL` entra na pergunta de avanço (corrigir · seguir assim mesmo · ajustar) - não é gate. Arquivo configurado que não existe só gera aviso. Cada execução fica registrada nas estatísticas (`custom_agents` no `statistics.json`, seção "Agentes personalizados" do `statistics.md` e cartão da etapa no painel), com resultado, duração e tokens. Para conferir: `python scripts/jarvis_company.py custom-agent <id> --stage execute`. Detalhes: [delegation.md › Custom agents of the company](skills/jarvis-dev/references/delegation.md#custom-agents-of-the-company).

**O que um agente personalizado pode conferir.** É o lugar de uma checagem que pertence a um momento do fluxo e que a empresa quer escrita com as próprias palavras:

| Etapa | Ideias |
| --- | --- |
| Execute (o código está escrito e verificado) | Padrões de código da empresa (nomes, camadas, tratamento de erro) · regras de arquitetura ("o módulo A nunca chama o módulo B") · migrations de banco (reversíveis, sem lock longo) · observabilidade do que é novo (logs, métricas, traces) · comportamento novo atrás de feature flag |
| Validation (a feature inteira, antes do push) | Revisão de segurança (autenticação e autorização das rotas novas, validação de entrada, segredos) · privacidade e LGPD (dado pessoal em campos novos e em logs) · compatibilidade da API para os consumidores · performance (consultas N+1, índice faltando, paginação) · acessibilidade das telas alteradas · licença das dependências novas |
| Entrega (os documentos) | Texto da PR no modelo da empresa (risco, rollback, evidências) · documento de QA com os cenários que o time de QA exige · checklist de deploy (migrations, variáveis, flags) · nota de release rascunhada |

<details>
<summary><b>Exemplo de arquivo de agente personalizado</b> (revisão de segurança na Validation)</summary>

```markdown
---
name: acme-security-review
description: Security review of Acme at the end of the Validation stage.
---

You are the security reviewer of Acme. Judge only what the change touched.

1. Every new or changed route requires an authenticated user and checks the permission of the action.
2. Everything that comes from outside is validated before use; no SQL or command built by concatenating input.
3. No key, token or password in the code, tests, configuration or artifacts.
4. A new field with personal data is named in the spec and is not written to logs.

FAIL when one of the items is broken; WARN for a point of attention; PASS with nothing to report.
```

O fluxo acrescenta o contexto (feature, intervalo de commits, caminhos dos artefatos, onde gravar o relatório) e o contrato da resposta; o arquivo só precisa dizer **o que conferir e como julgar**. Pode ser escrito em português. Exemplo completo: [documents/examples/custom-agent-example.md](documents/examples/custom-agent-example.md).

</details>

## Guardrails por empresa

Um agente personalizado confere uma etapa. Os **guardrails** são as regras da empresa que valem **no fluxo inteiro** - conformidade, segurança, tratamento de dados, o que nunca fazer. Cada empresa aponta para **um agente de guardrails** (`.md`; mesmas regras de caminho dos agentes personalizados; `null` = nenhum), e ele atua como uma camada sobre todas as etapas do `jarvis-dev` (fluxos completo e compacto) e do `jarvis-sdlc`:

```json
"companies": [
  { "id": "acme", ...,
    "guardrails": "agents/acme-guardrails.md" }
]
```

| Momento | O que acontece |
| --- | --- |
| Início de cada etapa | As regras escritas no arquivo são restrições do trabalho, como a Constitution, e vão no payload dos subagentes que escrevem ou revisam |
| Fim de cada etapa | Com o gate da etapa verde, uma checagem somente leitura compara o que a etapa produziu com as regras e termina com `PASS`, `WARN` ou `FAIL` |

| Resultado | `jarvis-dev` | `jarvis-sdlc` |
| --- | --- | --- |
| `PASS` / `WARN` | Uma linha no resumo da etapa; o fluxo segue | Registrado na etapa; o card segue |
| `FAIL` | Entra na pergunta de avanço (corrigir · seguir assim mesmo · ajustar); o modo automático para e pergunta | O card para em `NEEDS_INPUT` (`guardrail-fail`) com os achados na thread do Slack: resposta começando com "prosseguir" (ou "proceed") aceita o resultado, qualquer outra resposta é a instrução da correção, e a checagem roda de novo |
| Arquivo não encontrado | Aviso no resumo, nunca bloqueio | `MISSING` registrado na etapa, nunca bloqueio |

Um `FAIL` nunca é gate, e a checagem nunca altera código nem artefatos: a correção segue o mecanismo da etapa. Quando o mesmo arquivo também é o agente personalizado de uma etapa, ele roda uma vez ali, como guardrail. Cada checagem fica registrada nas estatísticas (`guardrails` no `statistics.json`, seção "Guardrails" do `statistics.md` e cartão da etapa no painel) e, no `jarvis-sdlc`, no resultado do card, no painel central e na mensagem de fim da thread. Para conferir: `python scripts/jarvis_company.py guardrails <id>`. O `jarvis-docs` e o roteador `/jarvis` não usam. Detalhes: [delegation.md › Guardrails of the company](skills/jarvis-dev/references/delegation.md#guardrails-of-the-company).

**Agente personalizado ou guardrail?**

| | Agente personalizado | Guardrails |
| --- | --- | --- |
| Quantos | Um por etapa, até três | Um arquivo para a empresa |
| Onde atua | Fim do Execute, da Validation ou da Entrega | Todas as etapas, da Constitution à Entrega, e todas as etapas do `jarvis-sdlc` |
| O que é | Uma checagem com procedimento próprio (uma revisão) | Uma lista de regras que precisam valer sempre |
| Orienta o trabalho? | Não: só confere no fim | Sim: as regras são seguidas enquanto a etapa trabalha e depois conferidas |
| Use para | "Revise a segurança desta feature" | "Nunca grave dado pessoal em log" |

**O que colocar nos guardrails.** Regras curtas, cada uma verificável e dizendo o que a quebra. Elas valem também para os documentos: um plano que decide quebrar uma regra reprova no Plan, antes de existir código.

| Tema | Exemplos de regra |
| --- | --- |
| Dados e privacidade | Dado pessoal nunca vai para log · campo pessoal novo é declarado na spec com a finalidade |
| Segurança | Nenhum segredo em código, testes ou artefatos · toda rota nova tem autenticação e checagem de permissão |
| Multi-tenant | Toda consulta em tabela de tenant filtra pelo tenant da requisição |
| Arquitetura | A camada de domínio não importa a infraestrutura · nenhuma dependência nova sem decisão registrada · um serviço nunca lê o banco de outro serviço |
| Banco de dados | Migrations mantêm a versão anterior funcionando · nenhuma mudança destrutiva sem rollback no plano |
| Qualidade | Nenhum teste pulado ou enfraquecido · valores em dinheiro nunca são ponto flutuante |
| Escopo e processo | A mudança fica nos módulos que o card cita · mudanças no módulo de faturamento nomeiam um revisor no plano |

<details>
<summary><b>Exemplo de arquivo de guardrails</b></summary>

```markdown
---
name: acme-guardrails
description: Rules of Acme that hold in every stage of the flow.
---

- **G1. No personal data in logs.** Name, document number, e-mail and phone are never written to a log.
  Broken by: a log call that receives one of these fields or the whole object that carries them.
- **G2. Every query is scoped by tenant.** Broken by: a query on a tenant table without the tenant filter.
- **G3. No new dependency without a decision.** Broken by: a package in the manifest that the plan does not name.
- **G4. Migrations are backward compatible.** Broken by: dropping or renaming a column in the release that stops using it.

A rule that does not apply to what the stage produced is not a finding.
```

Dicas: numere as regras (os achados citam o número), escreva o que quebra cada uma, mantenha o arquivo curto (ele entra no prompt de todas as etapas) e nunca coloque segredo ou dado pessoal nele. Pode ser escrito em português. Exemplo completo: [documents/examples/guardrails-example.md](documents/examples/guardrails-example.md).

</details>

## Diretório da documentação

O `jarvis-docs` também não grava nada dentro do repositório: os documentos ficam no diretório de documentação - `docs.dir` no arquivo de configuração (passo [2/3] do `setup.py`, `--docs-dir`; `JARVIS_DOCS_DIR` tem precedência), por padrão `<pasta do arquivo de configuração>/docs`.

```
<docs.dir>/
└── [<Empresa>/]<Projeto>/
    ├── as-is/
    └── to-be/
```

| Caminho | O que fica ali |
| --- | --- |
| `as-is/` | architecture\_v1.md, codebase\_v1.md, ... (um arquivo por pacote, \_vN por execução), assets/ (PNG, openapi.yaml), runs.json, .sources.json (hash de cada arquivo citado: defasagem e sync), publish.json, published/ (Local) |
| `to-be/` | target-architecture\_vN.md, ..., traceability\_vN.md, services/&lt;serviço&gt;/ (service-spec\_vN.md, runbook\_vN.md) |

A publicação é um repositório para os documentos, nunca parte deles: **Local** grava `published/` (últimas versões aprovadas sem o sufixo + `index.md`); **Confluence** cria uma página de tópico sob o caminho base que você informar (URL de página, chave do espaço ou `ESPAÇO/Título/Sub`) com uma subpágina por pacote e os diagramas como anexos, de forma idempotente (republicar atualiza as mesmas páginas), pelo MCP da Atlassian da sua ferramenta quando ele alcança o site **da empresa escolhida**, ou com o e-mail e o token Atlassian dessa empresa caso contrário. Cópia extra opcional no repositório documentado, nunca commitada: `docs.repo_copy.enabled: true` (`path`, padrão `docs`; `setup.py --docs-repo-copy on`). Referência da API do Confluence: [documents/pt-BR/confluence-api.md](documents/pt-BR/confluence-api.md).

## jarvis-sdlc (fluxo sem ninguém no teclado)

O `jarvis-sdlc` leva um card - um card do Jira ou, para a empresa que planeja no GitHub, uma issue - do planejamento ao pull request sem uma pessoa no teclado. As pessoas ficam onde importam: respondem às perguntas do planejamento - numa thread do Slack ou, sem Slack, nos comentários do card -, um aprovador nomeado dá o OK e uma pessoa revisa e faz o merge do pull request. Tudo fica desligado até o bloco `sdlc` de uma empresa ser configurado, e o `jarvis-dev` e o `jarvis-docs` se comportam exatamente como antes.

<p align="center">
  <img src="documents/assets/sdlc-card-flow.pt-BR.png" alt="jarvis-sdlc: um card do planejamento ao pull request" width="760">
  <br><sub><em>jarvis-sdlc: um card do planejamento ao pull request</em></sub>
</p>

**Como é construído**

| Peça | O que faz |
| --- | --- |
| Orquestrador (`scripts/sdlc_run.py`) | Quem conduz o fluxo é uma máquina de estados em Python, não a LLM. Ela chama a ferramenta de LLM uma vez por etapa, em sessão nova, roda entre as etapas os mesmos gates determinísticos do `jarvis-dev` e guarda o estado em arquivos |
| Adaptador de ferramenta (`scripts/agent_driver.py`) | Roda Claude Code (referência), Codex, GitHub Copilot CLI ou Google Antigravity CLI (`agy`) sob um mesmo contrato. O que falta numa ferramenta roda por um caminho neutro e aparece como `reduced` no resultado |
| Provedores e credenciais (`scripts/agent_pool.py`) | Uma assinatura e uma chave de API por provedor (Claude, Codex, Gemini, DeepSeek...). As assinaturas são usadas pela prioridade da `agents.order`; só quando todas estão no limite, as chaves de API na mesma ordem. Contas do mesmo provedor nunca são trocadas |
| Aprovação (`scripts/card_ready.py`, `scripts/approval.py`) | O desenvolvimento só começa com o OK de uma pessoa listada em `sdlc.approvers`, gravado nos checkpoints como `sdlc (OK by <aprovador>, <link>)` |
| Integrações | Jira (`jira_client.py`: ler, comentar, mover) ou, para uma empresa que planeja no GitHub, a issue (`github_issues_client.py`: ler, comentar, labels, fechar - [documents/pt-BR/github-issues.md](documents/pt-BR/github-issues.md)), GitHub (`open_pr.py`: branch - uma worktree por card - e pull request, aberto como rascunho e marcado como pronto quando o CI do commit publicado fica verde - `ci_status.py` -, nunca merge), Slack, quando a empresa tem (`slack_notify.py`: mensagem de início e de fim de toda execução, na thread do card; sem ele o `card_notify.py` escreve cada parada como um comentário no card), artefatos levados de um runner a outro num repositório git (`artifacts_sync.py`) |
| Intake (`scripts/sdlc_intake.py`, `sdlc_run.py intake`) | Coleta os cards no Jira - só os que estão no quadro, com o responsável e na coluna de uma regra da empresa (`sdlc.intake.rules`) - e põe para andar de novo os que pararam, pelos comentários que as pessoas escrevem neles (`@jarvis <resposta>`, `@jarvis ok` de um aprovador, `@jarvis retomar` (ou `@jarvis resume`)) ou por um aprovador movendo o card. Um comando para todas as empresas (`intake --all`), rodado num agendamento: `setups/windows/schedule-intake.ps1` ou o workflow `jarvis-sdlc-intake`. O Jira nunca chama a máquina |
| Runner (`setups/github/`) | Cinco workflows do GitHub Actions: o fluxo, o intake agendado, a retomada dos cards que pararam no limite de uso, o encerramento depois da publicação e a reserva dos futuros testes automatizados |
| Ponte do Slack (`setups/slack/`, opcional) | Transforma menções ao bot em `plan`, `answer` e `approve`; só aceita o OK dos ids de usuário do Slack listados como aprovadores |
| Painel central (`setups/dashboard/`, opcional) | Uma página com todos os cards e a etapa de cada um, alimentada pelo que as execuções enviam; `dashboard.public_url` é o endereço dos links quando a página é acessada por um túnel |

**O que o fluxo garante**

- Uma dúvida durante o planejamento vira pergunta para as pessoas; depois da aprovação, uma decisão de produto nunca é presumida - o card para e pergunta.
- Gate vermelho nunca é pulado: a etapa roda de novo com a saída do gate, até `sdlc.attempts`, e depois o card falha.
- Um achado Alto da revisão nunca é descartado; a revisão por agentes roda até `sdlc.review.max_rounds` rodadas de correção e, com `sdlc.review.independent_tool`, num provedor que não escreveu código do card.
- Um card nunca para em silêncio: com o Slack, toda execução publica mensagem de início e de fim; sem ele, cada parada que precisa de uma pessoa é um comentário no card dizendo como pô-lo para andar de novo.
- Um card só é coletado do Jira quando atende aos três critérios de uma regra (quadro, responsável, coluna), e um OK escrito no card só conta quando vem da conta da Atlassian de um aprovador.
- O fluxo abre o pull request e nunca faz o merge. Credenciais nunca são compartilhadas entre empresas.

**Comandos**

```bash
python scripts/sdlc_run.py plan    ABC-123 --company acme   # planejamento, até uma pergunta ou a aprovação
python scripts/sdlc_run.py answer  ABC-123 --company acme --text "..." --by "Maria"
python scripts/sdlc_run.py approve ABC-123 --company acme --approver "Maria Silva" --reference <link do OK>
python scripts/sdlc_run.py run     ABC-123 --company acme   # desenvolvimento, até o pull request
python scripts/sdlc_run.py resume  ABC-123 --company acme   # continua o segmento que parou
python scripts/sdlc_run.py review  ABC-123 --company acme   # rodadas de revisão por agentes
python scripts/sdlc_run.py close   ABC-123 --company acme   # depois do deploy: card para o status final
python scripts/sdlc_run.py status  ABC-123 --company acme
python scripts/sdlc_run.py intake  --all                     # todas as empresas: coleta os cards, lê as respostas neles
```

Num runner os mesmos comandos são iniciados pelos workflows; no Slack, mencionando o bot; no card, por um comentário que o intake lê. A última linha da saída é `status=<DONE|NEEDS_INPUT|AWAITING_APPROVAL|FAILED> key=<CHAVE> ...` (códigos de saída 0, 10, 11, 1; 12 quando não há credencial disponível).

**Documentação**

| Para | Leia |
| --- | --- |
| Entender o fluxo, as ferramentas, os blocos de configuração, os comandos e os limites | [documents/pt-BR/sdlc.md](documents/pt-BR/sdlc.md) |
| Configurar para uma empresa, passo a passo: Jira, o intake, GitHub e (opcional) Slack | [documents/pt-BR/sdlc-setup.md](documents/pt-BR/sdlc-setup.md) |
| Workflows, variáveis e segredos do repositório de código | [setups/github/README.pt-BR.md](setups/github/README.pt-BR.md) |
| App e ponte do Slack | [setups/slack/README.pt-BR.md](setups/slack/README.pt-BR.md) |
| Painel central | [setups/dashboard/README.pt-BR.md](setups/dashboard/README.pt-BR.md) |

**Estado na versão 2.13.** Os scripts são cobertos pelos testes automatizados, com LLM, Slack, GitHub, Jira e GitHub Issues falsos. Ainda não exercitado: um card de ponta a ponta com LLM real, os workflows num runner real, os serviços reais, a etapa de testes de aceitação com modelo real, o servidor ai-memory e os adaptadores do Codex, do Copilot e do Antigravity (escritos pela documentação de cada ferramenta).

## Jira

O Jira é configurado **por empresa** (bloco `companies` do arquivo de configuração; passo [3/3] do `setup.py`; crie um token por empresa em <https://id.atlassian.com/manage-profile/security/api-tokens>). A skill pergunta a empresa no primeiro passo e repassa o id aos agentes `jira-history` (etapa Constitution do `jarvis-dev`) e `jira-story`, que acessam o Jira pelo MCP da Atlassian da sua ferramenta sempre que a sessão tem um autenticado e que alcança o site daquela empresa, e pela API REST com o e-mail + API token daquela empresa caso contrário. O MCP é adicionado e autenticado na ferramenta (VS Code, Claude Code, GitHub Copilot, Codex), nunca no Jarvis; o token é a alternativa e o que o `jarvis-sdlc` desassistido usa. O cliente `setups/jira/jira.ps1 -Company <id>` (`config`, `get`, `comments`, `search`, `comment`, `transition`, `create`, `update`) é o que os agentes usam na API. A verificação: [documents/pt-BR/atlassian-access.md](documents/pt-BR/atlassian-access.md); a referência da API: [documents/pt-BR/jira-api.md](documents/pt-BR/jira-api.md).

Uma empresa pode planejar no **GitHub Issues** em vez do Jira (`companies[].tracker = "github"`, `companies[].github` com o repositório e o token; `python setups/setup.py --company <id> --tracker github`). Os cards dela são as issues do repositório dela, com a chave `GH-<número>` (`#123`, `owner/repo#123` e a URL da issue citam o mesmo card); o `jarvis-dev` as lê pelo MCP do GitHub da ferramenta, pelo `gh` CLI ou pela API REST com o token da empresa, e o `jarvis-sdlc` as move com labels e as fecha no fim. Nada muda para uma empresa sem `tracker`. Veja [documents/pt-BR/github-issues.md](documents/pt-BR/github-issues.md).

## Versão

A versão fica no arquivo [`VERSION`](VERSION) (fonte única) e aparece no `metadata.version` de cada SKILL.md, no `.claude-plugin/plugin.json` (no formato `MAJOR.MINOR.PATCH`), no topo do painel e no `statistics.md` de cada execução. `/jarvis version` (ou `/jarvis-dev version`; alias `versao`; "qual a versão do jarvis") responde `Jarvis IA <versão>`.

| Comando | O que faz |
| --- | --- |
| `python setups/bump_version.py` | Mostra a versão e confere se todos os lugares batem |
| `python setups/bump_version.py 1.6` | Grava a 1.6 em VERSION, plugin.json, SKILL.md e nos READMEs e abre a seção nos dois CHANGELOGs |
| `python setups/bump_version.py --check` | CI: exit 1 se algum lugar divergir |
| `python setups/bump_version.py 1.6 --skip-evals "<motivo>"` | Grava a versão mesmo com um caso de eval de regressão sem passagem válida (sem a flag, recusa com exit 3; [documents/pt-BR/evals.md](documents/pt-BR/evals.md)) |
| `python setups/setup.py --non-interactive` | Reinstale depois de mudar a versão |

## Integrações opcionais

Nenhuma é necessária: todas nascem desligadas e, sem elas, o fluxo é exatamente o mesmo.

### JEV (TypeSafe)

O JEV é o modelo de decisão da TypeSafe ("System One"): não gera texto; recebe o texto de um artefato e perguntas tipadas e devolve uma opção, um nível ou uma probabilidade com confiança calibrada, em ~100 ms, cobrando só tokens de entrada (US$ 0,042 por milhão). Ele é configurado **por empresa** (bloco `jev` dentro de cada entrada de `companies`, chave em `api_key` ou na variável `TYPESAFE_API_KEY_<ID>`) e, **à parte**, para o roteador `/jarvis` (bloco `jev` na raiz do arquivo, chave em `TYPESAFE_API_KEY`), porque o roteador roda antes de existir empresa. Todo bloco nasce desligado: ligar manda texto de spec e card para uma API externa, então é decisão explícita.

<details>
<summary><b>Como habilitar e como o fluxo usa</b></summary>

| Comando | O que faz |
| --- | --- |
| `python setups/setup.py --enable jev --company acme` | Pede a chave sem eco, testa e grava (store\_key: arquivo ou variável) |
| `python setups/setup.py --enable jev --jev-global` | Idem para o roteador /jarvis |
| `python setups/setup.py --company acme --jev-shadow on` | Modo sombra: o JEV responde e registra; a skill decide como hoje (calibração) |
| `python scripts/jev.py status --company acme` | disponível? (exit 3 = não; a skill segue sem ele) |
| `python scripts/jev_decide.py catalog` | Decisões e limiares |

No fluxo, a skill anuncia o estado do JEV junto com a empresa e usa uma regra única para toda decisão: `act` (confiança acima do limiar) = segue a resposta e anuncia em uma linha; `hint` = dica; `defer` = decide como hoje; `shadow` = só registro, com a concordância LLM×JEV medida no painel. O `statistics.md` e o painel mostram tokens, custo estimado e o destino de cada decisão. Mecânica, catálogo, limiares, calibração e privacidade: [skills/jarvis-dev/references/jev.md](skills/jarvis-dev/references/jev.md); setup: [documents/pt-BR/setup.md](documents/pt-BR/setup.md#4b-jev-typesafe---opcional).

</details>

### RTK (economia de tokens)

O [RTK](https://github.com/rtk-ai/rtk) resume a saída dos comandos de shell (git, grep, find, testes, builds) antes de ela entrar no contexto do LLM. O Jarvis o usa quando o bloco `rtk` da raiz do arquivo de configuração está ligado **e** o `rtk` está no PATH:

<details>
<summary><b>Como habilitar e como o fluxo usa</b></summary>

```json
"rtk": { "enabled": true, "exclude": ["git diff", "git show"] }
```

- **Só nas skills e nos agentes do Jarvis:** o hook do RTK fica no frontmatter da `jarvis` e da `jarvis-dev` e, colocado pelo instalador, no frontmatter de cada agente (`rtk_bridge.py hook` → `rtk hook claude`); o `settings.json` do Claude Code não é tocado e o `rtk init -g` não é necessário. O `setup.py --enable rtk` desliga o aviso "No hook installed" do RTK (`suppress_hook_warning` no config.toml do RTK).
- **Sub-agentes** recebem o RTK pelo hook do próprio agente. Na instalação como plugin (o Claude Code ignora hooks de agentes de plugin) ou no Copilot, recebem no prompt a instrução de prefixar com `rtk` os comandos de saída longa ([delegation.md › RTK](skills/jarvis-dev/references/delegation.md#rtk-in-the-subagents-payload)); o `rtk_bridge.py status` diz qual vale (`agents: hook` / `agents: payload line`).
- **Nunca pelo RTK:** `rtk.exclude` (padrão `git diff` e `git show` - os revisores leem o diff inteiro) e os scripts da skill.
- **Não no modo automático:** `rtk.skip_permission_modes` (null = `["auto"]`) - o modo automático do Claude Code recusa avaliar um comando alterado por hook; nesses modos o hook deixa o comando como está.
- **Economia no painel:** seção **RTK · economia de tokens** por execução (diferença entre duas leituras de `rtk gain -p`, no início e no fim), no `statistics.md` e no resumo geral (com o custo evitado estimado).

| Comando | O que faz |
| --- | --- |
| `python setups/setup.py --enable rtk` | Liga (confere se o rtk existe) / --disable rtk / --remove rtk |
| `python scripts/rtk_bridge.py status` | RTK active (0.49.0) - agents: hook / disabled / not installed  (ativo / desabilitado / não instalado) |
| `python scripts/rtk_bridge.py gain` | Totais do projeto atual (JSON) |

`JARVIS_RTK=0` desliga na hora, sem mexer no arquivo.

</details>

## Testes do próprio Jarvis

| Comando | O que faz |
| --- | --- |
| `python scripts/tests/test_validators.py` | Gates determinísticos + empresas |
| `python scripts/tests/test_run_gate.py` | Gate de testes (run\_gate.py) |
| `python scripts/tests/test_tests_inventory.py` | Nomes de teste contra a base do branch (tests\_inventory.py) |
| `python scripts/tests/test_stats.py` | Estatísticas e painel |
| `python scripts/tests/test_lean_delivery.py` | Entrega em uma chamada, redator de decisões, consumo depois do fluxo, tamanho do contexto |
| `python scripts/tests/test_jev.py` | JEV: cliente, catálogo e integrações (API falsa local, sem rede) |
| `python -m unittest discover -s scripts/tests -p "test_*acceptance*.py"` | Testes de aceitação: arquivo de testes, cenários, execução, publicação e a etapa no jarvis-sdlc |
| `python scripts/tests/test_github_issues.py` | GitHub Issues como origem dos cards (API falsa, sem rede) |
| `python scripts/tests/test_rtk.py` | RTK (bridge, hook, economia por execução) e versão |
| `python -m unittest discover -s scripts/tests -p "test_sdlc*.py"` | jarvis-sdlc (LLM, Slack, GitHub e Jira falsos) |
| `python -m unittest discover -s scripts/tests -p "test_*memory*.py"` | Features paralelas do mesmo projeto (locks, merge drivers, worktrees), o diário do card e o servidor ai-memory (Docker e servidor falsos) |
| `python setups/bump_version.py --check` | Versão igual em VERSION, plugin.json, SKILL.md, READMEs e CHANGELOGs |
| `python setups/gen_agents_doc.py --check` | Índice de agents.md em dia |
| `python setups/gen_docs_toc.py --check` | Índices da documentação em dia |
| `python scripts/tests/test_evals.py` | Runner dos evals (LLM falsa): casos, avaliadores, ledger, gate de versão, candidatos |
| `python scripts/evals_run.py check` | Casos de eval bem formados (não chama modelo) |
| `python -m unittest discover -s scripts/tests -p "test_*.py"` | Todos os testes, como a CI roda |
| `python scripts/evals_run.py run --stale` | Roda, contra a ferramenta real, os casos de eval que uma mudança de prompt alcançou ([documents/pt-BR/evals.md](documents/pt-BR/evals.md)) |

## Autor

Criado e mantido por **Andrew Souza** ([LinkedIn](https://www.linkedin.com/in/andrewwcs)): Tech Lead e Engenheiro de Software Sênior, com mais de 15 anos construindo sistemas SaaS e corporativos em .NET e C# e mestrado em Inteligência Artificial. Constrói fluxos de agentes de IA com LLMs e Claude Code para times de desenvolvimento, em torno do desenvolvimento orientado a especificação.

E sim, o nome é uma homenagem ao J.A.R.V.I.S., o assistente de IA do Homem de Ferro nos filmes da Marvel. O projeto nasceu da vontade de um fã de ter o próprio Jarvis ajudando no dia a dia do desenvolvimento. É um projeto de fã, independente e sem nenhum vínculo oficial com a Marvel.

Todas as skills do Jarvis IA se apoiam em quatro bases: estudos do mestrado em Inteligência Artificial, casos de uso reais em times de desenvolvimento, o método de Spec-Driven Development (SDD) do [specdriven.ai](https://specdriven.ai/), que dá forma ao fluxo do `jarvis-dev`, e o [The AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook).

Distribuído sob a [licença MIT](LICENSE).
