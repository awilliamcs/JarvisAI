# GitHub Issues como origem do card

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <a href="../github-issues.md">English</a> · <b>Português</b></p>

**Na Wiki** (em inglês). As regras de uma empresa cujos cards são issues do GitHub - o quadro como status do card, a escrita de issues, quem pode comandar numa issue - no [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide); as integrações com o GitHub em [APIs and integrations](https://github.com/awilliamcs/JarvisAI/wiki/APIs-and-integrations).

Uma empresa pode planejar no GitHub Issues em vez do Jira. Com `companies[].tracker = "github"`, as issues do
repositório da empresa são os cards dela: o `jarvis-dev` lê uma issue na etapa Constitution como lê um card do Jira, e o
`jarvis-sdlc` leva uma issue pelo fluxo desassistido, movendo-a pelas colunas do quadro do GitHub Projects da empresa
(ou entre labels, quando não há quadro) e fechando-a no fim. O intake pega issues desse quadro, e os agentes que
documentam stories e pré-refinam tarefas também trabalham com issues. A escolha é por empresa; uma empresa sem
`tracker` (ou com `"jira"`) funciona exatamente como antes.

**Índice**

<!-- toc -->

- [Configurar uma empresa](#configurar-uma-empresa)
- [Como citar uma issue](#como-citar-uma-issue)
- [Canais de leitura e a origem do card](#canais-de-leitura-e-a-origem-do-card)
- [Acesso dos agentes](#acesso-dos-agentes)
- [O cliente de linha de comando](#o-cliente-de-linha-de-comando)
- [Segurança](#segurança)
- [jarvis-sdlc com issues do GitHub](#jarvis-sdlc-com-issues-do-github)
- [O intake num quadro do GitHub](#o-intake-num-quadro-do-github)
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
      "project": { "owner": "acme-org", "number": 5, "status_field": null },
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
| `github.api_url` | Só para GitHub Enterprise Server: `https://<host>/api/v3`. `null` = github.com, ou derivado do host de `repo` quando `repo` é informado como URL. Só `https://` é aceito |
| `github.project` | Opcional: o quadro do GitHub Projects dos cards - `owner` (organização ou usuário; `null` = o dono de `repo`), `number` (o `5` de `https://github.com/orgs/acme-org/projects/5`) e `status_field` (o campo de seleção única das colunas; `null` = `Status`). A URL do quadro vale no lugar do objeto. Sem número não há quadro, e os status são labels |
| `github.token` | O token da empresa, quando `store_token` é `true` |
| `github.store_token` | `false` guarda o token só na variável `JARVIS_GITHUB_TOKEN_<ID>`; `null` = o setup pergunta |

**O token.** Lido de `github.token` e, quando vazio, de `JARVIS_GITHUB_TOKEN_<ID>` (`<ID>` é o id da empresa em
maiúsculas) - a mesma variável que os pull requests do `jarvis-sdlc` já usam. `GITHUB_TOKEN`, `GH_TOKEN` e o token de
outra empresa nunca são lidos: uma issue que não responde ao token da empresa é um erro. Crie um token fine-grained, de
preferência de uma conta de serviço ou de um GitHub App da empresa, com:

| Permissão | Para quê |
| --- | --- |
| **Issues** leitura/escrita no repositório das issues | Ler a issue e os comentários; comentar, trocar labels, criar, atualizar e fechar |
| **Projects** leitura/escrita do dono do quadro (organização ou usuário) | Só com `github.project`: ler a coluna de um card, movê-lo, colocar uma issue nova no quadro, e o intake. Um token clássico precisa de `read:project` / `project` |
| **Contents** e **Pull requests** leitura/escrita no repositório do código | Só para o `jarvis-sdlc`: a branch e o pull request do card |

Só com o `jarvis-dev`, Issues leitura basta para ler o card; escrita só é necessária para publicar na issue o
comentário dos testes de aceitação.

**Setup.**

```bash
python setups/setup.py --company acme --tracker github --github-repo acme-org/shop
python setups/setup.py --company acme --tracker github --github-repo acme-org/shop --github-api-url https://git.acme.com/api/v3
python setups/setup.py --company acme --tracker github --github-project https://github.com/orgs/acme-org/projects/5
python setups/setup.py --show        # a linha dos cards: GitHub Issues, repositório, de onde vem o token
```

O token é digitado no prompt seguro (`--github-token` existe, mas o deixa no histórico do shell). Sem `--github-repo`, o
setup pergunta o repositório; Enter mantém o `origin` de cada projeto. Ele testa o token contra o repositório (ou contra
a conta, sem repositório) antes de salvar e não grava nada da empresa quando o teste falha (`--skip-test` pula o teste).
Com quadro, ele também lê o quadro e o campo de status e lista as colunas - os nomes que o `sdlc.github_status` usa;
`--github-project none` tira o quadro. No setup interativo, uma empresa nova ainda sem Jira recebe a pergunta
`jira | github`, e uma empresa ainda sem quadro é perguntada por um (Enter = nenhum).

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
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] transition <REF> --to <picked|approved|in_progress|in_review|blocked|done>
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] board [--json]
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] create --title "..." [--body-file <path>] [--labels a,b] [--assignees u1,u2] [--repo owner/nome] [--no-board] [--json]
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] update <REF> [--title "..."] [--body-file <path>] [--add-labels a,b] [--remove-labels a,b] [--assignees u1,u2] [--state open|closed] [--json]
```

- `<REF>` é qualquer forma da tabela acima. `key` só resolve a referência, sem requisição
  (`key=GH-123 repo=owner/nome number=123 url=...`).
- `--root` é o repositório do projeto, cujo `origin` define o repositório das issues quando `github.repo` está vazio.
- `--marker` mantém um comentário por marcador (o comentário é atualizado em vez de repetido).
- Um número de pull request é recusado: o endpoint de issues também devolve pull requests.
- `board` mostra o quadro da empresa: o título, o campo de status e as colunas dele.
- `create` abre uma issue no repositório da empresa (ou `--repo`, no mesmo GitHub) e, com quadro, coloca-a no quadro;
  uma falha ali não desfaz a issue (saída `3`, com a referência da issue criada). É o único caso em que o fluxo coloca
  uma issue num quadro.
- `update` adiciona e tira labels uma a uma, nunca as substitui: as labels de status do fluxo ficam.

Códigos de saída: `0` ok · `2` configuração (tracker errado, sem token, sem repositório, sem quadro, `api_url` sem
https) · `3` o GitHub recusou, não respondeu, ou o número não é de uma issue · `4` status desconhecido, um status sem
coluna, ou uma issue que não está no quadro. Um 404 (issue ou repositório que o token não vê),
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
- **O token só vai por https, e só para o host dele.** Um endereço que não é `https://` é recusado antes de qualquer
  requisição, e um redirecionamento para outro host ou para http é recusado em vez de seguido (levaria o token junto).
- **Nenhum segredo numa mensagem.** As credenciais de uma URL (`https://usuario:token@...`), parâmetros sensíveis da
  query e tokens do GitHub são mascarados em todo erro, referência e link do card.

## jarvis-sdlc com issues do GitHub

Tudo de [sdlc.md](sdlc.md) vale; o que muda é como o card se move.

**Status no quadro.** Com `github.project`, o status do card é a coluna dele no quadro, e cada status do fluxo é uma
coluna, configurada em `sdlc.github_status` com os nomes exatamente como no quadro (`github_issues_client.py board`
lista as colunas):

```json
"sdlc": {
  "github_status": { "picked": "Planning", "approved": "Ready", "in_progress": "In Progress",
                     "in_review": "In Review", "blocked": "Blocked", "done": "Done" }
}
```

Um status deixado `null` não é movido; `done` sempre fecha a issue também. Uma issue que não está no quadro é um erro: o
fluxo nunca coloca sozinho uma issue que já existe num quadro. Com quadro, as labels não são usadas.

**Status como labels, sem quadro.** Uma issue só está aberta ou fechada, então os status do fluxo viram labels,
configuradas por empresa em `sdlc.github_labels`:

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
a empresa definiu, que a issue está na coluna `github_status.approved` do quadro (com quadro) ou tem a label
`github_labels.approved` (sem quadro). Uma coluna ou uma label sozinha nunca deixa um card pronto.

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
de `tracker` e, quando as issues não estão no repositório do workflow, de `github.repo`. Um quadro pertence a uma
organização ou a um usuário, que o token do próprio job não lê: com `github.project`, o `JARVIS_PR_TOKEN` precisa da
permissão Projects do dono do quadro.

**O pull request cita o card com `Refs`.** Nunca `Closes #N`, `Fixes #N` ou `Resolves #N`: no merge, essas palavras
fecham a issue antes do deploy. O `validate_resume.py` reprova um texto de pull request com uma palavra de fechamento
seguida de uma referência de issue; o próprio fluxo fecha a issue no `close`.

## O intake num quadro do GitHub

O intake ([sdlc.md](sdlc.md#onde-um-card-começa-e-onde-as-pessoas-respondem)) trabalha no quadro da empresa quando os
cards dela são issues do GitHub:

```json
"sdlc": {
  "github_status": { "picked": "Planning", "approved": "Ready" },
  "intake": {
    "enabled": true,
    "approval": "comment",
    "approvers": { "maria-souza": "Maria Souza" },
    "rules": [ { "assignee": "me", "column": "Todo", "root": "C:/dev/shop" } ]
  }
}
```

- **O que é pego.** Uma regra diz o responsável (um login, ou `me` = a conta do token da empresa) e uma coluna do
  quadro. O quadro é o `github.project`; o `board` de uma regra, quando informado, tem de ser esse quadro, e `jql` não
  se aplica. Só issues abertas do repositório da empresa são pegas: uma issue de outro repositório no mesmo quadro
  receberia um `GH-<n>` que cita outro card. Um card pego vai para `github_status.picked`, quando definido.
- **Quem é lido.** Só os comentários de owners, members e collaborators do repositório. `intake.approvers` e
  `intake.responders` guardam logins do GitHub.
- **O prefixo é `/jarvis`.** No GitHub, `@jarvis` é a menção de um usuário com esse nome, que seria notificado num
  repositório público. `/jarvis ok` aprova, `/jarvis <resposta>` responde, `/jarvis retomar` tenta de novo. O
  `sdlc.intake.prefix` troca o prefixo.
- **Aprovação pela coluna** (`intake.approval = "column"`) lê na linha do tempo da issue quem moveu o card para
  `github_status.approved`; um movimento feito por um workflow do quadro não é aprovação. O GitHub registra esses
  movimentos só para o campo `Status` nativo do quadro, então esse modo precisa de `status_field` igual a `Status`.

## Testes de aceitação

Uma issue não aceita anexos. Para uma empresa que planeja no GitHub, o `publish_acceptance.py` só publica (ou atualiza)
o comentário com o resultado; o relatório HTML fica com os artefatos (`<artefatos>/Resume/<ID_Task>/acceptance_vN/`).

## O que não é suportado

- Jira e GitHub juntos para uma empresa, ou sincronizar cards entre os dois: uma empresa que usa os dois é configurada
  como duas empresas.
- Itens de rascunho de um quadro: um card é uma issue.
- Uma empresa sem credenciais próprias: não há alternativa via `GITHUB_TOKEN`, `GH_TOKEN` nem `gh auth token`.
- Anexos: uma issue não recebe anexos pela API.
- Iniciar o fluxo no momento em que uma issue é aberta ou movida: o intake busca as issues num agendamento, e um card
  também pode começar por um comando (`plan`), pela ponte do Slack ou por um `repository_dispatch`.
