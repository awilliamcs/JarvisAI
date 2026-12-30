# jarvis-sdlc no GitHub Actions

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../../documents/pt-BR/sdlc.md">Como o jarvis-sdlc funciona</a> · <a href="../../documents/pt-BR/sdlc-setup.md">Guia de configuração</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <a href="README.md">English</a> · <b>Português</b></p>

**Onde se encaixa.** O runner do `jarvis-sdlc`: estes workflows iniciam o orquestrador a cada comando de um card, rodam a captação agendada, retomam os cards parados no limite de uso e fecham o card depois do deploy. **Na Wiki** (em inglês): os workflows como jobs agendados e os seus contratos em [APIs and integrations](https://github.com/awilliamcs/JarvisAI/wiki/APIs-and-integrations); os tokens e segredos que usam em [Security](https://github.com/awilliamcs/JarvisAI/wiki/Security); a vida de um card em [Flows and states](https://github.com/awilliamcs/JarvisAI/wiki/Flows-and-states).

Cinco workflows levam um card (um card do Jira, ou uma issue do GitHub para uma empresa com `tracker: "github"`) pelo fluxo num runner. Eles são instalados no **repositório de código** da empresa, um repositório por empresa:

```bash
python setups/github/install.py --repo <caminho do repositório de código>
```

| Workflow | Roda quando | O que faz |
| --- | --- | --- |
| `jarvis-sdlc.yml` | `repository_dispatch` do tipo `jarvis-sdlc`, ou à mão | Um comando do fluxo para um card: `plan`, `answer`, `approve`, `run`, `resume`, `review`, `close`, ou `intake` (olha um card, ou todos os cards das regras da empresa) |
| `jarvis-sdlc-intake.yml` | A cada 10 minutos, só com a variável `JARVIS_INTAKE = true`; ou à mão | O intake: coleta os cards do quadro do Jira da empresa (quadro, responsável e coluna de `sdlc.intake.rules`) e lê as respostas, as aprovações e as novas tentativas escritas como comentários nos cards que pararam |
| `jarvis-sdlc-retry.yml` | Duas vezes por hora | Retoma os cards que pararam porque todas as assinaturas e chaves de API estavam no limite |
| `jarvis-sdlc-close.yml` | Chamado pelo pipeline de deploy, à mão, ou no merge do pull request do card | Card para o status final e mensagem na thread |
| `jarvis-sdlc-test.yml` | Chamado ou à mão | Guarda o lugar dos testes automatizados do card (jarvis-test, ainda não disponível); não roda nada |

Por padrão um `approve` segue para o `run`, e um `run` que termina segue para o `review`, no mesmo job. O fluxo abre o pull request e nunca faz o merge.

**Índice**

<!-- toc -->

- [Iniciando um comando](#iniciando-um-comando)
- [Variáveis do repositório](#variáveis-do-repositório)
- [Segredos do repositório](#segredos-do-repositório)
- [O que deixa o job vermelho](#o-que-deixa-o-job-vermelho)
- [Vários provedores](#vários-provedores)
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
| `intake` | nenhum; `key` é opcional (sem ela, todos os cards das regras). O card é conferido no Jira contra as regras da empresa, então esse pedido não inicia nada sozinho - só faz o fluxo olhar agora. É o que uma regra de automação do Jira envia quando um card entra na coluna ou recebe um comentário |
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
| `JARVIS_TOOL` | Não | Provedor colocado em primeiro na ordem: `claude`, `codex`, `copilot`, `antigravity` ou um de `agents.tools` (padrão: `agents.default`, senão o primeiro da `agents.order`, senão `claude`) |
| `JARVIS_TOOL_INSTALL` | Não | Comando que instala as ferramentas de LLM, no lugar do padrão (que instala a ferramenta de cada provedor da `agents.order`) |
| `JARVIS_RUNNER` | Não | Label do runner (padrão `ubuntu-latest`) |
| `JARVIS_INTAKE` | Não | `true` = o agendamento do `jarvis-sdlc-intake.yml` roda. Num runner hospedado toda execução gasta minutos do Actions, mesmo sem card para coletar: prefira um runner self-hosted, um `cron` mais espaçado no arquivo, ou uma regra de automação do Jira que envie o comando `intake` |
| `JARVIS_CLOSE_ON_MERGE` | Não | `true` = o merge do pull request do card fecha o card. Use só onde o merge é a publicação |
| `JARVIS_BRANCH_PREFIX` | Não | Prefixo das branches dos cards (padrão `feature/`) |

No `JARVIS_CONFIG_JSON`, a empresa precisa de pelo menos: `jira.base_url`, `jira.email`, `sdlc.enabled`, `sdlc.approvers`, `sdlc.jira_status` e `sdlc.artifacts_repo` - mais `sdlc.slack.channel` para a empresa com Slack e `sdlc.intake` para aquela cujos cards são coletados do quadro (o `root` de uma regra é dispensável aqui: o checkout do job é usado). Sem o `artifacts_repo` cada job começa sem artefatos, e um card planejado num job não pode ser desenvolvido no seguinte.

Uma empresa cujos cards são issues do GitHub (`tracker: "github"`) precisa de `tracker` no lugar de `jira.*` e `sdlc.jira_status` (`sdlc.github_labels` é opcional) e, quando as issues não estão neste repositório, de `github.repo`. A chave do card passa a ser `GH-<número>`. Veja [documents/pt-BR/github-issues.md](../../documents/pt-BR/github-issues.md).

## Segredos do repositório

| Segredo | Necessário | Valor |
| --- | --- | --- |
| `JARVIS_AGENT_KEYS` | Sim | Credenciais dos provedores de LLM, um objeto JSON: `{"claude": {"subscription": "...", "api_key": "..."}, "codex": {"api_key": "..."}}`. No máximo uma assinatura e uma chave de API por provedor. As assinaturas são usadas pela prioridade da `agents.order`, depois as chaves de API na mesma ordem ([sdlc.md](../../documents/pt-BR/sdlc.md#ferramentas-e-provedores-de-llm)) |
| `JARVIS_SLACK_TOKEN` | Só com Slack | Token do bot com `chat:write` (ou `JARVIS_SLACK_WEBHOOK`, que não consegue responder numa thread). Sem Slack para a empresa, as paradas de um card são escritas como comentários nele |
| `JARVIS_JIRA_TOKEN` | Sim, para cards do Jira | API token da conta de serviço do Jira da empresa (não é usado quando os cards são issues do GitHub) |
| `JARVIS_PR_TOKEN` | Recomendado | Token (GitHub App ou fine-grained) com escrita em `contents` e `pull requests` e leitura em `checks` e `commit statuses` no repositório de código, e escrita no repositório de artefatos; com cards no GitHub Issues, também escrita em `issues` no repositório das issues |
| `JARVIS_DASHBOARD_TOKEN` | Não | Token do painel central, quando `dashboard.url` está na configuração ([setups/dashboard/README.pt-BR.md](../dashboard/README.pt-BR.md)) |
| `JARVIS_REPO_TOKEN` | Quando o Jarvis IA é privado | Token que lê o repositório do Jarvis IA |

Sem o `JARVIS_PR_TOKEN` o token do próprio job abre o pull request, e o GitHub não inicia outros workflows para ele: as verificações do pull request não rodariam, e a etapa `ci` não encontraria CI para o commit publicado (`NONE`, que só para o card com `ci.required`). A etapa `ci` espera no mesmo job que as verificações terminem (`ci.timeout_s`, 30 minutos por padrão), dentro do `timeout-minutes` do job. O token do job também não alcança outro repositório, então o repositório de artefatos precisa desse segredo.

Os workflows pedem `issues: write`, e o `jarvis-sdlc-close.yml` repassa o `PR_TOKEN` (`JARVIS_PR_TOKEN`, senão o token do job) para poder fechar a issue do card. Sem o `JARVIS_PR_TOKEN`, o token do job põe label, comenta e fecha só issues deste repositório; issues de outro repositório precisam do `JARVIS_PR_TOKEN` com escrita em `issues` nele.

Um segredo é da empresa porque o repositório é da empresa: nunca reutilize os segredos de um repositório para outra empresa.

## O que deixa o job vermelho

Uma pergunta para uma pessoa, um card aguardando aprovação e um card com todas as assinaturas e chaves de API no limite terminam o job **verde**: são estados do card, informados no Slack e no resumo do job. O job só termina vermelho quando uma etapa falhou ou a configuração está errada.

## Vários provedores

A `agents.order` no `JARVIS_CONFIG_JSON` dá a prioridade, e o `JARVIS_AGENT_KEYS` as credenciais de cada provedor. Com

```json
"agents": { "order": ["claude", "codex", "gemini", "deepseek"] }
```

e `{"claude": {"subscription": "...", "api_key": "..."}, "codex": {"api_key": "..."}, "gemini": {"api_key": "..."}, "deepseek": {"api_key": "..."}}`,
uma etapa roda na assinatura do Claude; quando ela atinge o limite, nas chaves de API do Claude, do Codex, do Gemini e do
DeepSeek, nessa ordem. O job instala a ferramenta de cada provedor da ordem (o Gemini roda no Antigravity, o DeepSeek no
Claude Code). As entradas `gemini` e `deepseek` do modelo já dizem qual ferramenta as roda; o DeepSeek precisa de um
nome de modelo da documentação dele em `agents.tools.deepseek.models.default`. Cada etapa que rodou em chave de API
aparece na mensagem final ("Rodou em API key").

## Com o Copilot

Coloque `copilot` na `agents.order` (ou defina `JARVIS_TOOL` como `copilot`) e o token dele no `JARVIS_AGENT_KEYS` como `{"copilot": {"subscription": "..."}}`: um personal access token fine-grained com a permissão **Copilot Requests**, da conta da empresa - tokens clássicos não são aceitos pela ferramenta. Não existe chave de API para o Copilot. O workflow instala o `@github/copilot` (Node 22). O driver roda `copilot -s --no-ask-user --allow-all-tools` com o prompt no stdin; para restringir as permissões, defina `agents.tools.copilot.args` na configuração (ex.: `["--allow-tool=write, shell"]`). Foi escrito pela documentação da ferramenta e ainda não foi exercitado contra a ferramenta real; esse modo não informa tokens nem custo.

## Com o Antigravity

Coloque `gemini` (ou `antigravity`) na `agents.order` e uma chave de API do Gemini da empresa no `JARVIS_AGENT_KEYS` como `{"gemini": {"api_key": "..."}}`. O workflow
instala a CLI do Antigravity (`agy`) pelo script oficial - não existe pacote npm - e grava `"modelProvider": "gemini"` em
`~/.gemini/antigravity-cli/settings.json` quando o runner não tem configuração própria, para o `agy` ler a chave de
`GEMINI_API_KEY`. Num runner não há assinatura: o login da ferramenta fica no cofre de credenciais do sistema, não numa
variável - ele só conta como login da própria máquina num computador em que alguém entrou. O driver roda `agy --output-format json --mode accept-edits -p "<leia o arquivo do prompt>"`:
o prompt vai para um arquivo temporário, que o `-p` pede para a ferramenta ler. Uma ação sobre a qual as regras de
permissão perguntariam é negada na execução sem terminal e a execução segue - o driver conta esses avisos e a etapa não é
sucesso; libere o que as etapas precisam (`git`, `python3`, a rede do Jira e da pull request) em `permissions` desse
arquivo de configuração, ou troque os argumentos em `agents.tools.antigravity.args`. Nunca acrescente
`--dangerously-skip-permissions` fora de um contêiner descartável. O driver foi escrito pela documentação da ferramenta e
ainda não foi exercitado contra a ferramenta real; informa tokens (entrada, saída, raciocínio, cache), mas não custo.
Detalhes: [antigravity.md](../../documents/pt-BR/antigravity.md).

## Com o Codex

Coloque `codex` na `agents.order` e a chave dele no `JARVIS_AGENT_KEYS` como `{"codex": {"api_key": "..."}}`. A assinatura do ChatGPT não é usada num runner: o login é um arquivo (`auth.json`) que a ferramenta renova durante a execução e que só um job por vez pode usar, e a OpenAI recomenda chaves de API para automação. O driver do Codex foi escrito pela documentação da ferramenta e ainda não foi exercitado contra a ferramenta real.
