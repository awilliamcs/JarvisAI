# Configurando o jarvis-sdlc: Jira + Slack + GitHub

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="sdlc.md">Como o jarvis-sdlc funciona</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <a href="../sdlc-setup.md">English</a> · <b>Português</b></p>

**Na Wiki** (em inglês). Quem pode aprovar, responder e comandar um card, e até onde cada credencial chega: [Security](https://github.com/awilliamcs/JarvisAI/wiki/Security); as regras por trás de cada configuração: [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide).

Este guia leva uma empresa do zero até o primeiro card rodando pelo `jarvis-sdlc`. O que é o fluxo e como ele se
comporta está em [sdlc.md](sdlc.md); este arquivo é só a configuração, na ordem que permite testar cada peça antes de
acrescentar a seguinte.

Faça a configuração inteira **uma vez por empresa**. Nada aqui é compartilhado entre empresas: cada uma tem a sua
conta do Jira, o seu app do Slack, os seus repositórios e os seus segredos.

**Nem toda peça é obrigatória.** A menor configuração que funciona é o Jira, o fluxo ligado e uma máquina com a
ferramenta de LLM (passos 1 e 4): os cards são coletados do quadro pelo intake (passo 9) e as pessoas respondem nos
comentários do card. O Slack (passos 3 e 7), um runner (passos 2, 5 e 6) e o painel central (passo 8) entram quando o
time quiser.

| Você quer | Passos |
| --- | --- |
| Cards coletados do Jira e desenvolvidos numa máquina, com a conversa no card | 1, 4, 9 |
| O mesmo, com o início e o fim de toda execução num canal do Slack | + 3 |
| As pessoas conduzindo o fluxo pela thread do Slack | + 7 (a ponte precisa de um endereço HTTPS) |
| O fluxo em runners em vez de uma máquina | + 2, 5, 6 |

**Índice**

<!-- toc -->

- [O que conversa com o quê](#o-que-conversa-com-o-quê)
- [O que você precisa antes de começar](#o-que-você-precisa-antes-de-começar)
- [Passo 1 - Jira](#passo-1---jira)
- [Passo 2 - Repositório de artefatos](#passo-2---repositório-de-artefatos)
- [Passo 3 - App do Slack](#passo-3---app-do-slack)
- [Passo 4 - Ligar o fluxo e testar na sua máquina](#passo-4---ligar-o-fluxo-e-testar-na-sua-máquina)
- [Passo 5 - GitHub: tokens, workflows, variáveis e segredos](#passo-5---github-tokens-workflows-variáveis-e-segredos)
- [Passo 6 - Primeira execução no runner, à mão](#passo-6---primeira-execução-no-runner-à-mão)
- [Passo 7 - Ponte do Slack](#passo-7---ponte-do-slack)
- [Passo 8 - Painel central (opcional)](#passo-8---painel-central-opcional)
- [Passo 9 - Intake: cards coletados do quadro](#passo-9---intake-cards-coletados-do-quadro)
- [O primeiro card, de ponta a ponta](#o-primeiro-card-de-ponta-a-ponta)
- [Onde vai cada credencial](#onde-vai-cada-credencial)
- [Solução de problemas](#solução-de-problemas)
- [Lista de segurança](#lista-de-segurança)

<!-- /toc -->

<!-- steps -->

<p align="center"><sub>
<a href="#passo-1---jira"><b>1</b> Jira</a> →
<a href="#passo-2---repositório-de-artefatos"><b>2</b> Repositório de artefatos</a> →
<a href="#passo-3---app-do-slack"><b>3</b> App do Slack</a> →
<a href="#passo-4---ligar-o-fluxo-e-testar-na-sua-máquina"><b>4</b> Ligar o fluxo</a> →
<a href="#passo-5---github-tokens-workflows-variáveis-e-segredos"><b>5</b> GitHub</a> →
<a href="#passo-6---primeira-execução-no-runner-à-mão"><b>6</b> Primeira execução no runner</a> →
<a href="#passo-7---ponte-do-slack"><b>7</b> Ponte do Slack</a> →
<a href="#passo-8---painel-central-opcional"><b>8</b> Painel central</a> →
<a href="#passo-9---intake-cards-coletados-do-quadro"><b>9</b> Intake</a>
</sub></p>

<!-- /steps -->

## O que conversa com o quê

<p align="center">
  <img src="../assets/sdlc-integrations.pt-BR.png" alt="jarvis-sdlc: o que conversa com o quê" width="880">
  <br><sub><em>jarvis-sdlc: o que conversa com o quê</em></sub>
</p>

| Peça | Para que serve | Onde roda |
| --- | --- | --- |
| Jira | Origem do card; recebe comentários e mudanças de status | Jira Cloud da empresa |
| Intake | Coleta os cards do quadro (quadro, responsável e coluna) e lê as respostas escritas neles | A máquina que roda o Jarvis, num agendamento, ou um runner |
| App do Slack | Opcional: a thread em que as pessoas planejam e aprovam; mensagem de início e de fim de toda execução | Workspace da empresa |
| Ponte do Slack | Opcional: transforma menções ao bot em pedidos ao workflow; confere quem aprovou | Um servidor pequeno que você hospeda (HTTPS) |
| Repositório de código | Onde os workflows rodam, a branch é enviada e o pull request é aberto | GitHub |
| Repositório de artefatos | Leva spec, plano, tasks e o estado de cada card de um job para o seguinte | GitHub (privado) |
| Ferramenta de LLM | Executa cada etapa | Instalada pelo workflow no runner |
| Painel central | Opcional: uma página com todos os cards | Um servidor pequeno que você hospeda |

<p align="right"><a href="#top">↑ topo</a></p>

## O que você precisa antes de começar

| # | Item | Quem costuma fornecer |
| --- | --- | --- |
| 1 | Uma **conta de serviço** do Jira da empresa (e-mail + API token) que leia o projeto, comente e mova cards | Admin do Jira |
| 2 | Os nomes exatos de cinco status do quadro: aprovado, em andamento, em revisão, bloqueado, concluído | Quem cuida do quadro |
| 3 | Opcional: um app do Slack no workspace da empresa e o canal em que os cards serão discutidos | Admin do Slack |
| 4 | As pessoas que podem aprovar um card: o nome de cada uma, mais o id de usuário do Slack (ponte) ou o id de conta da Atlassian (intake) | Tech lead |
| 5 | O repositório de código, com permissão para adicionar workflows, variáveis e segredos | Admin do repositório |
| 6 | Um repositório **privado** vazio para os artefatos | Admin do repositório |
| 7 | Um token do GitHub (GitHub App ou fine-grained) para o pull request e o repositório de artefatos | Admin do repositório |
| 8 | Credenciais dos provedores de LLM, por prioridade: no máximo uma assinatura e uma chave de API por provedor (Claude, Codex, Gemini, DeepSeek...) | Quem gerencia as contas |
| 9 | Só com a ponte do Slack ou um painel compartilhado: um host com HTTPS (ou um túnel até a máquina) | Infraestrutura |
| 10 | O repositório do Jarvis IA acessível pelo runner | Admin do repositório |

<p align="right"><a href="#top">↑ topo</a></p>

## Passo 1 - Jira

**Cards no GitHub Issues?** Pule este passo. Configure a empresa com `"tracker": "github"` e o bloco `github`
(`python setups/setup.py --company acme --tracker github --github-repo owner/nome`); o token é o token do GitHub do
passo 5, que então também precisa de **Issues** leitura/escrita no repositório das issues. Com um quadro do GitHub
Projects (`--github-project <URL do quadro>`), os status são as colunas dele (`sdlc.github_status` em vez de
`sdlc.jira_status`) e o token também precisa da permissão **Projects** do dono do quadro; sem quadro, eles viram labels
(`sdlc.github_labels`). Detalhes: [github-issues.md](github-issues.md).

1. Crie o API token da conta de serviço em <https://id.atlassian.com/manage-profile/security/api-tokens>, logado
   **como a conta de serviço**.
2. Confirme que o quadro tem os cinco status e que o workflow do projeto permite as transições que o fluxo faz:
   aprovado → em andamento → em revisão → concluído, e qualquer um deles → bloqueado.
3. Preencha a empresa no arquivo de uso (`jarvis.config.json`):

```json
{
  "id": "acme",
  "jira": { "enabled": true, "base_url": "https://acme.atlassian.net", "email": "jarvis-bot@acme.com", "token": "", "store_token": false },
  "sdlc": {
    "jira_status": { "approved": "Aprovado", "in_progress": "Em andamento", "in_review": "Em revisão", "blocked": "Bloqueado", "done": "Concluído" }
  }
}
```

4. Coloque o token na variável `JIRA_API_TOKEN_ACME` (id da empresa em maiúsculas) e teste:

```bash
python scripts/jira_client.py --company acme get ABC-123          # lê o card
python scripts/jira_client.py --company acme transitions ABC-123  # as transições disponíveis a partir de onde ele está
```

Um nome de status que não corresponde a nenhuma transição disponível é registrado nos eventos do card (`jira_error`)
e o fluxo segue sem mover o card; um `jira_status` deixado em `null` significa "não mova o card nesse ponto".

**O que um card precisa** para passar pelo fluxo: descrição com critérios de aceite (uma seção "Critérios de aceite"
/ "Acceptance criteria", um Dado/Quando/Então, ou uma lista de verificação) e, no momento em que o desenvolvimento
começa, o status configurado como `approved`.

<p align="right"><a href="#top">↑ topo</a></p>

## Passo 2 - Repositório de artefatos

Crie um repositório privado vazio (por exemplo `acme-org/acme-jarvis-artifacts`) e informe-o na empresa:

```json
"sdlc": { "artifacts_repo": "https://github.com/acme-org/acme-jarvis-artifacts.git" }
```

Cada job clona esse repositório no início e envia no fim. Sem ele, um card planejado num job não pode ser desenvolvido
no seguinte, porque os runners não guardam nada. As especificações da empresa estão nesse repositório: mantenha-o privado e dê escrita só ao
token do passo 5.

<p align="right"><a href="#top">↑ topo</a></p>

## Passo 3 - App do Slack

Opcional. Sem o Slack, cada parada de um card que precisa de uma pessoa é escrita como um comentário no card, e as
pessoas respondem lá (passo 9); pule para o passo 4.

1. Crie um app em <https://api.slack.com/apps> ("From scratch") no workspace da empresa.
2. **OAuth & Permissions** → escopos do bot: `chat:write` e `app_mentions:read`. Instale o app e copie o token do bot
   (`xoxb-...`).
3. **Basic Information** → copie o **Signing Secret** (usado pela ponte no passo 7).
4. Convide o bot para o canal (`/invite @jarvis`) e copie o **id do canal** (detalhes do canal → fim da janela;
   começa com `C`).
5. Configure e teste:

```json
"sdlc": { "slack": { "enabled": null, "channel": "C0123456789", "token": null, "webhook": null } }
```

```bash
export JARVIS_SLACK_TOKEN_ACME=xoxb-...
python scripts/slack_notify.py check --company acme
```

Com o Slack configurado, toda execução de um card publica mensagem de início e de fim. `"enabled": false` desliga sem
remover a configuração (o `check` então responde `result=DISABLED`); desligado ou não configurado, as paradas vão para
comentários no card. Um incoming webhook (`sdlc.slack.webhook`) também funciona, mas não responde em thread - cada
mensagem vira uma nova no canal - e a ponte precisa do token do bot de qualquer forma.

<p align="right"><a href="#top">↑ topo</a></p>

## Passo 4 - Ligar o fluxo e testar na sua máquina

Complete o bloco `sdlc`:

```json
"sdlc": {
  "enabled": true,
  "approvers": ["Maria Silva", "João Lima"],
  "attempts": 3,
  "run_decisions": null,
  "plan": { "max_questions": null },
  "artifacts_repo": "https://github.com/acme-org/acme-jarvis-artifacts.git",
  "branch": "feature/{key}",
  "worktree": { "enabled": null, "dir": null },
  "pr": { "enabled": true, "base": "main", "draft": false, "token": null },
  "slack": { "enabled": null, "channel": "C0123456789", "token": null, "webhook": null },
  "review": { "max_rounds": 3, "blocking": ["High"], "independent_tool": null },
  "jira_status": { "picked": null, "approved": "Aprovado", "in_progress": "Em andamento", "in_review": "Em revisão", "blocked": "Bloqueado", "done": "Concluído" }
}
```

`approvers` guarda os nomes exatamente como serão escritos na aprovação. Lista vazia não aprova ninguém.
`run_decisions` (`null` = `autonomous`) diz quem decide o que o desenvolvimento precisa depois do OK: a própria
execução, seguindo a resposta recomendada e registrando cada decisão no pull request e no card, ou (`ask`) uma pessoa,
numa parada do card. `plan.max_questions` (`null` = 4) é quantas perguntas uma parada do planejamento pode levar.
`worktree.enabled: true` roda cada card numa worktree própria, para vários cards na mesma máquina (runner self-hosted
ou a sua), e `review.independent_tool: true` tira a revisão dos provedores que escreveram o código - os dois explicados
em [sdlc.md](sdlc.md#ferramentas-e-provedores-de-llm).

Depois, dentro de um clone do repositório de código, com a ferramenta de LLM instalada e logada na sua máquina:

```bash
# só o planejamento: o orquestrador não envia nada ao Slack, não move nem comenta o card e não usa o repositório de artefatos
python <jarvis>/scripts/sdlc_run.py plan ABC-123 --company acme --root . --offline
python <jarvis>/scripts/sdlc_run.py status ABC-123 --company acme --root . --json
```

A primeira etapa ainda lê o card no Jira, então mantenha `JIRA_API_TOKEN_ACME` definida. O planejamento termina em
`AWAITING_APPROVAL` ou em `NEEDS_INPUT` com uma pergunta; responda com `sdlc_run.py answer ... --text "..."`. Essa
execução consome tokens da ferramenta de LLM - use um card pequeno.

<p align="right"><a href="#top">↑ topo</a></p>

## Passo 5 - GitHub: tokens, workflows, variáveis e segredos

**Tokens.** Crie-os a partir de uma conta de serviço ou de um GitHub App da empresa, nunca de uma conta pessoal.

| Token | Permissões | Usado como |
| --- | --- | --- |
| Pull request e artefatos | Fine-grained ou GitHub App: **Contents** e **Pull requests** leitura/escrita no repositório de código; **Contents** leitura/escrita no repositório de artefatos; com cards no GitHub Issues, também **Issues** leitura/escrita no repositório das issues | segredo `JARVIS_PR_TOKEN` |
| Dispatch (para a ponte) | Fine-grained: **Contents** leitura/escrita só no repositório de código | `GITHUB_DISPATCH_TOKEN` da ponte |
| Jarvis IA (só se o repositório dele for privado) | **Contents** leitura no repositório do Jarvis IA | segredo `JARVIS_REPO_TOKEN` |

**Workflows.** A partir de um clone do Jarvis IA:

```bash
python setups/github/install.py --repo <caminho do repositório de código> --dry-run   # mostra o que seria gravado
python setups/github/install.py --repo <caminho do repositório de código>
```

Faça o commit dos cinco arquivos gravados em `.github/workflows/` na branch padrão do repositório de código. O
agendado que coleta os cards (`jarvis-sdlc-intake`) fica desligado até a variável `JARVIS_INTAKE` ser `true` (passo 9).

**Variáveis do repositório** (Settings → Secrets and variables → Actions → Variables):

| Variável | Valor |
| --- | --- |
| `JARVIS_COMPANY` | `acme` |
| `JARVIS_REPO` | `dono/nome` do repositório do Jarvis IA |
| `JARVIS_CONFIG_JSON` | O arquivo de uso como texto, **sem nenhum segredo**: mantenha `token`, `api_key`, `subscription` como `null`. A `agents.order` dá a prioridade dos provedores ([sdlc.md](sdlc.md#ferramentas-e-provedores-de-llm)) |
| `JARVIS_TOOL` | Opcional: provedor colocado em primeiro na ordem (padrão: `agents.default`, senão o primeiro da `agents.order`, senão `claude`) |
| `JARVIS_REF`, `JARVIS_RUNNER`, `JARVIS_TOOL_INSTALL`, `JARVIS_BRANCH_PREFIX`, `JARVIS_CLOSE_ON_MERGE` | Opcionais - veja [setups/github/README.pt-BR.md](../../setups/github/README.pt-BR.md) |

O `JARVIS_CONFIG_JSON` precisa, para a empresa, de: `jira.base_url`, `jira.email` e o bloco `sdlc` do passo 4. Os
valores de `artifacts.dir` são trocados por um diretório do runner. Uma empresa cujos cards são issues do GitHub
precisa de `tracker` no lugar dos valores do `jira` e, quando as issues não estão no repositório do workflow, de
`github.repo`.

Os workflows têm `issues: write`, então sem `JARVIS_PR_TOKEN` o token do próprio job consegue pôr label, comentar e
fechar uma issue do mesmo repositório; uma issue de outro repositório precisa do `JARVIS_PR_TOKEN` com Issues nele.

**Segredos do repositório:**

| Segredo | Valor |
| --- | --- |
| `JARVIS_JIRA_TOKEN` | API token da conta de serviço do Jira (passo 1); dispensável quando os cards são issues do GitHub |
| `JARVIS_SLACK_TOKEN` | Token do bot do app do Slack (passo 3); dispensável sem Slack |
| `JARVIS_PR_TOKEN` | Token do pull request, do CI dele (leitura de checks e de commit statuses) e do repositório de artefatos |
| `JARVIS_AGENT_KEYS` | Credenciais dos provedores de LLM, um objeto JSON: `{"claude": {"subscription": "...", "api_key": "..."}, "codex": {"api_key": "..."}, "deepseek": {"api_key": "..."}}`. No máximo uma assinatura e uma chave de API por provedor; as chaves de API só são usadas quando todas as assinaturas estão no limite |
| `JARVIS_REPO_TOKEN` | Só quando o repositório do Jarvis IA é privado |
| `JARVIS_DASHBOARD_TOKEN` | Só com o painel central (passo 8) |
| `JARVIS_TEST_SECRETS` | Só com testes de aceitação: um objeto JSON `{"<NOME>": "<valor>"}` com os segredos que o arquivo de testes da empresa nomeia. O arquivo de testes viaja no repositório de artefatos (um `tests.file` relativo é procurado lá no runner) |
| `JARVIS_MEMORY_TOKEN` | Só com ai-memory em modo remoto ([memory.md](memory.md)): o token do servidor da empresa |

No Claude Code, o token de assinatura é criado com `claude setup-token`, logado como a conta da empresa. No Copilot é um
personal access token fine-grained com a permissão "Copilot Requests". Codex (ChatGPT), Gemini e DeepSeek rodam num
runner só com chave de API: as assinaturas do Codex e do Gemini são um login guardado na máquina, e o DeepSeek não tem
assinatura. Para execuções sem supervisão os provedores recomendam chaves de API ou contas de serviço - confira os termos
de cada assinatura antes de usá-la num runner. Detalhes por ferramenta:
[setups/github/README.pt-BR.md](../../setups/github/README.pt-BR.md).

**Proteção de branch.** Proteja a branch padrão (pull request obrigatório, pelo menos uma revisão humana). O fluxo
nunca faz merge nem escreve em `main`/`master`, e isso garante que nenhuma outra automação faça. Preencha o
`pr.owners` e o `pr.account` da empresa, para que um token ou um remoto de outra conta pare o card.

<p align="right"><a href="#top">↑ topo</a></p>

## Passo 6 - Primeira execução no runner, à mão

No repositório de código: Actions → **jarvis-sdlc** → Run workflow → comando `plan`, chave `ABC-123`.

Espere, em ordem: mensagem de início no canal do Slack; o job rodando as etapas; mensagem de fim na mesma thread
("planejamento concluído, aguardando o OK de um aprovador", ou a pergunta); um commit no repositório de artefatos; job
verde. Sem o Slack, o fim é um comentário no card que começa com `[jarvis-sdlc]`. Job vermelho significa etapa que
falhou ou erro de configuração - o motivo está nas últimas linhas do passo e na mensagem do Slack (ou no comentário do
card).

<p align="right"><a href="#top">↑ topo</a></p>

## Passo 7 - Ponte do Slack

Opcional. A ponte é o que permite às pessoas conduzir o fluxo pela thread, e o card segue no momento em que alguém
responde; sem ela, as pessoas respondem no card e o intake lê a resposta na execução seguinte (passo 9). Guia completo:
[setups/slack/README.pt-BR.md](../../setups/slack/README.pt-BR.md).

```bash
cp setups/slack/config.example.json bridge.json     # fora do repositório; dentro de setups/slack/ ele é ignorado pelo .gitignore
export SLACK_SIGNING_SECRET=...  SLACK_BOT_TOKEN=xoxb-...  GITHUB_DISPATCH_TOKEN=...
python setups/slack/bridge.py --config bridge.json --check
python setups/slack/bridge.py --config bridge.json --host 127.0.0.1 --port 8790
```

```json
{
  "company": "acme",
  "repository": "acme-org/acme-app",
  "channel": "C0123456789",
  "approvers": { "U0AAAAAAAA": "Maria Silva", "U0BBBBBBBB": "João Lima" },
  "language": "pt-BR"
}
```

- Os nomes em `approvers` precisam ser os mesmos de `sdlc.approvers`; as chaves são **ids de usuário** do Slack
  (perfil → ⋮ → Copiar ID do membro). O OK só vale quando vem de um desses ids.
- Publique o serviço atrás de um proxy reverso com TLS e, no app do Slack, configure **Event Subscriptions** → URL
  `https://<host>/slack/events`, assinando o evento de bot `app_mention`.

<p align="right"><a href="#top">↑ topo</a></p>

## Passo 8 - Painel central (opcional)

Uma página com todos os cards e a etapa de cada um, para os cards que rodaram em runners. Guia:
[setups/dashboard/README.pt-BR.md](../../setups/dashboard/README.pt-BR.md). Em resumo: rode `scripts/sdlc_dashboard.py` com
`JARVIS_DASHBOARD_TOKEN`, acrescente `"dashboard": {"url": "https://..."}` à configuração (e ao `JARVIS_CONFIG_JSON`)
e crie o segredo `JARVIS_DASHBOARD_TOKEN`.

Para um painel na máquina que roda os cards, aberto pelas pessoas por um túnel, informe os dois endereços:
`"dashboard": {"url": "http://127.0.0.1:8770", "public_url": "https://<endereço do túnel>"}`. As execuções enviam para
a `url`; os links das mensagens do Slack e dos avisos no card usam a `public_url`.

<p align="right"><a href="#top">↑ topo</a></p>

## Passo 9 - Intake: cards coletados do quadro

Opcional, e o jeito usual de trabalhar sem a ponte do Slack. O intake coleta os cards que atendem
às regras da empresa e lê as respostas que as pessoas escrevem nos cards que pararam. Ele funciona por consulta (pull):
o Jira nunca chama a máquina, então nenhuma porta é aberta. Como ele se comporta:
[sdlc.md](sdlc.md#onde-um-card-começa-e-onde-as-pessoas-respondem).

**Cards no GitHub Issues?** O intake lê o quadro do GitHub Projects da empresa: uma regra diz só o responsável (um
login, ou `me`) e a coluna, os aprovadores são logins do GitHub e o prefixo é `/jarvis`. Configure pelo
[github-issues.md](github-issues.md#o-intake-num-quadro-do-github) e pule o item 1 abaixo.

1. Descubra o que as regras precisam - o quadro, as colunas dele e as contas:

```bash
python scripts/jira_client.py --company acme board "https://acme.atlassian.net/jira/software/projects/ABC/boards/12"
python scripts/jira_client.py --company acme user me                    # a conta do token da empresa
python scripts/jira_client.py --company acme user maria@acme.com        # o id de conta de um aprovador
```

2. Configure a empresa. Um card só é coletado quando está nesse quadro, atribuído a essa pessoa e nessa coluna:

```json
"sdlc": {
  "intake": {
    "enabled": true, "max_per_run": 1, "prefix": "@jarvis", "approval": "comment",
    "responders": [],
    "approvers": { "712020:1a2b3c4d-0000-0000-0000-000000000000": "Maria Silva" },
    "rules": [
      { "board": "https://acme.atlassian.net/jira/software/projects/ABC/boards/12", "assignee": "me",
        "column": "Pronto para o Jarvis", "jql": null, "root": "C:/repos/acme-app" }
    ]
  },
  "jira_status": { "picked": "Em análise" }
}
```

| Propriedade | Significado |
| --- | --- |
| `rules[].board` | URL do quadro, copiada do navegador |
| `rules[].assignee` | A quem o card precisa estar atribuído: um e-mail, um id de conta, ou `me` (a conta do token do Jira da empresa) |
| `rules[].column` | Nome da coluna do quadro de onde os cards são coletados |
| `rules[].jql` | Filtro a mais, opcional, por exemplo `labels = jarvis` |
| `rules[].root` | Pasta local do repositório em que esses cards são desenvolvidos (num runner, o checkout é usado) |
| `approval` | `comment`: um aprovador comenta `@jarvis ok`. `column`: um aprovador move o card para `jira_status.approved` |
| `approvers` | Id de conta da Atlassian de cada aprovador → o nome como em `sdlc.approvers` |
| `responders` | Ids de conta que podem responder a uma pergunta; vazio = qualquer pessoa que consiga comentar no card |
| `jira_status.picked` | Status para o qual um card vai quando o planejamento dele começa, para que saia da coluna de onde foi coletado |

3. Veja o que ele faria e depois agende:

```bash
python scripts/sdlc_run.py intake --company acme --dry-run
```

| Onde | Como |
| --- | --- |
| Uma máquina Windows | `powershell -ExecutionPolicy Bypass -File setups\windows\schedule-intake.ps1` cria uma tarefa, a cada 5 minutos, para todas as empresas com o intake ligado (`-Minutes`, `-Status`, `-DryRun`, `-Remove`). Ela roda como o usuário logado, com os tokens e o login de LLM desse usuário, e grava em `%LOCALAPPDATA%\Jarvis\intake\intake.log` |
| Um runner | Defina a variável do repositório `JARVIS_INTAKE` como `true`: o `jarvis-sdlc-intake` roda a cada 10 minutos. Num runner hospedado cada execução gasta minutos do Actions mesmo sem card - prefira um runner self-hosted ou a regra do Jira abaixo |
| Na hora, a partir do Jira | Uma regra de automação ("issue transitioned" para a coluna, ou "issue commented") com a ação **Send web request**: `POST https://api.github.com/repos/<owner>/<repo>/dispatches`, cabeçalhos `Authorization: Bearer <token de dispatch>` e `Accept: application/vnd.github+json`, corpo `{"event_type": "jarvis-sdlc", "client_payload": {"command": "intake", "key": "{{issue.key}}"}}`. O workflow confere esse card contra as mesmas regras |

No card, as pessoas então escrevem:

| Para | Comentário |
| --- | --- |
| Responder a uma pergunta | `@jarvis <a resposta>` |
| Aceitar um resultado como está, numa parada com escolha | `@jarvis prosseguir` (ou `@jarvis proceed`) |
| Aprovar o planejamento (`approval: "comment"`) | `@jarvis ok` |
| Planejar de novo | `@jarvis replanejar` (ou `@jarvis replan`) |
| Tentar de novo depois de uma falha | `@jarvis retomar` (ou `@jarvis resume`) |

<p align="right"><a href="#top">↑ topo</a></p>

## O primeiro card, de ponta a ponta

| # | Quem | Faz | O que você vê |
| --- | --- | --- | --- |
| 1 | Pessoa | Escreve `@jarvis plan ABC-123` no canal | A ponte responde numa thread; o workflow começa; mensagem de início |
| 2 | Fluxo | Constitution, Specify, Plan | Uma pergunta na thread, ou "aguardando o OK de um aprovador" |
| 3 | Pessoa | Responde com `@jarvis <resposta>` (quantas vezes houver pergunta) | O planejamento continua |
| 4 | Aprovador | Lê a spec e o plano no repositório de artefatos e escreve `@jarvis ok` | Card → aprovado, depois em andamento; o desenvolvimento começa |
| 5 | Fluxo | Tasks, Execute, Validation, push, Entrega, CI | Commits em `feature/ABC-123`; pull request aberto como rascunho e marcado como pronto quando o CI dele fica verde; card → em revisão |
| 6 | Fluxo | Rodadas de revisão por agentes, com correções | Um comentário por rodada no pull request |
| 7 | Pessoa | Revisa e faz o merge do pull request | - |
| 8 | Pipeline ou pessoa | Roda o `jarvis-sdlc-close` depois da publicação | Card → concluído; mensagem de encerramento na thread |

Uma parada no meio (pergunta depois da aprovação, achado bloqueante, todas as assinaturas e chaves no limite) é sempre
informada na thread, e o card vai para o status `blocked` quando o fluxo precisa de uma pessoa.

**Sem o Slack**, o mesmo card: (1) ele é movido para a coluna da regra, atribuído à conta da regra, e o intake o
coleta; (2-3) cada pergunta é um comentário no card, respondida com um comentário `@jarvis <resposta>`; (4) o aprovador
comenta `@jarvis ok` (ou move o card para o status aprovado); (5-8) como acima, com as paradas avisadas no card em vez
de na thread.

<p align="right"><a href="#top">↑ topo</a></p>

## Onde vai cada credencial

| Credencial | Na sua máquina (teste local) | No runner (segredo do GitHub) | Na ponte |
| --- | --- | --- | --- |
| API token do Jira | `JIRA_API_TOKEN_<ID>` | `JARVIS_JIRA_TOKEN` | - |
| Token do bot do Slack | `JARVIS_SLACK_TOKEN_<ID>` | `JARVIS_SLACK_TOKEN` | `SLACK_BOT_TOKEN` |
| Signing secret do Slack | - | - | `SLACK_SIGNING_SECRET` |
| Token do GitHub do pull request / artefatos | `JARVIS_GITHUB_TOKEN_<ID>` | `JARVIS_PR_TOKEN` | - |
| Token de dispatch do GitHub | - | - | `GITHUB_DISPATCH_TOKEN` |
| Assinatura de LLM de um provedor | o login da própria ferramenta, ou `JARVIS_AGENT_<PROVEDOR>_SUBSCRIPTION` | `JARVIS_AGENT_KEYS` | - |
| Chave de API de LLM de um provedor | `JARVIS_AGENT_<PROVEDOR>_API_KEY` | `JARVIS_AGENT_KEYS` | - |
| Token do painel | `JARVIS_DASHBOARD_TOKEN` | `JARVIS_DASHBOARD_TOKEN` | - |
| Token do ai-memory | `JARVIS_MEMORY_TOKEN_<ID>` | `JARVIS_MEMORY_TOKEN` | - |

<p align="right"><a href="#top">↑ topo</a></p>

## Solução de problemas

| Sintoma | Causa | O que fazer |
| --- | --- | --- |
| Nada chega ao Slack | Sem canal ou sem token, ou `sdlc.slack.enabled` é `false`: as paradas estão indo para comentários no card | Passo 3; `slack_notify.py check --company <id>` |
| O intake não coleta nada | Falta ao card um dos três critérios, ele já rodou, ou `sdlc.intake.enabled` não é `true` | `sdlc_run.py intake --company <id> --dry-run`; `jira_client.py --company <id> board <URL> --column "<nome>" --assignee me` lista o que a regra enxerga |
| `sdlc.intake.rules[N] has no ...` ou `the board has no column '...'` | Uma regra incompleta, ou um nome de coluna que não está no quadro | Preencha quadro, responsável e coluna; `jira_client.py --company <id> board <URL>` imprime as colunas |
| Um comentário `@jarvis ok` não faz nada, ou o card responde que a pessoa não é um aprovador | O id de conta do autor não está em `sdlc.intake.approvers`, ou o nome dele não está em `sdlc.approvers` | `jira_client.py --company <id> user <e-mail>`; acrescente o id com o mesmo nome de `approvers` |
| Uma resposta no card não é lida | Ela não começa com o prefixo, foi escrita antes da parada, ou o intake ainda não rodou | Comece o comentário com `@jarvis`; `schedule-intake.ps1 -Status` mostra a última execução e o log |
| `status=AWAITING_APPROVAL ... stop=card-not-ready` no `run` | Falta aprovação, aprovador fora da lista, sem critérios de aceite, ou card fora do status aprovado | Os motivos são impressos e avisados na thread (ou no card, sem Slack); `card_ready.py <CHAVE> --company <id>` repete a checagem. Com o intake, `@jarvis retomar` roda de novo depois de corrigir o card |
| `result=REFUSED` no `approve` | O nome não está em `sdlc.approvers` ou a referência está vazia | Corrija a lista ou os nomes da ponte (precisam ser iguais) |
| A ponte responde "somente um aprovador pode dar o OK" | O id de usuário do Slack não está em `approvers` do `bridge.json` | Acrescente o id |
| O Slack mostra "Your URL didn't respond" | A ponte não está acessível, ou o signing secret está errado | `GET /healthz`; confira `SLACK_SIGNING_SECRET` |
| O job termina com `stop=artifacts-sync` | O token não lê ou não grava no repositório de artefatos | `JARVIS_PR_TOKEN` com Contents leitura/escrita nele |
| `limit=true`, código de saída 12 | Todas as assinaturas e chaves de API da `agents.order` atingiram o limite de uso | Nada: o `jarvis-sdlc-retry` retoma o card (duas vezes por hora). Se for frequente, acrescente uma chave de API ou outro provedor à ordem |
| O card para com `agents.tools.<id>.credentials ... is no longer read` | Uma configuração anterior à 2.12, com lista de tokens | Mova um token para `agents.tools.<id>.subscription` e remova `credentials` (uma conta por provedor) |
| Pull request aberto, mas os checks dele não rodam | Foi aberto com o token do próprio job | Defina `JARVIS_PR_TOKEN` |
| O card para com `ci-red`, `ci-pending` ou `ci-none` | O CI do commit publicado falhou depois de `ci.max_rounds` rodadas de correção, ainda está rodando depois de `ci.timeout_s` (esses dois só com `run_decisions: ask`; no autônomo, o pull request é entregue como rascunho), ou não existe com `ci.required` | Responda na thread: "prosseguir" (ou "proceed") entrega o pull request como está; qualquer outra resposta dá mais uma rodada |
| O card para com `push-protected`, `push-rejected`, `push-moved` ou `push-blocked` | O push foi recusado: branch protegida, recusa do remoto, branch remota com commits de outra pessoa, ou repositório sem condição de ser publicado | Corrija o que a pergunta aponta e responda qualquer coisa: o push roda de novo. Nenhuma resposta publica em branch protegida nem força um push |
| O card para com `review-rounds` | A última rodada de revisão ainda tem achado bloqueante (só com `run_decisions: ask`) | Responda "prosseguir" (ou "proceed") para encerrar a revisão com os achados em aberto (listados no pull request e no card), ou qualquer outra coisa para mais uma rodada |
| O card para com `base-conflict` | A branch conflita com a base do pull request (só com `run_decisions: ask`) | Traga a base para a branch do card (merge ou rebase) e responda, ou responda "prosseguir" (ou "proceed") para publicar como está |
| O `ci_status.py` termina com `NO_TOKEN` | Nenhum token do GitHub para a empresa | `JARVIS_GITHUB_TOKEN_<ID>` localmente, `JARVIS_PR_TOKEN` no runner, ou `gh auth login` na máquina de um desenvolvedor |
| O card não muda de status | Nome do status diferente do quadro, ou transição não permitida a partir do status atual | `jira_client.py ... transitions <CHAVE>` |
| A issue do GitHub continua com a label ou não é fechada | O token não tem Issues escrita no repositório das issues (403), ou as issues estão num repositório diferente do workflow | `JARVIS_PR_TOKEN` com Issues leitura/escrita nele; `github_issues_client.py --company <id> get <CHAVE>` mostra o erro |
| O card falha com `autonomy-loop` | Depois do OK, uma etapa continuou perguntando depois de 3 perguntas respondidas com a recomendação | A pergunta está no erro do card; as decisões já tomadas estão no comentário "[jarvis-sdlc] Decisões autônomas". Resolva a pergunta no card (ou nas Decisões de Desenvolvimento) e rode o card de novo a partir dessa etapa (`--from`) |
| O pull request ficou como rascunho com o CI verde | Uma decisão autônoma deixou algo em aberto (os testes de aceitação, o CI, um conflito, um achado de guardrail) | A seção "Decisões autônomas" do pull request e o comentário no card dizem o quê; uma pessoa decide e o marca como pronto |
| Uma resposta na thread termina o job com erro de uso | O card não estava esperando resposta | Respostas só são aceitas em `NEEDS_INPUT` |

<p align="right"><a href="#top">↑ topo</a></p>

## Lista de segurança

- [ ] Contas de serviço no Jira e no GitHub; nenhum token pessoal em lugar algum.
- [ ] Nenhum segredo no `JARVIS_CONFIG_JSON`, no `bridge.json` nem em arquivo versionado.
- [ ] O token de dispatch existe só na ponte (e na regra de automação do Jira, quando uma inicia o intake): quem
      consegue enviar um `repository_dispatch` consegue registrar uma aprovação.
- [ ] `approvers` revisado pelo tech lead, em todos os lugares (`sdlc.approvers`, a ponte e `sdlc.intake.approvers`).
- [ ] Com o intake: as regras nomeiam um quadro, um responsável e uma coluna; quem consegue atribuir um card a essa
      conta e movê-lo para essa coluna consegue iniciar um planejamento (nunca um desenvolvimento - esse precisa do OK
      de um aprovador).
- [ ] Branch padrão protegida, com revisão humana obrigatória.
- [ ] Repositório de artefatos privado, e escrito só por quem pode escolher o que o runner executa: o arquivo de
      testes que viaja nele nomeia comandos de shell (`up`, `seed`, `down`) que rodam com os segredos do job.
- [ ] Com o intake num quadro em que muita gente escreve: `sdlc.intake.responders` definido, porque uma resposta
      chega a todas as etapas seguintes.
- [ ] Ponte e painel atrás de TLS; um painel atrás de proxy ou túnel sobe com `--trust-proxy` e com token de leitura.
- [ ] Um conjunto de tudo isso por empresa.
