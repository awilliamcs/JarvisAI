# Como contribuir

<p align="center"><a href="README.pt-BR.md">← README</a> · <a href="CONTRIBUTING.md">English</a> · <b>Português</b></p>

Obrigado pelo interesse no Jarvis IA. Este guia cobre o que você precisa para propor uma mudança.

**Índice**

<!-- toc -->

- [Antes de começar](#antes-de-começar)
- [Ambiente](#ambiente)
- [Verificações antes do pull request](#verificações-antes-do-pull-request)
- [Testes do próprio Jarvis](#testes-do-próprio-jarvis)
- [Convenções](#convenções)
- [Agente novo ou alterado](#agente-novo-ou-alterado)
- [Skill nova ou alterada](#skill-nova-ou-alterada)
- [Versão](#versão)
- [Estrutura do repositório](#estrutura-do-repositório)

<!-- /toc -->

## Antes de começar

- Para um bug ou uma ideia, abra uma issue descrevendo o cenário, o que você esperava e o que aconteceu.
- Para uma mudança grande (etapa nova do fluxo, agente novo, mudança de formato de artefato), combine na issue antes de escrever o código.
- Falha de segurança não vai em issue pública: veja [SECURITY.pt-BR.md](SECURITY.pt-BR.md).

## Ambiente

- Python 3 (só biblioteca padrão; nenhuma dependência para instalar).
- Git.
- PowerShell 7 (`pwsh`) para o cliente do Jira (`setups/jira/jira.ps1`) e para `setups/jarvis/set-artifacts-dir.ps1`.

Nunca versione o arquivo de configuração de uso (`jarvis.config.json`): ele guarda tokens. O modelo, sem credenciais, é o `setups/jarvis.config.example.json`.

## Verificações antes do pull request

```bash
python setups/bump_version.py --check        # versão igual em VERSION, plugin.json, SKILL.md, READMEs e CHANGELOGs
python setups/gen_agents_doc.py --check      # catálogo de agentes em dia
python setups/gen_docs_toc.py --check        # índices da documentação em dia
python scripts/evals_run.py check            # casos de eval bem formados (não chama modelo)
cd scripts
python -m unittest discover -s tests -p "test_*.py"
```

A suíte leva alguns minutos. O CI roda as mesmas quatro verificações.

Uma mudança em um prompt - uma `SKILL.md`, uma referência de etapa, um agente - não é coberta pela suíte: ali são testados os scripts; os prompts são medidos pelos [evals](documents/pt-BR/evals.md). Depois de uma mudança dessas, `python scripts/evals_run.py list` mostra os casos que ela deixou `STALE`, e `python scripts/evals_run.py run --stale` os roda contra a ferramenta real (custa o que a ferramenta custa; nada disso roda no CI).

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

## Convenções

- **Commits:** [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`).
- **Idioma:** skills e agentes em inglês; tudo o que é gerado (artefatos e comentários no Jira) segue o idioma da empresa (`language`, inglês por padrão); README e documentação em inglês, com a versão em português (pt-BR, com acentos) em `*.pt-BR.md` na raiz e em `documents/pt-BR/` (atualize as duas versões); scripts (mensagens, ajuda, comentários e docstrings) em inglês. Rótulo novo de artefato entra com o par português/inglês em `scripts/labels/` e nos dois modelos (`*-template.md` e `*-template.pt-BR.md`).
- **Scripts:** só biblioteca padrão do Python. Todo gate novo vem com teste em `scripts/tests/`.
- **Comentários:** explicam o porquê, não o que o código faz. Sem data, sem nome de pessoa, de empresa ou de card.
- **Exemplos:** dados fictícios (`NN-1234`, `meu-servico`, `voce@empresa.com`). Nada de nome de empresa real, caminho pessoal, token ou hostname interno.

## Agente novo ou alterado

1. Crie ou edite `agents/<categoria>/<nome>.md`, com o frontmatter na ordem `name`, `description`, `model`, `color`, `tools`.
2. Na `description`, diga o que o agente faz, quando usar e quando não usar.
3. Rode `python setups/gen_agents_doc.py` para regenerar `documents/agents.md`, `documents/agents-index.md` e o catálogo do roteador.

## Skill nova ou alterada

1. A skill fica em `skills/<nome>/SKILL.md`, com `metadata.version` no frontmatter e a linha `**Version:**` no corpo, iguais ao arquivo `VERSION`.
2. Os instaladores encontram a pasta sozinhos; acrescente a skill à tabela do [README](README.md) (e do [README.pt-BR.md](README.pt-BR.md)).

## Versão

A fonte única é o arquivo `VERSION`. Uma versão nova é recusada enquanto um eval de regressão não tiver um passe válido (`python scripts/evals_run.py gate`); `--skip-evals "<motivo>"` grava mesmo assim, e o motivo vai para o CHANGELOG. Para subir: `python setups/bump_version.py <nova>`, e descreva a mudança na seção aberta no [CHANGELOG](CHANGELOG.md) (o script a abre também no [CHANGELOG.pt-BR.md](CHANGELOG.pt-BR.md)).

A versão fica no arquivo [`VERSION`](VERSION) (fonte única) e aparece no `metadata.version` de cada SKILL.md, no `.claude-plugin/plugin.json` (no formato `MAJOR.MINOR.PATCH`), no topo do painel e no `statistics.md` de cada execução. `/jarvis version` (ou `/jarvis-dev version`; alias `versao`; "qual a versão do jarvis") responde `Jarvis IA <versão>`.

| Comando | O que faz |
| --- | --- |
| `python setups/bump_version.py` | Mostra a versão e confere se todos os lugares batem |
| `python setups/bump_version.py 1.6` | Grava a 1.6 em VERSION, plugin.json, SKILL.md e nos READMEs e abre a seção nos dois CHANGELOGs |
| `python setups/bump_version.py --check` | CI: exit 1 se algum lugar divergir |
| `python setups/bump_version.py 1.6 --skip-evals "<motivo>"` | Grava a versão mesmo com um caso de eval de regressão sem passagem válida (sem a flag, recusa com exit 3; [documents/pt-BR/evals.md](documents/pt-BR/evals.md)) |
| `python setups/setup.py --non-interactive` | Reinstale depois de mudar a versão |

## Estrutura do repositório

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
| `documents/jarvis-dev.md` | O jarvis-dev em detalhe: linhas de prompt, diretório dos artefatos, qualidade, Validation, testes de aceitação, Entrega, agentes personalizados e guardrails (português: documents/pt-BR/jarvis-dev.md) |
| `documents/jarvis-docs.md` | O jarvis-docs em detalhe: linhas de prompt, pacotes, diretório da documentação, publicação (português: documents/pt-BR/jarvis-docs.md) |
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
