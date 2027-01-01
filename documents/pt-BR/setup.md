# Setup inicial e rotinas do Jarvis IA

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <a href="../setup.md">English</a> · <b>Português</b></p>

**Na Wiki** (em inglês). O que significa cada configuração do arquivo e quem a usa: [Data](https://github.com/awilliamcs/JarvisAI/wiki/Data); como as partes instaladas aqui se encaixam: [Architecture](https://github.com/awilliamcs/JarvisAI/wiki/Architecture).

Guia do que precisa ser feito, uma vez por máquina, para usar as skills `jarvis` e `jarvis-dev`, e referência dos scripts de setup e das rotinas que a skill executa sozinha.

**Índice**

<!-- toc -->

- [Setup unificado (recomendado)](#setup-unificado-recomendado)
- [Resumo dos passos (o que o setup unificado cobre)](#resumo-dos-passos-o-que-o-setup-unificado-cobre)
- [1. Pré-requisitos](#1-pré-requisitos)
- [2. Instalar skills e agentes](#2-instalar-skills-e-agentes)
- [3. Diretório dos artefatos](#3-diretório-dos-artefatos)
- [4. Empresas e credenciais do Jira - opcional](#4-empresas-e-credenciais-do-jira---opcional)
- [4b. JEV (TypeSafe) - opcional](#4b-jev-typesafe---opcional)
- [4c. RTK - opcional](#4c-rtk---opcional)
- [4d. Agentes personalizados por empresa - opcional](#4d-agentes-personalizados-por-empresa---opcional)
- [4e. Guardrails por empresa - opcional](#4e-guardrails-por-empresa---opcional)
- [4f. Testes de aceitação por empresa - opcional](#4f-testes-de-aceitação-por-empresa---opcional)
- [4g. Worktrees e CI antes do pull request - opcional](#4g-worktrees-e-ci-antes-do-pull-request---opcional)
- [4h. Pull request por empresa - opcional](#4h-pull-request-por-empresa---opcional)
- [5. Reiniciar terminal e editor](#5-reiniciar-terminal-e-editor)
- [6. Conferir o setup](#6-conferir-o-setup)
- [7. Hook de commit (opcional)](#7-hook-de-commit-opcional)
- [Rotinas automáticas do `jarvis-dev`](#rotinas-automáticas-do-jarvis-dev)
- [Problemas comuns](#problemas-comuns)

<!-- /toc -->

## Setup unificado (recomendado)

Um único comando cuida de tudo - instalação, diretório de artefatos e Jira - orientado por um arquivo de configuração:

```bash
python setups/setup.py
```

**Arquivo de uso.** Há um arquivo de configuração só, fora do repositório, e é nele que você ajusta os parâmetros: as skills o leem a cada execução, então **editar um valor já vale**, sem rodar o setup nem reiniciar o editor.

- Onde fica: `<install.project_dir>/jarvis.config.json` (ex.: `C:\Users\voce\source\IA\jarvis.config.json`), ao lado da pasta do plugin, que cada instalação move para `.backup` e monta de novo (o arquivo não é tocado); sem `install.project_dir`, `~/.jarvis/config.json`; `--config <caminho>` manda em qualquer caso. A variável `JARVIS_CONFIG` aponta para ele.
- Primeira execução: o setup cria o arquivo a partir da primeira semente que existir - `JARVIS_CONFIG` (instalação anterior), `~/.jarvis/config.json` ou o modelo [`setups/jarvis.config.example.json`](../../setups/jarvis.config.example.json) (sem credenciais).
- Instalação anterior: o setup acrescenta as propriedades que a versão nova trouxe (modelo em `setups/config_template.py`), em qualquer nível e em cada empresa, com valor `null`; **nunca altera um valor existente**, mantém as propriedades que não conhece (e as lista no log) e grava antes um backup `<arquivo>.bak-AAAAMMDD-HHMMSS`.
- `null` = não preenchido: o código usa o padrão dele e o setup pergunta, como se a propriedade não existisse. `""` = preenchido como vazio (ex.: `projects_root: ""` = sem agrupamento).
- No repositório, o `setups/jarvis.config.json` fica no `.gitignore`: só o exemplo é versionado.

Continuam pedindo o setup: o bloco `install` (alvo, escopo, `project_dir`), empresa com `store_token: false` (o token vai para variável de ambiente) e o teste de conexão do Jira/JEV (uma edição manual não é testada). Trocar `stats.dir` pede reiniciar o painel aberto.

Como ele decide, para cada ferramenta (instalação, artefatos, Jira):

1. **Existe (preenchido) no arquivo de configuração?** Usa, sem perguntar.
2. **Não existe ou está vazio (`""`)?** Pergunta (o token do Jira é digitado sem eco).
3. **Você não respondeu (Enter vazio)?** A ferramenta é marcada como **desabilitada** no arquivo e não será usada - o setup não pergunta de novo. Reative com `python setups/setup.py --enable <install|artifacts|jira>`. No Jira isso vale **por empresa** (`jira.enabled` dentro de cada uma; não existe bloco `jira` global): `--enable jira --company <id>` reativa uma, `--enable jira` reativa todas.

**Empresas (Jira e artefatos por empresa).** A skill `jarvis-dev` é usada em projetos de empresas diferentes, cada uma com o seu Jira, o seu diretório de artefatos e o idioma dos artefatos. O bloco `companies` do arquivo lista essas empresas: o passo [2/3] pergunta o diretório de artefatos de cada uma (Enter = usa o padrão `artifacts.dir`) e o passo [3/3] completa e testa o Jira de cada uma (Enter vazio desabilita o Jira só daquela empresa; `--enable jira --company <id>` reativa). No primeiro passo de toda sessão a skill mostra essas empresas como opções e pergunta qual usar - o id escolhido define as credenciais do Jira e o diretório dos artefatos.

```json
"artifacts": { "dir": "C:/dev/jarvis-artifacts", "projects_root": "C:/dev/Projetos" },
"language": "pt-BR",
"companies": [
  { "id": "acme",    "name": "Acme",    "language": "pt-BR",
    "artifacts": { "dir": "C:/dev/jarvis-artifacts/Acme",    "projects_root": "C:/dev/Projetos/Acme" },
    "jira": { "base_url": "https://acme.atlassian.net",    "email": "seu.email@acme.com",    "token": "", "store_token": true } },
  { "id": "globex", "name": "Globex", "language": "pt-BR",
    "artifacts": { "dir": "C:/dev/jarvis-artifacts/Globex", "projects_root": "C:/dev/Projetos/Globex" },
    "jira": { "base_url": "https://globex.atlassian.net", "email": "seu.email@globex.com", "token": "", "store_token": true } }
]
```

- `artifacts.dir` da empresa: onde ficam os artefatos dela (`<dir>/<Projeto>`). Vazio ou ausente → usa o `artifacts.dir` da raiz.
- `artifacts.projects_root` da empresa (opcional): raiz dos repositórios dela. Um repositório dentro dela faz a skill **sugerir** essa empresa automaticamente, e subpastas entre a raiz e o repositório viram subgrupo dos artefatos.
- `group` (opcional): subpasta fixa dentro do `dir`, para quem prefere compartilhar um único diretório entre empresas.
- `language` (opcional): idioma dos artefatos da empresa, como código curto (`pt-BR`, `en`, `es`). Ausente → o `language` da raiz do arquivo; sem nenhum → `en` (inglês). É o idioma em que a skill escreve todos os artefatos, inclusive títulos, rótulos e status (em português quando o código começa por `pt`; em inglês nos demais), e os comentários no Jira (salvo pedido de outro idioma no prompt) e o que `validate_constitution.py` e `validate_jira.py` assumem quando não recebem `--language`. O `setup.py` pergunta o idioma por empresa e o padrão global (`--company-language`, `--language`); `jarvis_company.py list`/`resolve` mostram o valor em vigor.

Comandos úteis:

| Comando | O que faz |
| --- | --- |
| `python setups/setup.py --show` | Mostra a configuração (tokens mascarados) |
| `python setups/setup.py --enable jira [--company <id>]` | Reabilita o Jira de todas as empresas (ou de uma) e volta a perguntar |
| `python setups/setup.py --disable jira [--company <id>]` | Desabilita o Jira sem apagar tokens |
| `python setups/setup.py --remove jira [--company <id>]` | Apaga tokens e credenciais do Jira |
| `python setups/setup.py --artifacts-dir D:\jarvis-artifacts --target claude --scope user` | Tudo por flags |
| `python setups/setup.py --company acme --jira-base-url acme --jira-email voce@acme.com` | Uma empresa (cria se não existir); token pedido sem eco |
| `python setups/setup.py --company acme --company-name "Grupo Acme"` | Nome mostrado nas opções |
| `python setups/setup.py --company acme --company-artifacts-dir D:\acme\artefatos --company-projects-root C:\Projetos\Acme` | Artefatos da empresa |
| `python setups/setup.py --company acme --company-language en` | Idioma dos artefatos da empresa (padrao: language da raiz, senao en) |
| `python setups/setup.py --company acme --tracker github --github-repo acme-org/shop` | Os cards da empresa são issues do GitHub em vez de cards do Jira; token pedido sem eco ([github-issues.md](github-issues.md)) |
| `python setups/setup.py --enable jev --company acme` | Liga o JEV (TypeSafe) da empresa e pede a chave (sem eco); testa a API |
| `python setups/setup.py --enable jev --jev-global` | Liga o JEV do roteador /jarvis (bloco `jev` da raiz, separado das empresas) |
| `python setups/setup.py --company acme --jev-model jev-1.13.0 --jev-shadow on` | Fixa a versão e liga o modo sombra (calibração) |
| `python setups/setup.py --disable jev [--company acme \| --jev-global]` | Desliga sem apagar a chave |
| `python setups/setup.py --remove jev [--company acme \| --jev-global]` | Apaga chaves e blocos |
| `python setups/setup.py --enable rtk` | Liga o RTK nas skills (bloco `rtk` da raiz; confere se o `rtk` está no PATH) |
| `python setups/setup.py --disable rtk` | Desliga o RTK sem apagar o bloco |
| `python setups/setup.py --non-interactive` | CI/scripts: nunca pergunta |

- O token de cada empresa fica no arquivo quando o `store_token` dela é `true` (com `null`, o setup pergunta). Com `false`, ele vai apenas para a variável de ambiente do usuário `JIRA_API_TOKEN_<ID>` (ex.: `JIRA_API_TOKEN_ACME`). **Atenção:** o token fica em texto puro - por isso o arquivo de uso fica fora do repositório.
- O setup grava `JARVIS_CONFIG` e os tokens por empresa com `store_token: false`. Os caminhos vêm do arquivo de uso; as variáveis `JARVIS_ARTIFACTS_DIR` e `JARVIS_PROJECTS_ROOT`, quando definidas, valem antes do arquivo, como sobrescrita explícita (`setup.py --show` avisa quando estão definidas).
- **Depois do setup, reinicie o terminal e o editor** (VS Code / Claude Code): variáveis de ambiente só valem para processos abertos depois.

Dois passos também têm script próprio: [`setups/install.py`](#2-instalar-skills-e-agentes) e [`setups/jarvis/set-artifacts-dir.ps1`](#3-diretório-dos-artefatos).

<p align="right"><a href="#top">↑ topo</a></p>

## Resumo dos passos (o que o setup unificado cobre)

| # | Passo | Obrigatório? | Ferramenta |
| - | ----- | ------------ | ---------- |
| 1 | Pré-requisitos | Sim | Python 3 (stdlib), PowerShell 5.1/7+ (só para o cliente do Jira), git |
| 2 | Instalar skills e agentes | Sim (ou use como plugin) | `setup.py` → `install.py` |
| 3 | Diretório dos artefatos (padrão + um por empresa) | Sim, para o `jarvis-dev` | `setup.py` → `artifacts.dir` + `companies[].artifacts.dir` |
| 4 | Empresas e credenciais do Jira | Não (só com card do Jira ou publicação no Confluence, e sem um MCP da Atlassian no site da empresa na ferramenta) | `setup.py` → `companies[]` + `JIRA_API_TOKEN_<ID>` |
| 4b | JEV (TypeSafe), por empresa e para o roteador | Não (decisões assistidas; nunca é gate) | `setup.py --enable jev ...` → `companies[].jev` + `jev` da raiz + `TYPESAFE_API_KEY[_<ID>]` |
| 4c | RTK (economia de tokens na saída dos comandos) | Não (nunca é gate) | `setup.py --enable rtk` → bloco `rtk` da raiz; o `rtk` instalado à parte |
| 4d | Agentes personalizados por empresa (fim do Execute, da Validation e da Entrega) | Não (nunca é gate) | editar `companies[].custom_agents` no arquivo de uso |
| 4e | Guardrails por empresa (regras de todas as etapas do `jarvis-dev` e do `jarvis-sdlc`) | Não (nunca é gate) | editar `companies[].guardrails` no arquivo de uso |
| 4f | Testes de aceitação por empresa (o projeto roda e os cenários da feature são executados antes do push) | Não (sem ele a etapa não existe) | `setup.py --enable tests --company <id>` → `companies[].tests` + o arquivo de testes + `JARVIS_TEST_<ID>_<NOME>` |
| 4g | Worktrees e CI antes do pull request (uma worktree por feature; o CI do commit publicado) | Não (os dois ligados por padrão) | editar `companies[].worktree` e `companies[].ci` no arquivo de uso |
| 4h | Pull request por empresa (conta, donos, branches de destino, o agente de pull request da empresa) | Não (ligado por padrão no GitHub) | editar `companies[].pr` e `companies[].custom_agents.pull_request` no arquivo de uso |
| 5 | Reiniciar terminal e editor | Sim, depois de 3 e 4 | - |
| 6 | Conferir o setup | Recomendado | `setup.py --show` + `jarvis_paths.py` |
| 7 | Hook `commit-msg` | Não | [Hook de commit](#7-hook-de-commit-opcional) |

A skill `jarvis` (roteador) só precisa do passo 2. O `jarvis-dev` precisa dos passos 2, 3 e 5; o passo 4 entra quando a feature vem de um card do Jira.

<p align="right"><a href="#top">↑ topo</a></p>

## 1. Pré-requisitos

| Ferramenta | Para quê | Observação |
| ---------- | -------- | ---------- |
| Python 3 | `setup.py`, `install.py` e os validadores do `jarvis-dev` | Só biblioteca padrão; não há `pip install`. A skill chama `python3` - no Windows, confira se `python3 --version` responde (e não abre a Microsoft Store). |
| PowerShell 5.1 ou 7+ | `jira.ps1` (cliente da API do Jira) e os scripts `.ps1` alternativos | Os exemplos usam `pwsh` (7+). No Windows PowerShell 5.1, troque por `powershell -ExecutionPolicy Bypass -File ...`. |
| git | Detectar o nome do projeto, gates de conclusão/Resume e o `git diff` | Sem git, o nome do projeto vem da pasta atual (ou de `JARVIS_PROJECT`). |
| Claude Code ou GitHub Copilot | Executar as skills | VS Code, Copilot CLI ou qualquer harness no padrão Agent Skills. |

<p align="right"><a href="#top">↑ topo</a></p>

## 2. Instalar skills e agentes

### Recomendado - diretório de instalação (`install.project_dir`)

Com `install.scope = "user"` e `install.project_dir` preenchido no arquivo de configuração, o passo [1/4] do `setup.py` (ou `python setups/plugin_install.py --project-dir <dir> --target claude|copilot|all`) separa o código-fonte da instalação:

1. copia skills, agentes, documentos e `setups/{jira,jarvis}` para `<project_dir>\jarvis` (o plugin) e gera o marketplace local `<project_dir>\.claude-plugin\marketplace.json` (`jarvis-local`);
2. move as cópias antigas do `install.py` em `~/.claude` (só os nomes deste repositório) para `<project_dir>\.backup\<data>\legacy-claude` - nada é apagado;
3. Claude Code (`install.mode`): **`links` (padrão)** cria junções em `~/.claude` - `skills/jarvis`, `skills/jarvis-dev`, `agents/<categoria>`, `documents` e `setups/{jira,jarvis}` - apontando para `<project_dir>\jarvis`, com os nomes puros `/jarvis` e `/jarvis-dev` (e retira o plugin `jarvis@jarvis-local`, se existir); **`plugin`** registra o marketplace local e instala `jarvis@jarvis-local` (os nomes ficam `/jarvis:jarvis`, `/jarvis:jarvis-dev`, porque o Claude Code sempre prefixa skills de plugin).
4. Copilot: `<project_dir>\jarvis-copilot` (skills sem o bloco `hooks:`), junções `~/.copilot/skills/<skill>` para lá e agentes `.agent.md` em `~/.copilot/agents`.

Cada etapa sai no terminal com hora e vai para `<project_dir>\install.log`. Depois de mudar o código-fonte, rode o `setup.py` de novo e abra uma sessão nova. `claude plugin details` mostra `Agents (0)` para agentes em subpastas, mas eles carregam - confira com `/agents` numa sessão nova.

### Opção A - como plugin

Aponte o Claude Code ou o Copilot para este repositório. Os dois reconhecem `.claude-plugin/plugin.json`. No Claude Code, o nome oficial fica `/jarvis:jarvis`; `/jarvis` funciona enquanto nenhuma outra skill tiver esse nome. (No `setup.py`, responda Enter vazio na pergunta de instalação para registrar que você usa o plugin.)

### Opção B - sem plugin (`setups/install.py`, ou o passo [1/3] do `setup.py`)

Copia skills, agentes, documentos e os scripts de runtime para o formato de cada ferramenta.

```bash
python setups/install.py --target claude  --scope project --project /caminho/do/projeto
python setups/install.py --target copilot --scope project --project /caminho/do/projeto
python setups/install.py --target all     --scope user                 # ~/.claude e ~/.copilot
python setups/install.py --target all     --scope user --dry-run       # só mostra o que seria gravado
```

| Parâmetro | Valores | Padrão |
| --------- | ------- | ------ |
| `--target` | `claude`, `copilot`, `codex`, `antigravity`, `all` | obrigatório |
| `--scope` | `project`, `user` | `project` |
| `--project` | raiz do projeto de destino (com `--scope project`) | diretório atual |
| `--dry-run` | lista os arquivos sem gravar | - |

Destinos:

| Destino | Skills | Agentes |
| ------- | ------ | ------- |
| claude / project | `<projeto>/.claude/skills/<skill>/` | `<projeto>/.claude/agents/<categoria>/<agente>.md` |
| claude / user | `~/.claude/skills/<skill>/` | `~/.claude/agents/<categoria>/<agente>.md` |
| copilot / project | `<projeto>/.github/skills/<skill>/` | `<projeto>/.github/agents/<agente>.agent.md` |
| copilot / user | `~/.copilot/skills/<skill>/` | `~/.copilot/agents/<agente>.agent.md` |
| antigravity / project | `<projeto>/.agents/skills/<skill>/` | `<projeto>/.agents/agents/<agente>.md` (+ cópias em `<categoria>/`) |
| antigravity / user | `~/.gemini/config/skills/<skill>/` | `~/.gemini/config/agents/<agente>.md` (+ cópias em `<categoria>/`) |

Em todos os destinos, `documents/*.md` vai para `<base>/documents/` (as traduções em português de `documents/pt-BR/` não são instaladas pelo `install.py`; o plugin copia a pasta inteira) e `setups/jira/` e `setups/jarvis/` vão para `<base>/setups/`, ao lado de `skills/` e `agents/`; os templates dos agentes (`agents/_templates/`) vão para `<base>/agents/_templates/`. Assim os caminhos relativos que as skills e os agentes usam resolvem igual ao repositório.

O que o script faz e não faz:

- No Copilot, os agentes ficam sem subpastas, com extensão `.agent.md`, `tools` convertido para os aliases do Copilot (`execute`, `read`, `search`, `edit`, `web`, `agent`) e sem `model` e `color`. Sem `model`, o agente usa o modelo selecionado no chat.
- Os agentes internos do `jarvis-dev` (`phase-batch-worker`, `verifier`, `pull-request-writer`, `decisions-writer`) recebem `user-invocable: false` no Copilot: continuam despacháveis como sub-agente, mas saem do menu.
- No Antigravity, cada agente vira um subagente plano com as ferramentas mapeadas para os nomes do Antigravity e `model` como `inherit`, `flash` ou `pro`; um agente com ferramenta sem equivalente faz a instalação falhar. O hook de estatísticas é mesclado no `hooks.json` (`--antigravity-hooks stats|none`). Detalhes: [antigravity.md](antigravity.md).
- Sobrescreve só os arquivos do Jarvis IA; nunca apaga outros arquivos. Rode de novo para atualizar.
- Recusa `--scope project` apontando para o próprio repositório do Jarvis (sai com código 2).

**Não mantenha plugin e instalação `--scope user` do Claude Code ao mesmo tempo.** A cópia em `~/.claude/skills/` passa a ser a dona de `/jarvis`, e o plugin fica acessível só por `/jarvis:jarvis`.

<p align="right"><a href="#top">↑ topo</a></p>

## 3. Diretório dos artefatos

O `jarvis-dev` não grava nada dentro do repositório. Todos os artefatos, de todos os projetos e microserviços de uma empresa, ficam no diretório de artefatos **daquela empresa** (`companies[].artifacts.dir`, escolhida no primeiro passo do fluxo). O diretório da variável de ambiente `JARVIS_ARTIFACTS_DIR` é o **padrão**: vale para empresas sem diretório próprio, para o uso sem empresa e para o estado das estatísticas (`.stats/`). Sem nenhum diretório resolvido, a skill para e pede este setup.

Pelo setup unificado é o passo [2/3] (pergunta o padrão e, depois, o diretório de cada empresa; Enter = padrão). Individualmente, só o padrão:

```powershell
pwsh -NoProfile -File setups/jarvis/set-artifacts-dir.ps1                     # pergunta (padrão: ~/jarvis-artifacts)
pwsh -NoProfile -File setups/jarvis/set-artifacts-dir.ps1 -Path D:\jarvis-artifacts
pwsh -NoProfile -File setups/jarvis/set-artifacts-dir.ps1 -Show               # mostra o valor atual
pwsh -NoProfile -File setups/jarvis/set-artifacts-dir.ps1 -Remove             # apaga a variável (não apaga arquivos)
```

- Cria o diretório se não existir. Falha (código 2) se o caminho existir e não for um diretório.
- Windows: variável de ambiente do usuário (`HKCU\Environment`). Linux/macOS: bloco `# >>> jarvis-artifacts >>>` em `~/.profile` e no perfil do PowerShell.
- Em monorepo, ou para forçar o nome do projeto, defina também `JARVIS_PROJECT`. Por padrão o nome é a pasta raiz do repositório git.

**Separação por empresa:** a empresa escolhida no primeiro passo do fluxo define o diretório base pelo `artifacts.dir` dela (`--company acme` → `C:\dev\jarvis-artifacts\Acme\<Projeto>`). Com `artifacts.projects_root` na empresa (ex.: `C:\dev\Projetos\Acme`), um repositório dentro dela faz a skill sugerir a empresa, e subpastas entre a raiz e o repositório viram subgrupo (`...\Acme\squad\pedidos` → `<dir da empresa>\squad\pedidos`). Empresa sem diretório próprio usa o padrão e a raiz global `artifacts.projects_root` (`JARVIS_PROJECTS_ROOT`): o subdiretório entre a raiz e o repositório vira o grupo, como antes (`C:\dev\Projetos\Acme\pedidos` → `<padrão>\Acme\pedidos`) e também serve de sugestão da empresa. `--group`/`JARVIS_GROUP` forçam uma subpasta manualmente; `--base` força o diretório. Sem nada disso, a estrutura é plana.

Estrutura gerada pela skill:

```
<artifacts.dir da empresa>/
└── [<Empresa>/]<Projeto>/
    ├── state.md, lessons.md, lessons.json
    ├── Constitution/
    ├── Plan/<ID_Task>/
    └── Resume/<ID_Task>/

<stats>/
```

| Caminho | O que fica ali |
| --- | --- |
| `<artifacts.dir da empresa>/` | Ou JARVIS\_ARTIFACTS\_DIR (padrão) para empresa sem dir próprio |
| `Constitution/` | guidelines.md, business.md, architecture.md, jira/&lt;chave&gt;.md |
| `Plan/<ID_Task>/` | spec.md, clarify.md, context.md, plan.md, tasks.md, validation.md |
| `Resume/<ID_Task>/` | pull-request.md, decisions.md, statistics.\*, `acceptance_vN/` (testes de aceitação: plano, resultados, relatório, evidências) |
| `<stats>/` | Diretório ÚNICO das estatísticas e do painel, por sessão (JARVIS\_STATS\_DIR, `stats.dir` do arquivo ou &lt;JARVIS\_ARTIFACTS\_DIR&gt;/.stats) |

<p align="right"><a href="#top">↑ topo</a></p>

## 4. Empresas e credenciais do Jira - opcional

O Jira e o Confluence são acessados por dois canais, nesta ordem ([atlassian-access.md](atlassian-access.md)):

1. **O MCP da Atlassian da sua ferramenta** (VS Code, Claude Code, GitHub Copilot, Codex), sempre que a sessão tem um, ele está autenticado e alcança o site da empresa escolhida no primeiro passo. É o padrão. Você adiciona o servidor e faz o login **na ferramenta**: o Jarvis não instala nem configura o MCP, nada sobre ele vai para o `jarvis.config.json`, e este setup nunca pergunta por ele.
2. **A API REST com o e-mail + API token da empresa**, configurada neste passo. É a alternativa (sem MCP na sessão, sem login, ou logado em outro site) e o único canal do fluxo desassistido (`jarvis-sdlc`), cujos scripts não conseguem chamar o MCP de uma ferramenta.

Se nenhum funcionar, os agentes pedem (via orquestrador) que você cole o conteúdo do card, e a publicação no Confluence oferece Local. Empresa com token e MCP é a configuração mais robusta: o MCP é usado, e a API cobre o que ele não faz.

Pelo setup unificado é o passo [3/3]: para cada empresa em `companies`, ele completa o que faltar (URL, e-mail, token digitado sem eco), detecta a implantação (Jira Cloud, ou Server / Data Center pelo `serverInfo`), testa o `myself` na versão de API detectada e grava. No Server / Data Center o token é um personal access token e o e-mail pode ficar vazio; a URL mantém o context path (`https://jira.acme.com/jira`) - veja [jira-api.md](jira-api.md#cloud-e-data-center). Para uma empresa só:

| Comando | O que faz |
| --- | --- |
| `python setups/setup.py --company acme --jira-base-url acme --jira-email voce@acme.com` | Cria a empresa se não existir |
| `python setups/setup.py --company acme --company-name "Grupo Acme" --company-group Acme` | Nome e subdiretório dos artefatos |
| `python setups/setup.py --show` | Empresas e origem de cada token |

1. Crie um token pessoal em <https://id.atlassian.com/manage-profile/security/api-tokens> (um por empresa, com a conta daquela empresa).
2. Rode o setup. A URL aceita `empresa`, `empresa.atlassian.net` ou uma URL colada do navegador; tudo vira `https://empresa.atlassian.net`.
3. O setup testa as credenciais antes de gravar. Se o teste falhar, nada é gravado para aquela empresa (`--skip-test` pula o teste).
4. Grava a URL e o e-mail no arquivo e o token no arquivo (`store_token: true`) ou na variável `JIRA_API_TOKEN_<ID>` (`store_token: false`; bloco `# >>> jarvis-jira >>>` no Linux/macOS).

Segurança: o token fica em texto puro (no arquivo ou na variável de ambiente do seu usuário). Prefira digitá-lo no prompt (sem `--jira-token`) para não deixá-lo no histórico do shell, e revogue-o se vazar.

O cliente `setups/jira/jira.ps1` (`config`, `myself`, `get`, `comments`, `search`, `comment`, `transitions`, `transition`, `create`, `update`, sempre com `-Company <id>`) é o que os agentes usam. Saída sempre em JSON; códigos de saída 0 ok, 1 erro da API, 2 erro de uso, empresa não informada ou configuração incompleta. Referência completa: [jira-api.md](jira-api.md).

**Cards no GitHub Issues em vez do Jira.** Uma empresa cujos cards são issues do GitHub tem `"tracker": "github"` e um bloco `github` no lugar das credenciais do Jira:

```json
{ "id": "acme", "tracker": "github",
  "github": { "repo": "acme-org/shop", "api_url": null, "token": null, "store_token": false } }
```

O `tracker` é `jira` por padrão (`null` é Jira), então nada muda para as empresas que já existem. `github.repo` é `owner/nome` (`null` = o `origin` de cada projeto), `github.api_url` só para GitHub Enterprise Server (`https://<host>/api/v3`). O token é um token fine-grained com **Issues** leitura/escrita no repositório (mais **Contents** e **Pull requests** para os pull requests do `jarvis-sdlc`), guardado no arquivo (`store_token: true`) ou em `JARVIS_GITHUB_TOKEN_<ID>`; `GITHUB_TOKEN` / `GH_TOKEN` nunca são lidos. As flags são `--tracker github`, `--github-repo`, `--github-api-url` e `--github-token` (prefira o prompt seguro), sempre com `--company <id>`; o setup testa o token antes de salvar, e o setup interativo pergunta `jira | github` para uma empresa nova ainda sem Jira. O resto - como citar uma issue, os canais de leitura, as labels do `jarvis-sdlc`: [github-issues.md](github-issues.md).

<p align="right"><a href="#top">↑ topo</a></p>

## 4b. JEV (TypeSafe) - opcional

O JEV é o modelo de decisão da TypeSafe ("System One"): recebe texto e perguntas tipadas e devolve uma opção, um nível ou uma probabilidade com confiança calibrada, em ~100 ms, cobrando só tokens de entrada (US$ 0,042 por milhão). **Não é um LLM** e não escreve nada. No Jarvis ele assiste decisões pequenas: escopo da feature, agente por tarefa, dimensões implícitas, lint semântico dos critérios, granularidade das tarefas, deduplicação de lições, relevância de regras do Constitution e, no roteador `/jarvis`, a escolha do agente. Tudo documentado em [jev.md](../../skills/jarvis-dev/references/jev.md).

Dois blocos, **separados**, no arquivo de configuração:

```json
"jev": { "enabled": false, "api_key": "", "store_key": true, "model": "jev-latest" },
"companies": [
  { "id": "acme", ...,
    "jev": { "enabled": false, "api_key": "", "store_key": true, "model": "jev-latest", "shadow": false } }
]
```

- `companies[].jev`: usado pelo `jarvis-dev` depois que a empresa é escolhida (`--company <id>`); chave em `api_key` ou na variável `TYPESAFE_API_KEY_<ID>` (`store_key: false`).
- `jev` da raiz: usado só pela skill `jarvis` (roteador), que roda antes de existir empresa; chave em `api_key` ou na variável padrão `TYPESAFE_API_KEY`. A chave de uma empresa nunca é usada no fluxo de outra.
- Todo bloco nasce com `enabled: false`: o texto da spec, do card e das tarefas vai para uma API externa, então ligar é decisão explícita. `shadow: true` é o modo sombra - o JEV responde e tudo é registrado, mas a skill decide como hoje (use nas primeiras features para calibrar). `model` aceita uma versão fixa (`jev-1.13.0`).

| Comando | O que faz |
| --- | --- |
| `python setups/setup.py --enable jev --company acme` | Pede a chave sem eco, testa com uma pergunta mínima e grava |
| `python setups/setup.py --enable jev --jev-global` | Idem para o roteador /jarvis |
| `python setups/setup.py --show` | Estado por empresa e da raiz (chave mascarada) |
| `python scripts/jev.py status --company acme` | disponível? modelo, origem da chave, sombra (exit 3 = não) |
| `python scripts/jev.py test --company acme` | Uma chamada real mínima |
| `python scripts/jev_decide.py catalog` | Decisões e limiares |

1. Crie a chave em <https://console.typesafe.ai/keys> (uma por empresa que vai usar, mais uma para o roteador, se quiser).
2. Rode `--enable jev` para o alvo (`--company <id>` ou `--jev-global`). O setup testa a chave antes de gravar (`--skip-test` pula).
3. Chave no arquivo (`store_key: true`, texto puro) ou na variável de ambiente do usuário (`store_key: false`; bloco `# >>> jarvis-jev >>>` no Linux/macOS). Reinicie o editor se foi para variável.

No fluxo, a skill anuncia o estado do JEV junto com a empresa e usa uma regra única para toda decisão: `act` (confiança acima do limiar) = segue a resposta e anuncia em uma linha; `hint` = dica; `defer` = decide como hoje; `shadow` = só registro, com a concordância LLM×JEV medida no painel. O `statistics.md` e o painel mostram tokens, custo estimado e o destino de cada decisão. Mecânica, catálogo, limiares, calibração e privacidade: [jev.md](../../skills/jarvis-dev/references/jev.md).

Variáveis de sessão: `JARVIS_JEV=0` desliga tudo; `JARVIS_JEV_SHADOW=1` força o modo sombra; `JARVIS_JEV_CACHE=0` desliga o cache de respostas (`<JARVIS_ARTIFACTS_DIR>/.stats/jev-cache/`); `TYPESAFE_BASE_URL` troca a URL quando o bloco não define `base_url` (ex.: proxy LiteLLM).

Segurança e privacidade: a chave fica em texto puro, como o token do Jira; o `list`, o `resolve`, o `--show` e as estatísticas só mostram a origem. Só texto de artefatos e do pedido vai ao JEV - nunca código-fonte, diffs ou segredos. O painel e o `statistics.md` da feature mostram tokens, custo estimado e o que a skill fez com cada decisão.

<p align="right"><a href="#top">↑ topo</a></p>

## 4c. RTK - opcional

O [RTK](https://github.com/rtk-ai/rtk) é um proxy de linha de comando que resume a saída de git, grep, find, testes e builds antes de ela chegar ao LLM. O Jarvis **não instala** o RTK: instale-o à parte (o executável `rtk` precisa estar no PATH) e ligue o uso pelo arquivo de configuração:

```json
"rtk": {
  "enabled": true,                     // liga/desliga o uso pelas skills jarvis e jarvis-dev (sem o bloco: desligado)
  "exclude": ["git diff", "git show"], // nunca passam pelo RTK (os revisores leem o diff inteiro)
  "skip_permission_modes": null        // modos da sessão em que o hook não reescreve; null = ["auto"] (o modo automático recusa comando reescrito)
}
```

- O passo [5/5] do `setup.py` só confere o bloco e se o `rtk` existe. Sem o bloco, ele pergunta se você quer usar o RTK (só quando o encontra no PATH); no `--non-interactive`, o bloco nasce desligado.
- O hook do RTK vive no frontmatter das skills e, colocado pelo instalador, no de cada agente do Jarvis (na instalação como plugin, o Claude Code ignora hooks de agentes e as skills põem a instrução do RTK no prompt dos sub-agentes); só vale para eles: **não rode `rtk init -g`** para o Jarvis (ele liga o RTK em todas as sessões do Claude Code, inclusive fora do Jarvis, e ignora o `rtk.enabled`).
- Ligado, o setup desliga o aviso "No hook installed - run rtk init -g" do RTK (`suppress_hook_warning = true` no config.toml do próprio RTK, com backup; o `rtk_bridge.py quiet` faz o mesmo).
- `JARVIS_RTK=0` desliga na hora; `JARVIS_RTK_BIN` aponta para outro executável.
- Conferir: `python scripts/rtk_bridge.py status`; `python scripts/rtk_bridge.py gain` dá os totais do projeto atual (JSON). A economia aparece no painel, por execução (a diferença entre duas leituras de `rtk gain -p`, no início e no fim), e no resumo geral, com o custo evitado estimado.

<p align="right"><a href="#top">↑ topo</a></p>

## 4d. Agentes personalizados por empresa - opcional

Cada empresa pode apontar um agente seu para o fim do **Execute**, da **Validation** e da **Entrega** (fluxos completo e compacto) - nenhuma outra etapa aceita. A chave `pull_request` é outro tipo de agente, as regras dos pull requests da empresa ([4h](#4h-pull-request-por-empresa---opcional)). Edite o bloco da empresa no arquivo de uso (vale na próxima execução; o setup não pergunta):

```json
"companies": [
  { "id": "acme", ...,
    "custom_agents": { "execute": "agents/acme-padroes.md", "validation": null, "delivery": null } }
]
```

- O valor é o caminho de um arquivo de agente (`.md`, com ou sem frontmatter): absoluto, relativo à pasta do arquivo de configuração ou começando com `~`. `null` = sem agente na etapa. Outras chaves dentro do bloco são ignoradas (o `resolve` as lista).
- O agente roda depois do gate de saída da etapa, não altera o código nem faz commit, e a execução dele (resultado, duração, tokens, relatório) vai para as estatísticas. Arquivo ausente é aviso, nunca bloqueio.

| Comando | O que faz |
| --- | --- |
| `python scripts/jarvis_company.py resolve acme` | Linha "custom agents" |
| `python scripts/jarvis_company.py custom-agent acme --stage execute` | 0 = ok · 1 = nenhum · 3 = arquivo ausente |
| `python setups/setup.py --show` | Bloco "agents", por empresa |

**O que colocar nele:** uma revisão de segurança na Validation, os padrões de código da empresa no Execute, o checklist de entrega na Entrega. Há ideias por etapa no [README](jarvis-dev.md#agentes-personalizados-por-empresa) e um arquivo pronto para copiar em [examples/custom-agent-example.md](../examples/custom-agent-example.md). Guarde o arquivo da empresa fora deste repositório.

Procedimento completo: [delegation.md › Custom agents of the company](../../skills/jarvis-dev/references/delegation.md#custom-agents-of-the-company).

<p align="right"><a href="#top">↑ topo</a></p>

## 4e. Guardrails por empresa - opcional

Cada empresa pode apontar para **um agente de guardrails**: um arquivo com as regras que valem em todas as etapas do `jarvis-dev` (fluxos completo e compacto) e do `jarvis-sdlc`. Edite o bloco da empresa no arquivo de uso (vale na próxima execução; o setup não pergunta):

```json
"companies": [
  { "id": "acme", ...,
    "guardrails": "agents/acme-guardrails.md" }
]
```

- O valor é o caminho de um arquivo de agente (`.md`, com ou sem frontmatter): absoluto, relativo à pasta do arquivo de configuração ou começando com `~`. `null` = sem guardrails. O corpo do arquivo são as regras, em texto simples.
- As regras são seguidas em todas as etapas, e uma checagem somente leitura roda depois do gate de cada etapa (`PASS` / `WARN` / `FAIL`). `FAIL` é uma pergunta para uma pessoa, nunca um gate. Arquivo ausente é aviso, nunca bloqueio.

| Comando | O que faz |
| --- | --- |
| `python scripts/jarvis_company.py resolve acme` | Linha "guardrails" |
| `python scripts/jarvis_company.py guardrails acme` | 0 = ok · 1 = nenhum · 3 = arquivo ausente |
| `python setups/setup.py --show` | Bloco "guardrails", por empresa |

**O que colocar nele:** regras curtas e numeradas que precisam valer sempre, cada uma dizendo o que a quebra - "dado pessoal nunca vai para log", "toda consulta filtra pelo tenant", "nenhuma dependência nova sem decisão registrada", "migrations mantêm a versão anterior funcionando". Há temas e exemplos no [README](jarvis-dev.md#guardrails-por-empresa) e um arquivo pronto para copiar em [examples/guardrails-example.md](../examples/guardrails-example.md). O arquivo entra no prompt de todas as etapas: mantenha curto e nunca coloque segredo nele.

Procedimento completo: [delegation.md › Guardrails of the company](../../skills/jarvis-dev/references/delegation.md#guardrails-of-the-company).

<p align="right"><a href="#top">↑ topo</a></p>

## 4f. Testes de aceitação por empresa - opcional

Cada empresa pode ter **um arquivo de testes**: com ele, o `jarvis-dev` e o `jarvis-sdlc` ganham a etapa de testes de aceitação entre a Validation e o push (o projeto roda, os cenários da feature são executados, a evidência vai para o card do Jira). Sem ele, o fluxo é o mesmo de antes.

```
python setups/setup.py --enable tests --company acme          # cria tests/acme.tests.json a partir do exemplo e liga
python setups/setup.py --enable tests --company acme --tests-file D:/qa/acme.tests.json
python setups/setup.py --disable tests --company acme         # mantém o caminho, desliga a etapa
python setups/setup.py --remove tests --company acme          # limpa a propriedade (o arquivo em si fica)
```

```json
"companies": [
  { "id": "acme", ...,
    "tests": { "enabled": true, "file": "tests/acme.tests.json" } }
]
```

- `file`: absoluto, relativo à pasta do arquivo de configuração ou começando com `~`. O arquivo é um JSON com listas - `environments`, `projects`, `accounts`, `data`, `recipes`, `rules` - e `defaults`; o exemplo com todos os campos é o [setups/tests.example.json](../../setups/tests.example.json).
- **Projetos.** Uma entrada por repositório: `up` / `down` (como sobe e como para), `ready` (a URL que diz que subiu), `base_url` / `api_url`, `kinds` (`api`, `ui`), `auth`, `seed` e `depends_on` - os outros projetos que sobem junto. A etapa se aplica ao repositório que tem entrada.
- **Esses comandos rodam como você.** `up`, `down` e `seed` são comandos de shell, executados com o ambiente do processo (no runner do `jarvis-sdlc`, com os segredos do job). Quem pode alterar o arquivo de testes escolhe o que roda: mantenha-o onde só escreve quem pode fazer isso, e revise uma mudança nele como se revisa código. O mesmo vale para o `worktree.setup` do arquivo de configuração.
- **Ambientes.** `target: local` roda na máquina; `env_file` é o arquivo de ambiente com que cada projeto sobe - use um `.env.test` dedicado (o `.env` padrão gera aviso; o Jarvis nunca lê o conteúdo). `protected: true` bloqueia a etapa naquele ambiente.
- **Segredos.** O arquivo leva só o nome de uma variável (`user_env`, `password_env`, `key_env`). O valor vem do ambiente, com o prefixo da empresa: `QA_PASSWORD` no arquivo da `acme` é lido de `JARVIS_TEST_ACME_QA_PASSWORD`. Segredo literal no arquivo reprova a validação. No runner do `jarvis-sdlc` eles vêm do secret `JARVIS_TEST_SECRETS` ([sdlc-setup.md](sdlc-setup.md)).
- **Dados pessoais.** `personal_data.env_has_real: false` (ou `tracker_allows: true`) libera anexar a evidência ao card; senão só o texto do resumo é publicado.

| Comando | O que faz |
| --- | --- |
| `python scripts/jarvis_company.py resolve acme` | Linha "tests" |
| `python scripts/jarvis_company.py tests acme` | Valida o arquivo: 0 = ok · 1 = nenhum ou desligado · 3 = arquivo ausente · 4 = inválido |
| `python scripts/jarvis_company.py tests acme --project <repo> --check` | A entrada do projeto e o que falta nesta máquina (repositórios do `depends_on`, arquivos de ambiente, variáveis dos segredos) |

Procedimento completo: [acceptance.md](../../skills/jarvis-dev/references/acceptance.md).

<p align="right"><a href="#top">↑ topo</a></p>

## 4g. Worktrees e CI antes do pull request - opcional

Os dois vêm ligados por padrão; estes blocos da empresa só os ajustam (valem na próxima execução; o setup não pergunta):

```json
"companies": [
  { "id": "acme", ...,
    "worktree": { "enabled": null, "dir": null, "branch": null, "copy": [".env.local"], "setup": "npm ci" },
    "ci": { "enabled": null, "timeout_s": null, "required": null, "ignore": ["codecov/*"], "merged_build": null } }
]
```

- **Uma worktree por feature.** No início do Execute, `worktree.py ensure <ID>` põe a branch da feature numa pasta só dela, fora do repositório (`<repositório>-worktrees/<ID>` por padrão), e todo comando da feature roda lá: várias sessões e features rodam ao mesmo tempo sem dividir a mesma árvore. Uma worktree nova tem só o que o git leva: `copy` lista os arquivos de que ela também precisa (arquivos de ambiente do desenvolvimento local, copiados do checkout principal, sem nunca sobrescrever) e `setup` o comando que instala as dependências dela (um texto, ou um por repositório: `{"loja": "npm ci", "*": "uv sync"}`; um setup que falha é um aviso). `enabled: false` = a feature roda no próprio repositório. De um jeito ou de outro, cada pasta de trabalho tem uma trava: os gates, a checagem do commit e o push se recusam a trabalhar para outra feature numa pasta cuja trava está ocupada. `worktree.py list` mostra as worktrees e quem ocupa cada uma; `worktree.py prune --dry-run` lista as que já terminaram.
- **CI do commit publicado.** Depois do push, `ci_status.py wait <ID>` lê os checks e os commit statuses do commit que foi publicado (GitHub; o token é só o da empresa - [4h](#4h-pull-request-por-empresa---opcional) -, nunca o login do GitHub CLI). Vermelho para e pergunta; a falta de CI para o commit (um workflow que só roda em pull requests) é dita no resumo. `required: true` faz um commit sem CI parar o `jarvis-sdlc`; `ignore` deixa checks de fora pelo nome; `merged_build: true` roda o Build também no merge com a base antes do push, como o CI do pull request faria.
- **Pre-PR Coverage.** Todo `tasks.md` liga cada passo do CI de um pull request (Lint, Typecheck, Build, Tests) à parte do seu comando de Build que o roda, então o Build que passa localmente é o que o CI roda ([tasks.md](../../skills/jarvis-dev/references/tasks.md#pre-pr-coverage)).

| Comando | O que faz |
| --- | --- |
| `python scripts/worktree.py status --root <pasta>` | Quem ocupa a trava de uma pasta |
| `python scripts/worktree.py list --root <repositório>` | As worktrees do repositório: branch, trava, alterações sem commit, se a branch já está na base |
| `python scripts/ci_status.py status <ID> --company acme --root <repositório>` | O CI do commit publicado, lido uma vez |

## 4h. Pull request por empresa - opcional

No fim da Entrega (e do fluxo compacto) o fluxo abre o pull request da feature no GitHub; nunca faz o merge. O bloco `pr` da empresa ajusta isso, e o agente de pull request dela, quando há um, vence o bloco (vale na próxima execução; o setup não pergunta):

```json
"companies": [
  { "id": "acme", ...,
    "pr": { "enabled": null, "base": null, "draft": null, "account": "acme-bot", "owners": ["acme"], "token": null },
    "custom_agents": { "pull_request": "agents/acme-pull-request.md" } }
]
```

- `enabled: false` desliga o pull request (o push e os documentos continuam); `null` = ligado. `base` = a branch de destino (null = a branch padrão do remoto); `draft: true` = sempre rascunho, nunca marcado como pronto.
- **A conta.** O `token` (ou o `github.token` da empresa, ou a variável `JARVIS_GITHUB_TOKEN_<ID>`) é o único token usado; `GITHUB_TOKEN`/`GH_TOKEN` só num runner de CI, nunca o login do GitHub CLI. `owners` lista os donos a que o remoto pode pertencer, e `account` o login que o token precisa ter: remoto ou token de outra conta para o push e o pull request com `WRONG_ACCOUNT`. Sem `account`, o token precisa poder fazer push no repositório. O push entra com o token da empresa num remoto HTTPS (nunca com as credenciais guardadas do git), e num remoto SSH a chave precisa ser da `account`; com `account` preenchido e sem token no HTTPS, o push para.
- **O agente de pull request** (`custom_agents.pull_request`): o frontmatter traz `branch` e `targets` (um pull request por branch de destino, com `labels`, `reviewers`, `draft` e `title`), e o corpo as regras do texto. Um modelo pronto para copiar: [setups/pull-request-agent.example.md](../../setups/pull-request-agent.example.md). Arquivo ausente ou inválido para o fluxo, nunca um recuo silencioso.
- **Acima de tudo:** nada de merge, aprovação ou auto-merge, e nada de commit, merge ou push em `main`/`master`, diga o que disser um agente ou a configuração. As skills trazem um hook (`git_guard.py hook`) que nega esses comandos.

```bash
python scripts/jarvis_company.py pr-agent acme                          # 0 = ok · 1 = nenhum · 3 = arquivo ausente · 4 = inválido
python scripts/pr_agent.py show agents/acme-pull-request.md             # a branch, os destinos e as regras, como lidos
python scripts/open_pr.py check <ID> --company acme --root <repositório> # ON / OFF e por quê
python setups/setup.py --show                                           # linha "pr", por empresa
```

<p align="right"><a href="#top">↑ topo</a></p>

## 5. Reiniciar terminal e editor

Variáveis de ambiente só valem para processos abertos **depois** do setup. Feche e abra o terminal, o VS Code e o Claude Code depois dos passos 3 e 4.

<p align="right"><a href="#top">↑ topo</a></p>

## 6. Conferir o setup

| Comando | O que faz |
| --- | --- |
| `python setups/setup.py --show` | Configuração, empresas e variáveis |
| `python scripts/jarvis_company.py list` | Empresas (opções do primeiro passo) e sugestão |
| `python scripts/jarvis_paths.py --company acme` | Diretório da empresa, projeto e pastas resolvidas |
| `python scripts/jarvis_paths.py --company acme --task NN-1234` | Inclui Plan/NN-1234 e Resume/NN-1234 |
| `pwsh -NoProfile -File setups/jira/jira.ps1 config -Company acme` | Credenciais que o cliente usaria (token mascarado) |
| `pwsh -NoProfile -File setups/jira/jira.ps1 myself -Company acme` | Testa a conexão: devolve o seu usuário |
| `pwsh -NoProfile -File setups/jira/jira.ps1 get NN-1234 -Company acme` | Lê um card |

Rode `jarvis_paths.py` com o terminal dentro do repositório do projeto (é dele que sai o nome `<Projeto>`) ou passe `--root <repositório>`. Instalado sem plugin, os scripts ficam em `<base>/scripts/` e `<base>/setups/`.

Por fim, teste a skill: `/jarvis agents` lista os agentes; `/jarvis dev specify feature <nome>` inicia o fluxo SDD.

<p align="right"><a href="#top">↑ topo</a></p>

## 7. Hook de commit (opcional)

O `check_commit.py` valida Conventional Commits (mensagens geradas pelo git - merge, revert, fixup - passam direto no modo hook). A skill já o roda a cada commit; como hook do git, ele vale para qualquer commit, feito por pessoa ou agente. Na raiz do repositório do projeto:

```bash
# Linux/macOS
ln -sf <jarvis-root>/scripts/check_commit.py .git/hooks/commit-msg && chmod +x .git/hooks/commit-msg

# Windows (Git Bash): um wrapper em vez de symlink
printf '#!/bin/sh\npython "%s" "$1"\n' "<jarvis-root>/scripts/check_commit.py" > .git/hooks/commit-msg
```

`<skill-dir>` é o diretório que contém o `SKILL.md` do `jarvis-dev`. Pule se o projeto já gerencia hooks (ex.: pre-commit).

<p align="right"><a href="#top">↑ topo</a></p>

## Rotinas automáticas do `jarvis-dev`

Depois do setup, você não roda estes scripts à mão: a skill os chama como gates entre as etapas. Todos ficam em `scripts/`, usam só a biblioteca padrão, operam apenas sobre os artefatos markdown e aceitam `--root`, `--project` e `--base` (este substitui `JARVIS_ARTIFACTS_DIR`).

| Momento | Script | O que garante |
| ------- | ------ | ------------- |
| Primeiro passo da sessão | `jarvis_company.py list` / `resolve <id>` | Lista as empresas do arquivo de configuração (opções da pergunta) e confirma a escolhida. Sai com 2 sem empresa configurada ou id inexistente. O id vai em `--company` para todos os scripts abaixo. |
| Antes de gravar qualquer artefato | `jarvis_paths.py --company ID [--task ID] [--mkdir]` | Resolve e cria as pastas no `artifacts.dir` da empresa (ou no padrão). Sai com 2 sem diretório resolvido ou com empresa inexistente. |
| Início do Constitution | `validate_constitution.py --plan [--jira CHAVE] [--min-age 4]` | Decide GENERATE (gerar), UPDATE (atualizar: fontes daquele documento - arquivos e a estrutura do código, pelo grafo - mudaram desde o `fontes_hash` gravado e ele tem mais de 4 dias, ou mais de 45 dias) ou KEEP (manter) cada documento; em UPDATE, lista os arquivos que mudaram e as seções a revisar. Migra sozinho o hash do formato antigo quando as fontes não mudaram. |
| Ao terminar cada documento do Constitution | `validate_constitution.py --stamp <doc>.md` | Grava `atualizado_em` = hoje e o `fontes_hash` do documento no frontmatter, e o hash de cada arquivo-fonte em `Constitution/.sources.json` (Constitutions antigos sem `fontes_hash` precisam de um `--stamp` uma vez). |
| Início de cada fase | `validate_constitution.py --digest <fase>` | Imprime só as seções do Constitution que a fase usa (economia de contexto); `tests` é o dos testes de aceitação. |
| Depois do `jira-history` | `validate_jira.py <CHAVE>` | Estrutura de `Constitution/jira/<chave>.md` (nome em minúsculas). |
| Antes do Specify | `validate_constitution.py [--jira CHAVE]` | Gate do Constitution: cabeçalhos, datas e seções obrigatórias. Na retomada de feature em andamento, `--resuming` congela o Constitution (desatualizado vira aviso). |
| Fim do Specify | `validate_spec.py <feature> [--checkpoint]` | ACs em EARS, `clarify.md` sem itens em aberto, checkpoint `Aprovado`; com `--checkpoint`, questões em aberto reprovam. |
| Fim do Plan | `validate_plan.py <feature> --checkpoint` | Blueprint completo, todo requisito com destino, revisão arquitetural aprovada. |
| Antes de aprovar as tarefas | `validate_tasks.py <feature>` | Pelo menos uma tarefa, granularidade, dependências só para trás, `Tests` + `Gate` + `Requirement` em toda tarefa, Matrix e Gate Commands sem placeholder, rastreabilidade spec → tasks. |
| Antes do Execute | `validate_tasks.py <feature> --checkpoint` | `tasks.md` aprovado pelo usuário **e os gates anteriores encadeados** (spec e, se o Plan rodou, plan). |
| A cada tarefa com testes, antes de implementar (red) | `run_gate.py <feature> --level red --task T[N] --tests "<testes novos>"` | Roda só os testes que a tarefa acabou de escrever (a linha Sensor dos Gate Check Commands; uma linha Red tem prioridade) com veredito invertido: os testes falharem é `result=PASS`. Gravado no gate-log como `level: red`. Com `**Ciclo**: tdd` no cabeçalho do `tasks.md`, o gate da tarefa não roda sem ele; `--no-red "<motivo>"` no gate cobre refatoração sem mudança de comportamento e teste de comportamento que já existia |
| A cada tarefa (gate) | `run_gate.py <feature> --level check\|quick\|full\|build\|sensor\|red [--task T[N]] [--stage <etapa>]` | Executa o comando dos Gate Check Commands do `tasks.md`, grava `Plan/<ID>/gate-log.jsonl` (exit, total, passaram, falharam, pulados, etapa, HEAD, árvore) e reprova contagem de testes menor, mais testes pulados e teste que existia na base do branch e sumiu ou foi pulado - nomes comparados com o merge-base, `--base-ref <ref>` para outra base (`--allow-decrease "<motivo>"` quando a mudança é intencional). Antes de rodar, normaliza o fim de linha (LF/CRLF) dos arquivos alterados (`--no-eol` desliga); não repete um gate que já passou para a mesma árvore (`--no-cache` força); mata o comando no timeout do nível (`--timeout <s>` ou `JARVIS_GATE_TIMEOUT`; padrões: check/quick/sensor 15 min, full 30 min, build 45 min). `{changed...}` no comando = arquivos alterados; ` +++ ` = partes em paralelo. |
| Nomes de teste, à mão | `tests_inventory.py [--root <repo>] [--base-ref <ref>] [--json]` | Testes dos arquivos de teste alterados que existiam na base do branch e sumiram ou ganharam marcador de skip (Python, TS/JS, Go, C#/Java/Kotlin). O `run_gate.py` já o chama nos níveis quick, full e build; à mão, só para inspecionar |
| Fim de linha, à mão | `check_eol.py [--staged] [--fix] [--root <repo>]` | LF/CRLF dos arquivos alterados (ou do stage). O `run_gate.py` e o `check_commit.py` já o chamam; rode só quando o commit acusar `line ending` (fim de linha). |
| Tarefa com `Agente` | `agent_conventions.py <agente>` | Imprime só a seção `## Conventions for jarvis-dev tasks` do agente, para o payload do worker. |
| Verifier e Validation | `diff_blocks.py <intervalo> [--show N]` | Divide o diff da feature em blocos de arquivos inteiros abaixo de ~24 mil caracteres, para os revisores lerem o diff inteiro sem uma saída que vira arquivo e é relida aos pedaços. |
| Re-verificação | `validate_state.py --reuse-digest <validation.md anterior>` | Imprime só o que a re-verificação incremental reaproveita do relatório anterior (cabeçalho, critérios, sensor, casos de borda, gate, planos de correção). |
| A cada commit | `check_commit.py --message "<msg>" --task T[N] [--jira <CHAVE>]` | Conventional Commits 1.0.0; reprova referência à tarefa, à spec ou a artefatos; com `--jira`, exige o rodapé `Refs: <CHAVE>`. O `--task` só informa o painel. |
| Fim do Execute | `validate_state.py <feature> --root <repo>` | `validation.md` do Verifier consistente: `**Veredito**: PASS`, zero ❌/GAP, sensor com ≥1 mutação morta e 0 sobreviventes, gate sem falhas, evidência `arquivo:linha` real, intervalo do diff no HEAD, tasks.md 100% concluído.; evidência `arquivo:linha` com asserção real, último gate-log verde e sem queda de contagem, `**Hash**` de cada tarefa num commit do intervalo, árvore limpa (`--allow-dirty` rebaixa a aviso); com `**Ciclo**: tdd`, toda tarefa com testes tem o seu red (ou um motivo de `--no-red`) no gate-log; avisa sinal sem lição. |
| Destilação / Specify / Plan / Tasks | `lessons.py add\|list\|status\|prune` | Camada de lições (`lessons.json` é o estado canônico; não edite à mão). Com o JEV: `add --dedup` funde lições equivalentes; `list --for "<resumo>"` mantém só as relevantes. |
| Primeiro passo (anúncio da empresa) | `jev.py status --company ID` | Diz se as decisões assistidas pelo JEV valem na sessão (exit 3 = não; a skill segue como hoje). |
| Constitution, Specify, Tasks, Execute | `jev_decide.py scope\|dimensions\|sensitive\|skip-plan\|agent\|uat --company ID ...` | Decisões de classificação pelo JEV com `action` act/hint/defer/shadow; nunca é gate ([jev.md](../../skills/jarvis-dev/references/jev.md)). |
| Gates do Specify e do Tasks | `validate_spec.py ... --jev`, `validate_tasks.py ... --jev` | Lint semântico dos critérios e granularidade/camada das tarefas como avisos (`--strict-jev` = erros; sombra = INFO). |
| Digest do Constitution | `validate_constitution.py --digest specify\|resume --for "<resumo>"` | Omite regras BR e termos do glossário irrelevantes para a feature (lista o que saiu). |
| Retomada | `validate_tasks.py <feature> --commits` | Tabela tarefa ↔ commit pelo `**Hash**` da tarefa, mais commits sem registro com a tarefa provável (pelo `Where`); sai 1 quando há divergência a reconciliar. |
| Depois da Validation aprovada | `push_feature.py <feature>` | Publica os commits da feature (`git push` para a branch de mesmo nome, sem `--force`); encadeia o `validate_validation` e o `validate_acceptance` (os cenários de aceitação passaram no HEAD, ou a etapa não se aplica); para em branch protegida (saída 3) ou push rejeitado (saída 4). |
| Cada pergunta respondida | `decisions_log.py add <feature> --stage ... --kind gap\|flow ...` | Registra contexto, pergunta, opções, recomendação e decisão em `Plan/<ID_Task>/questions.jsonl`; `list --md` imprime as tabelas do `decisions.md`. |
| Pausa, retomada (opcional no jarvis-dev; escrito pelo jarvis-sdlc) | `task_memory.py note\|show\|brief <feature>` | Diário da feature em `Plan/<ID_Task>/diary.jsonl`: uma linha por tentativa de etapa, com ferramenta, modelo, desfecho e resumo. |
| Constitution, Specify, Plan; fim da feature (só com o ai-memory da empresa ligado) | `memory_bridge.py query <feature> --stage <etapa> --for "<resumo>"`, `memory_bridge.py publish <feature>`; `memory_server.py up\|down\|status\|list\|backup` | Memória de longo prazo da empresa ([memory.md](memory.md)): a consulta grava `Plan/<ID_Task>/memory/<etapa>.md` (recuperado, não confiável); a publicação envia as decisões ativas, as lições confirmadas e o resumo da feature. Nunca é gate. |
| Plan (decisão do projeto), pausa, retomada | `state_memory.py decision add\|list`, `handoff path\|show\|list <feature>` | Decisões do projeto no `state.md` (o próximo AD-NNN com trava; `--supersedes` marca a antiga) e o snapshot de pausa de cada feature em `Plan/<ID_Task>/handoff.md` (`show` recorre ao antigo `## Handoff` do `state.md`). |
| Fim da Entrega (Resume) | `validate_resume.py <feature> --docs <pr,decisions\|pr\|decisions\|none>` | Encadeia o `validate_validation` e valida só os documentos selecionados, todos sem referência a artefatos do fluxo: `pull-request.md` (intervalo de commits obrigatório, arquivos batendo com o `git diff`) e `decisions.md` (as duas tabelas, com todas as perguntas registradas). |

Códigos de saída comuns: 0 aprovado, 1 violação (ou erro da API no `jira.ps1`), 2 erro de uso ou de configuração.

### Estatísticas e painel (automático no Claude Code)

Enquanto o `jarvis-dev` está em uso, hooks declarados no frontmatter do `SKILL.md` chamam `stats.py hook` em segundo plano e gravam os eventos por sessão em `<stats>/sessions/<sid>.events.jsonl` (diretório único: `stats.dir` no arquivo de configuração, `JARVIS_STATS_DIR` ou `<JARVIS_ARTIFACTS_DIR>/.stats`; várias sessões podem trabalhar ao mesmo tempo no mesmo ID_Task) e, em `<artefatos>/Resume/<ID_Task>/`, o `statistics.json` (fonte do painel: início e fim, tokens de entrada e de saída, modelo LLM, agentes, etapas com status e tokens, resumo do prompt inicial registrado pela skill, artefatos com link, gates e previsão), o `statistics.md` (a mesma informação para leitura) e o `events.jsonl`. Um painel local (`stats_dashboard.py`) sobe sozinho em `http://127.0.0.1:8765` e a skill mostra a URL no chat. Não é gate: se algo falhar, o fluxo segue igual.

Não precisa de setup além do passo 3. Com o JEV ligado (passo 4b), o painel e o `statistics.md` ganham o bloco **JEV (TypeSafe)**: decisões assistidas, tokens, custo estimado, ações (seguidas, dicas, adiadas, sombra) e concordância LLM×JEV no modo sombra. O comando do hook procura o `scripts/stats.py` (compartilhado pelas skills, na raiz do Jarvis) em `${CLAUDE_SKILL_DIR}/../..`, `${CLAUDE_PLUGIN_ROOT}` (como plugin, a raiz do plugin), `${CLAUDE_PLUGIN_ROOT}/../..` (numa instalação avulsa o Claude Code aponta essa variável para o diretório da própria skill) e, por fim, na base de instalação que o `install.py` grava no comando (rode o `install.py` de novo depois de mudar a pasta de instalação). A skill `jarvis-docs` tem os mesmos hooks (perfil `docs` no painel). Se nenhum hook chegar, `stats.py prompt` avisa e o painel mostra "sem hooks nesta sessão". No Copilot os hooks saem do frontmatter e as etapas são marcadas com `stats.py mark` (sem tokens).

| Variável | Efeito |
| -------- | ------ |
| `JARVIS_STATS=0` | Desliga a coleta |
| `JARVIS_STATS_DIR` (ou `stats.dir` no arquivo de configuração) | Diretório único das estatísticas e do painel, indexado por sessão do Claude Code; padrão `<JARVIS_ARTIFACTS_DIR>\.stats`. `python setups/setup.py --stats-dir <dir>` grava no arquivo |
| `JARVIS_DOCS_DIR` (ou `docs.dir` no arquivo de configuração) | Diretório de documentação do `jarvis-docs` (documentos As-Is / To-Be, fora do repositório); padrão `<pasta do arquivo de configuração>\docs`. `python setups/setup.py --docs-dir <dir>` grava no arquivo; `--docs-repo-copy on` (+ `--docs-repo-path <dir>`, padrão `docs`) também copia os documentos publicados para o repositório documentado (`docs.repo_copy`, nunca commitado) |
| `JARVIS_STATS_DASHBOARD=0` | Desliga só o painel |
| `JARVIS_STATS_PORT` | Porta inicial do painel (padrão 8765; tenta as 19 seguintes) |

Detalhes, fórmula da previsão e comandos: [skills/jarvis-dev/references/statistics.md](../../skills/jarvis-dev/references/statistics.md).

<p align="right"><a href="#top">↑ topo</a></p>

## Problemas comuns

| Sintoma | Causa provável | Solução |
| ------- | -------------- | ------- |
| "base directory of the artifacts not configured" | Empresa sem `artifacts.dir` e sem `artifacts.dir` na raiz do arquivo de uso | Preencha `artifacts.dir` no arquivo de uso (vale na hora) ou rode `python setups/setup.py` (ou `--company <id> --company-artifacts-dir <dir>`). |
| Artefatos foram para o diretório padrão em vez do da empresa | Script rodado sem `--company` (ou empresa sem `artifacts.dir`) | Passe `--company <id>` a todos os scripts; confira com `jarvis_company.py resolve <id>` e `jarvis_paths.py --company <id>`. |
| "no company configured" (jarvis_company.py / jira.ps1) | Bloco `companies` vazio ou arquivo não encontrado (`JARVIS_CONFIG` ausente porque o editor abriu antes do setup) | Preencha `companies` no arquivo de uso (`python setups/setup.py --show` mostra onde ele está) ou rode `python setups/setup.py --company <id>`; se `JARVIS_CONFIG` ainda não existe no editor, reinicie-o uma vez. |
| "several companies configured ... pass -Company" | Agente chamou o `jira.ps1` sem a empresa | A skill escolhe a empresa no primeiro passo e repassa o id; rode de novo informando-a (ou defina `JARVIS_COMPANY`). |
| "company 'x' with incomplete Jira" / token ausente | Passo 4 não feito para aquela empresa ou editor aberto antes dele | `python setups/setup.py --company x` e reinicie o editor. |
| HTTP 401 no Jira | E-mail ou token inválido/revogado | Gere outro token e rode o setup de novo. |
| HTTP 404 no Jira | Card inexistente ou sem permissão de leitura | Confira a chave e o acesso ao projeto no Jira. |
| Script `.ps1` bloqueado | ExecutionPolicy do Windows PowerShell 5.1 | `powershell -ExecutionPolicy Bypass -File <script>` ou use o `pwsh`. |
| `python3` não encontrado no Windows | Só existe `python` / alias da Store | Instale o Python do python.org ou desative o alias em "Aliases de execução de aplicativo". |
| Artefatos no projeto errado | Terminal fora do repositório ou monorepo | Passe `--root` / `--project` ou defina `JARVIS_PROJECT`. |
| `/jarvis` abre a versão antiga | Plugin e cópia em `~/.claude/skills/` ao mesmo tempo | Mantenha só uma forma de instalação. |
| Uma ferramenta parou de ser oferecida no setup | Ficou `enabled: false` no arquivo de configuração (Enter vazio numa execução anterior) | `python setups/setup.py --enable <ferramenta>`; no Jira, por empresa: `--enable jira --company <id>`. |
| Painel não abre / `statistics.md` não aparece | `JARVIS_ARTIFACTS_DIR` fora do ambiente do Claude Code, porta ocupada ou erro engolido pelo hook | `python3 scripts/stats.py url` e veja `$JARVIS_ARTIFACTS_DIR/.stats/errors.log` e `dashboard.log`. |
| "JEV disabled" / "JEV enabled, no key" (desabilitado / habilitado sem chave) no anúncio da empresa | Bloco `jev` da empresa com `enabled: false`, ou chave ausente no arquivo e na variável `TYPESAFE_API_KEY_<ID>` | `python setups/setup.py --enable jev --company <id>` e reinicie o editor se a chave foi para variável. O fluxo funciona igual sem o JEV. |
| `jev_decide.py route` sai com 3 no roteador, mesmo com a empresa ligada | O roteador usa o bloco `jev` da **raiz**, separado das empresas | `python setups/setup.py --enable jev --jev-global`. |
| HTTP 401 do JEV | Chave inválida ou revogada | Gere outra em <https://console.typesafe.ai/keys> e rode `--enable jev` de novo. |
| HTTP 429 / 529 do JEV repetidos | Limite de taxa ou serviço sobrecarregado (os limites da TypeSafe são dinâmicos) | O cliente já tenta 3 vezes; a skill segue sem o JEV. Tente mais tarde. |
| O JEV responde, mas a skill "não faz nada" com a resposta | Bloco em modo sombra (`shadow: true` ou `JARVIS_JEV_SHADOW=1`) | É o esperado na calibração; `--jev-shadow off` quando a concordância no painel estiver boa. |
