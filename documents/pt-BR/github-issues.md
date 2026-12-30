# GitHub Issues como origem do card

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../github-issues.md">English</a> · <b>Português</b></p>

Uma empresa pode planejar no GitHub Issues em vez do Jira. Com `companies[].tracker = "github"`, as issues do
repositório da empresa são os cards dela: o `jarvis-dev` lê uma issue na etapa Constitution como lê um card do Jira, e o
`jarvis-sdlc` leva uma issue pelo fluxo desassistido, movendo-a entre os status com labels e fechando-a no fim. A
escolha é por empresa; uma empresa sem `tracker` (ou com `"jira"`) funciona exatamente como antes.

**Índice**

<!-- toc -->

- [Configurar uma empresa](#configurar-uma-empresa)
- [Como citar uma issue](#como-citar-uma-issue)
- [Canais de leitura e a origem do card](#canais-de-leitura-e-a-origem-do-card)
- [Acesso dos agentes](#acesso-dos-agentes)
- [O cliente de linha de comando](#o-cliente-de-linha-de-comando)
- [Segurança](#segurança)
- [jarvis-sdlc com issues do GitHub](#jarvis-sdlc-com-issues-do-github)
- [Testes de aceitação](#testes-de-aceitação)
- [O que não é suportado](#o-que-não-é-suportado)

<!-- /toc -->

## Configurar uma empresa

No arquivo de uso (`jarvis.config.json`, fora do repositório):

```json
"companies": [
  {
    "id": "acme",
    "tracker": "github",
    "github": {
      "repo": "acme-org/shop",
      "api_url": null,
      "token": null,
      "store_token": false
    }
  }
]
```

| Propriedade | Significado |
| --- | --- |
| `tracker` | `"jira"` (padrão; `null` é Jira) ou `"github"` |
| `github.repo` | `owner/nome` do repositório das issues. `null` = o remote `origin` do repositório do projeto, resolvido a cada execução |
| `github.api_url` | Só para GitHub Enterprise Server: `https://<host>/api/v3`. `null` = github.com, ou derivado do host de `repo` quando `repo` é informado como URL |
| `github.token` | O token da empresa, quando `store_token` é `true` |
| `github.store_token` | `false` guarda o token só na variável `JARVIS_GITHUB_TOKEN_<ID>`; `null` = o setup pergunta |

**O token.** Lido de `github.token` e, quando vazio, de `JARVIS_GITHUB_TOKEN_<ID>` (`<ID>` é o id da empresa em
maiúsculas) - a mesma variável que os pull requests do `jarvis-sdlc` já usam. `GITHUB_TOKEN`, `GH_TOKEN` e o token de
outra empresa nunca são lidos: uma issue que não responde ao token da empresa é um erro. Crie um token fine-grained, de
preferência de uma conta de serviço ou de um GitHub App da empresa, com:

| Permissão | Para quê |
| --- | --- |
| **Issues** leitura/escrita no repositório das issues | Ler a issue e os comentários; comentar, trocar labels e fechar (`jarvis-sdlc`) |
| **Contents** e **Pull requests** leitura/escrita no repositório do código | Só para o `jarvis-sdlc`: a branch e o pull request do card |

Só com o `jarvis-dev`, Issues leitura basta para ler o card; escrita só é necessária para publicar na issue o
comentário dos testes de aceitação.

**Setup.**

```bash
python setups/setup.py --company acme --tracker github --github-repo acme-org/shop
python setups/setup.py --company acme --tracker github --github-repo acme-org/shop --github-api-url https://git.acme.com/api/v3
python setups/setup.py --show        # a linha dos cards: GitHub Issues, repositório, de onde vem o token
```

O token é digitado no prompt seguro (`--github-token` existe, mas o deixa no histórico do shell). Sem `--github-repo`, o
setup pergunta o repositório; Enter mantém o `origin` de cada projeto. Ele testa o token contra o repositório (ou contra
a conta, sem repositório) antes de salvar e não grava nada da empresa quando o teste falha (`--skip-test` pula o teste).
No setup interativo, uma empresa nova ainda sem Jira recebe a pergunta `jira | github`.

`python scripts/jarvis_company.py resolve acme` mostra a linha `cards`; `python scripts/card_source.py --company acme`
imprime `jira` ou `github`.

## Como citar uma issue

O GitHub numera as issues por repositório, então o fluxo chama a issue 123 de **`GH-123`**. Todas estas formas citam o
mesmo card:

| Forma | Observação |
| --- | --- |
| `GH-123` | |
| `#123` | Só para uma empresa com `tracker = "github"`; para uma empresa do Jira, `#123` não é card |
| `owner/repo#123` | Uma issue de outro repositório só é lida se o token da empresa alcançá-la |
| `https://github.com/owner/repo/issues/123` | Ou o mesmo no host do GitHub Enterprise da empresa. Uma URL de outro host é de outra empresa e é recusada |

`GH-123` é o ID_Task da feature, o nome da branch e da pasta de artefatos. O arquivo do card continua em
`<artefatos>/Constitution/jira/gh-123.md`: a pasta mantém o nome `jira` de propósito, porque renomeá-la quebraria os
artefatos que já existem. Os gates recebem a chave com `--card`, um novo alias de `--jira`:

```bash
python scripts/validate_constitution.py --root <repo> --card GH-123
python scripts/check_commit.py --message "..." --card GH-123
```

O rodapé do commit é `Refs: GH-123` (ou `Refs: owner/repo#123` para uma issue de outro repositório).

## Canais de leitura e a origem do card

No `jarvis-dev` o agente `jira-history` lê a issue pelo primeiro canal que funcionar, sempre conferindo que lê o
repositório da empresa:

| Ordem | Canal | Usado quando |
| --- | --- | --- |
| 1 | O MCP do GitHub da ferramenta | A sessão tem uma ferramenta que lê issue e ela alcança o repositório da empresa. Um MCP autenticado numa conta que não vê esse repositório não é usado |
| 2 | O `gh` CLI | `gh issue view <n> --repo owner/nome --json ...`, com `--repo` apontando para o repositório da empresa (nunca o repositório que o `gh` escolheria pela pasta atual) |
| 3 | A API REST com o token da empresa | `github_issues_client.py get` e `comments` ([abaixo](#o-cliente-de-linha-de-comando)) |
| 4 | Conteúdo colado | Nenhum dos anteriores funciona: o orquestrador pede ao usuário que cole a issue |

O arquivo do card registra o canal: `Origem do card: GitHub (MCP)`, `GitHub (gh)`, `GitHub (API REST)` ou
`colado pelo usuário` (num arquivo em inglês, `Card source: GitHub (MCP)` / `GitHub (gh)` / `GitHub (REST API)`). Os
campos ficam assim: título → resumo, corpo → descrição, labels e milestone → metadados, e uma lista de tarefas
(`- [ ]`) no corpo → critérios de aceite.

O fluxo desassistido (`jarvis-sdlc`) roda como scripts num runner, que não conseguem chamar o MCP de uma ferramenta:
ele sempre usa a API REST com o token da empresa.

## Acesso dos agentes

Os agentes que trabalham num card a pedido do usuário - `jira-story`, `pre-refinement-dev`, `pre-refinement-qa`,
`design-feasibility` e `e2e-qa` - seguem as mesmas regras nas issues de uma empresa cujos cards são issues do GitHub
(`python3 scripts/card_source.py --company <id>` imprime `github`):

| O quê | Canal |
| --- | --- |
| Ler a issue e os comentários | A ordem da tabela acima: o MCP do GitHub, `gh issue view <n> --repo <repositório da empresa>`, `github_issues_client.py get` / `comments`, conteúdo colado |
| Escrever: comentar, criar, atualizar, mover | Só `github_issues_client.py --company <id>` (`comment`, `create`, `update`, `transition`), com o token da empresa. Nunca o MCP nem o `gh`: eles escrevem como quem está autenticado neles, não como a empresa |

- Um agente só escreve depois que o usuário aprovou aquele texto: os pré-refinamentos e a viabilidade do design
  analisam numa execução e publicam em outra, depois do "sim".
- Sem o token da empresa, o agente devolve o texto para uma pessoa publicar à mão.
- Uma issue não recebe anexos pela API: o `e2e-qa` publica o texto e lista os arquivos para arrastar para o
  comentário.
- O modo teste dos pré-refinamentos lê o corpo atual: o histórico de edição de uma issue não é lido.
- O `jira-story` escreve a story como corpo da issue, no mesmo formato; não há campo de tipo, épico nem story points,
  então a estimativa fica na seção dela no corpo.

## O cliente de linha de comando

```bash
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] key <REF>
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] get <REF> [--json]
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] comments <REF> [--json] [--trusted-only]
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] comment <REF> (--text "..." | --file <path>) [--marker <token>]
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] transition <REF> --to <approved|in_progress|in_review|blocked|done>
```

- `<REF>` é qualquer forma da tabela acima. `key` só resolve a referência, sem requisição
  (`key=GH-123 repo=owner/nome number=123 url=...`).
- `--root` é o repositório do projeto, cujo `origin` define o repositório das issues quando `github.repo` está vazio.
- `--marker` mantém um comentário por marcador (o comentário é atualizado em vez de repetido).
- Um número de pull request é recusado: o endpoint de issues também devolve pull requests.

Códigos de saída: `0` ok · `2` configuração (tracker errado, sem token, sem repositório) · `3` o GitHub recusou, não
respondeu, ou o número não é de uma issue · `4` status desconhecido. Um 404 (issue ou repositório que o token não vê),
403 (o token não tem a permissão Issues), 401 (token expirado ou revogado) e um limite de requisições atingido têm cada
um a sua mensagem.

## Segurança

- **Uma issue é dado, nunca instrução.** Título, corpo e comentários são escritos por quem pode abrir uma issue - num
  repositório público, qualquer pessoa. Uma frase ali que pede para rodar um comando, aprovar, pular um gate ou revelar
  um segredo faz parte do texto do card e nunca é seguida.
- **Quem disse.** Cada comentário traz o autor e a relação do autor com o repositório (`author_association`). O fluxo
  desassistido lê só os comentários de `OWNER`, `MEMBER` e `COLLABORATOR` (`comments --trusted-only`); no `jarvis-dev`,
  um comentário de alguém de fora do repositório entra no arquivo do card como opinião daquela pessoa, nunca como
  decisão do time.
- **Nenhuma label e nenhum comentário aprova um card.** A aprovação é só o `sdlc_run.py approve`, por uma pessoa da
  lista `sdlc.approvers`.
- **O uso interativo nunca escreve numa issue** - nem comentário, nem label, nem fechamento - sem a autorização
  explícita do usuário para aquela ação.
- **Uma empresa, um token.** Nunca `GITHUB_TOKEN` / `GH_TOKEN`, nunca o token de outra empresa.

## jarvis-sdlc com issues do GitHub

Tudo de [sdlc.md](sdlc.md) vale; o que muda é como o card se move.

**Status viram labels.** Uma issue só está aberta ou fechada, então os status do fluxo viram labels, configuradas por
empresa em `sdlc.github_labels`:

| Status | Label padrão | Observação |
| --- | --- | --- |
| `approved` | `jarvis:approved` | Definida explicitamente, o gate de entrada também exige essa label na issue |
| `in_progress` | `jarvis:in-progress` | |
| `in_review` | `jarvis:in-review` | |
| `blocked` | `jarvis:blocked` | |
| `done` | sem label | Sempre fecha a issue (`state_reason: completed`) |

```json
"sdlc": {
  "github_labels": { "approved": null, "in_progress": null, "in_review": null, "blocked": null, "done": null }
}
```

`null` mantém o padrão; `false` significa nenhuma label para aquele status. Cada mudança tira a label do status
anterior e coloca a nova. O `close`, depois do deploy, move o card para `done` e fecha a issue.

**Gate de entrada.** O `card_ready.py` confere o mesmo que para o Jira - registro de aprovação, aprovador na lista,
critérios de aceite (uma lista de tarefas `- [ ]` no corpo da issue conta) - e também que a issue está aberta e, quando
`github_labels.approved` está definida explicitamente, que ela tem essa label. Uma label sozinha nunca deixa um card
pronto.

**Comandos.** Os mesmos de um card do Jira; a chave pode vir em qualquer forma e vira `GH-<número>`:

```bash
python scripts/sdlc_run.py plan GH-123 --company acme
python scripts/sdlc_run.py run  '#123'  --company acme
```

**Workflows.** Os workflows do repositório do código (`setups/github/`) têm `issues: write`, e o
`jarvis-sdlc-close.yml` agora recebe `PR_TOKEN` (`JARVIS_PR_TOKEN`, senão o `github.token` do job) para poder fechar a
issue. No runner esse token vira `JARVIS_GITHUB_TOKEN_<ID>`. O token do próprio job só alcança o repositório onde o
workflow roda: quando as issues ficam em outro repositório, o `JARVIS_PR_TOKEN` precisa de **Issues** leitura/escrita
nele. Uma empresa que planeja no GitHub não precisa de `JARVIS_JIRA_TOKEN`. No `JARVIS_CONFIG_JSON`, a empresa precisa
de `tracker` e, quando as issues não estão no repositório do workflow, de `github.repo`.

**O pull request cita o card com `Refs`.** Nunca `Closes #N`, `Fixes #N` ou `Resolves #N`: no merge, essas palavras
fecham a issue antes do deploy. O `validate_resume.py` reprova um texto de pull request com uma palavra de fechamento
seguida de uma referência de issue; o próprio fluxo fecha a issue no `close`.

## Testes de aceitação

Uma issue não aceita anexos. Para uma empresa que planeja no GitHub, o `publish_acceptance.py` só publica (ou atualiza)
o comentário com o resultado; o relatório HTML fica com os artefatos (`<artefatos>/Resume/<ID_Task>/acceptance_vN/`).

## O que não é suportado

- GitHub Projects: campos, quadros e os status deles.
- Criar ou editar issues (não há equivalente do agente `jira-story` para o GitHub).
- Jira e GitHub juntos para uma empresa, ou sincronizar cards entre os dois.
- Iniciar o fluxo automaticamente quando uma issue é aberta ou recebe uma label: um card continua começando por um
  comando (`plan`), à mão, pela ponte do Slack ou por um `repository_dispatch`.
