# jarvis-sdlc no GitHub Actions

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../../documents/pt-BR/sdlc.md">Como o jarvis-sdlc funciona</a> · <a href="../../documents/pt-BR/sdlc-setup.md">Guia de configuração</a> · <a href="README.md">English</a> · <b>Português</b></p>

Quatro workflows levam um card (um card do Jira, ou uma issue do GitHub para uma empresa com `tracker: "github"`) pelo fluxo num runner. Eles são instalados no **repositório de código** da empresa, um repositório por empresa:

```bash
python setups/github/install.py --repo <caminho do repositório de código>
```

| Workflow | Roda quando | O que faz |
| --- | --- | --- |
| `jarvis-sdlc.yml` | `repository_dispatch` do tipo `jarvis-sdlc`, ou à mão | Um comando do fluxo para um card: `plan`, `answer`, `approve`, `run`, `resume`, `review`, `close` |
| `jarvis-sdlc-retry.yml` | Duas vezes por hora | Retoma os cards que pararam porque não havia credencial disponível |
| `jarvis-sdlc-close.yml` | Chamado pelo pipeline de deploy, à mão, ou no merge do pull request do card | Card para o status final e mensagem na thread |
| `jarvis-sdlc-test.yml` | Chamado ou à mão | Guarda o lugar dos testes automatizados do card (jarvis-test, ainda não disponível); não roda nada |

Por padrão um `approve` segue para o `run`, e um `run` que termina segue para o `review`, no mesmo job. O fluxo abre o pull request e nunca faz o merge.

**Índice**

<!-- toc -->

- [Iniciando um comando](#iniciando-um-comando)
- [Variáveis do repositório](#variáveis-do-repositório)
- [Segredos do repositório](#segredos-do-repositório)
- [O que deixa o job vermelho](#o-que-deixa-o-job-vermelho)
- [Com o Copilot](#com-o-copilot)
- [Com o Antigravity](#com-o-antigravity)
- [Com o Codex](#com-o-codex)

<!-- /toc -->

## Iniciando um comando

```bash
curl -X POST https://api.github.com/repos/<dono>/<repo>/dispatches \
  -H "Authorization: Bearer <token com acesso ao repositório>" \
  -H "Accept: application/vnd.github+json" \
  -d '{"event_type": "jarvis-sdlc", "client_payload": {"command": "plan", "key": "NN-1234"}}'
```

| Comando | Campos extras do `client_payload` |
| --- | --- |
| `plan`, `run`, `resume`, `review`, `close` | nenhum |
| `answer` | `text` (a resposta), `by` (quem respondeu) |
| `approve` | `approver` (exatamente como em `sdlc.approvers`), `reference` (link ou id da mensagem do OK) |

Opcional em todo comando: `tool` (`claude`, `codex`, `copilot` ou `antigravity`).

Quem consegue enviar essa requisição consegue registrar uma aprovação: entregue o token só ao sistema que confere quem é a pessoa (a ponte do Slack confere o usuário do Slack), e liste os aprovadores por um identificador que esse sistema controla.

## Variáveis do repositório

| Variável | Necessária | Valor |
| --- | --- | --- |
| `JARVIS_COMPANY` | Sim | Id da empresa na configuração |
| `JARVIS_REPO` | Sim | `dono/nome` do repositório que guarda o Jarvis IA |
| `JARVIS_CONFIG_JSON` | Sim | O arquivo de configuração como texto, **sem segredos**. Todo `artifacts.dir` é trocado por um diretório do runner |
| `JARVIS_REF` | Não | Branch ou tag do Jarvis IA (padrão `main`) |
| `JARVIS_TOOL` | Não | `claude` (padrão), `codex`, `copilot` ou `antigravity` |
| `JARVIS_TOOL_INSTALL` | Não | Comando que instala a ferramenta de LLM, no lugar do padrão |
| `JARVIS_RUNNER` | Não | Label do runner (padrão `ubuntu-latest`) |
| `JARVIS_CLOSE_ON_MERGE` | Não | `true` = o merge do pull request do card fecha o card. Use só onde o merge é a publicação |
| `JARVIS_BRANCH_PREFIX` | Não | Prefixo das branches dos cards (padrão `feature/`) |

No `JARVIS_CONFIG_JSON`, a empresa precisa de pelo menos: `jira.base_url`, `jira.email`, `sdlc.enabled`, `sdlc.approvers`, `sdlc.slack.channel`, `sdlc.jira_status` e `sdlc.artifacts_repo`. Sem o `artifacts_repo` cada job começa sem artefatos, e um card planejado num job não pode ser desenvolvido no seguinte.

Uma empresa cujos cards são issues do GitHub (`tracker: "github"`) precisa de `tracker` no lugar de `jira.*` e `sdlc.jira_status` (`sdlc.github_labels` é opcional) e, quando as issues não estão neste repositório, de `github.repo`. A chave do card passa a ser `GH-<número>`. Veja [documents/pt-BR/github-issues.md](../../documents/pt-BR/github-issues.md).

## Segredos do repositório

| Segredo | Necessário | Valor |
| --- | --- | --- |
| `JARVIS_AGENT_CREDENTIALS` | Um dos dois | Tokens de assinatura da ferramenta de LLM: uma lista JSON (`["...", "..."]`) ou um por linha. Usados em ordem, trocados quando um está em uso ou chegou ao limite |
| `JARVIS_AGENT_API_KEY` | Um dos dois | Chave de API da ferramenta de LLM. Usada por último, só quando todos os tokens estão no limite |
| `JARVIS_SLACK_TOKEN` | Sim | Token do bot com `chat:write` (ou `JARVIS_SLACK_WEBHOOK`, que não consegue responder numa thread) |
| `JARVIS_JIRA_TOKEN` | Sim, para cards do Jira | API token da conta de serviço do Jira da empresa (não é usado quando os cards são issues do GitHub) |
| `JARVIS_PR_TOKEN` | Recomendado | Token (GitHub App ou fine-grained) com escrita em `contents` e `pull requests` no repositório de código e escrita no repositório de artefatos; com cards no GitHub Issues, também escrita em `issues` no repositório das issues |
| `JARVIS_DASHBOARD_TOKEN` | Não | Token do painel central, quando `dashboard.url` está na configuração ([setups/dashboard/README.pt-BR.md](../dashboard/README.pt-BR.md)) |
| `JARVIS_REPO_TOKEN` | Quando o Jarvis IA é privado | Token que lê o repositório do Jarvis IA |

Sem o `JARVIS_PR_TOKEN` o token do próprio job abre o pull request, e o GitHub não inicia outros workflows para ele: as verificações do pull request não rodariam. O token do job também não alcança outro repositório, então o repositório de artefatos precisa desse segredo.

Os workflows pedem `issues: write`, e o `jarvis-sdlc-close.yml` repassa o `PR_TOKEN` (`JARVIS_PR_TOKEN`, senão o token do job) para poder fechar a issue do card. Sem o `JARVIS_PR_TOKEN`, o token do job põe label, comenta e fecha só issues deste repositório; issues de outro repositório precisam do `JARVIS_PR_TOKEN` com escrita em `issues` nele.

Um segredo é da empresa porque o repositório é da empresa: nunca reutilize os segredos de um repositório para outra empresa.

## O que deixa o job vermelho

Uma pergunta para uma pessoa, um card aguardando aprovação e um card sem credencial disponível terminam o job **verde**: são estados do card, informados no Slack e no resumo do job. O job só termina vermelho quando uma etapa falhou ou a configuração está errada.

## Com o Copilot

Defina `JARVIS_TOOL` como `copilot` e `JARVIS_AGENT_CREDENTIALS` com a lista de tokens (um por linha): personal access tokens fine-grained com a permissão **Copilot Requests**, das contas de desenvolvimento da empresa - tokens clássicos não são aceitos pela ferramenta. Não existe chave de API para o Copilot, então `JARVIS_AGENT_API_KEY` não é usado. O workflow instala o `@github/copilot` (Node 22). O driver roda `copilot -s --no-ask-user --allow-all-tools` com o prompt no stdin; para restringir as permissões, defina `agents.tools.copilot.args` na configuração (ex.: `["--allow-tool=write, shell"]`). Foi escrito pela documentação da ferramenta e ainda não foi exercitado contra a ferramenta real; esse modo não informa tokens nem custo.

## Com o Antigravity

Defina `JARVIS_TOOL` como `antigravity` e `JARVIS_AGENT_API_KEY` com uma chave de API do Gemini da empresa. O workflow
instala a CLI do Antigravity (`agy`) pelo script oficial - não existe pacote npm - e grava `"modelProvider": "gemini"` em
`~/.gemini/antigravity-cli/settings.json` quando o runner não tem configuração própria, para o `agy` ler a chave de
`GEMINI_API_KEY`. A lista de tokens não está disponível: o login de assinatura da ferramenta fica no cofre de credenciais do
sistema, não numa variável. O driver roda `agy --output-format json --mode accept-edits -p "<leia o arquivo do prompt>"`:
o prompt vai para um arquivo temporário, que o `-p` pede para a ferramenta ler. Uma ação sobre a qual as regras de
permissão perguntariam é negada na execução sem terminal e a execução segue - o driver conta esses avisos e a etapa não é
sucesso; libere o que as etapas precisam (`git`, `python3`, a rede do Jira e da pull request) em `permissions` desse
arquivo de configuração, ou troque os argumentos em `agents.tools.antigravity.args`. Nunca acrescente
`--dangerously-skip-permissions` fora de um contêiner descartável. O driver foi escrito pela documentação da ferramenta e
ainda não foi exercitado contra a ferramenta real; informa tokens (entrada, saída, raciocínio, cache), mas não custo.
Detalhes: [antigravity.md](../../documents/pt-BR/antigravity.md).

## Com o Codex

Defina `JARVIS_TOOL` como `codex` e `JARVIS_AGENT_API_KEY` com a chave. O driver do Codex foi escrito pela documentação da ferramenta e ainda não foi exercitado contra a ferramenta real; a lista de tokens não está disponível para ele, porque o login de assinatura dele é um arquivo e não uma variável.
