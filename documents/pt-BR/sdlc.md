# jarvis-sdlc - um card do Jira do planejamento ao pull request, sem ninguém no teclado

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="sdlc-setup.md">Guia de configuração</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <a href="../sdlc.md">English</a> · <b>Português</b></p>

**Na Wiki** (em inglês). O que o fluxo sem ninguém no teclado decide e por quê, em linguagem simples: as regras de um card (planejamento, aprovação, paradas, captação) no [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide); todos os estados de um card e como cada parada é desfeita em [Flows and states](https://github.com/awilliamcs/JarvisAI/wiki/Flows-and-states); as funcionalidades e os casos de uso no [Functional catalog](https://github.com/awilliamcs/JarvisAI/wiki/Functional-catalog).

O `jarvis-sdlc` roda o mesmo fluxo do `jarvis-dev` (Constitution → Specify → Plan → Tasks → Execute → Validation → testes de
aceitação → push → Entrega) sem uma pessoa no teclado. As pessoas ficam onde importam: respondem às perguntas do
planejamento - todas, antes de o desenvolvimento começar -, um aprovador nomeado dá o OK e uma pessoa revisa o pull
request no final. Depois do OK o desenvolvimento não para por uma decisão: segue a recomendada e diz isso no pull
request e no card. A conversa acontece numa thread
do Slack ou, para a empresa sem Slack, nos comentários do próprio card.

O `jarvis-dev` e o `jarvis-docs` não mudam. O `jarvis-sdlc` é uma skill separada e um conjunto de scripts; sem
configuração, nada dele roda.

**Índice**

<!-- toc -->

- [Como funciona](#como-funciona)
- [Onde um card começa e onde as pessoas respondem](#onde-um-card-começa-e-onde-as-pessoas-respondem)
- [Ferramentas e provedores de LLM](#ferramentas-e-provedores-de-llm)
- [Configuração](#configuração)
- [Comandos](#comandos)
- [Instalação das peças](#instalação-das-peças)
- [O que foi e o que não foi exercitado](#o-que-foi-e-o-que-não-foi-exercitado)

<!-- /toc -->

## Como funciona

Quem conduz o fluxo não é a LLM. Um programa Python, `scripts/sdlc_run.py`, é a máquina de estados: chama a ferramenta
de LLM **uma vez por etapa, em sessão nova**, roda entre as etapas os mesmos gates determinísticos do `jarvis-dev` e
guarda o estado em arquivos. É isso que o torna independente da ferramenta.

<p align="center">
  <img src="../assets/sdlc-card-flow.pt-BR.png" alt="jarvis-sdlc: um card do planejamento ao pull request" width="760">
  <br><sub><em>jarvis-sdlc: um card do planejamento ao pull request</em></sub>
</p>

| Segmento | Etapas | Termina em |
| --- | --- | --- |
| `plan` | constitution, specify, plan (opcional) | `NEEDS_INPUT` (pergunta para as pessoas) ou `AWAITING_APPROVAL` |
| `run` | approve (grava a aprovação nos checkpoints), tasks, execute, validation, tests, push, delivery, pr, ci | `DONE` com o pull request aberto e o CI dele verde |
| `review` | rodadas de revisão por agentes, cada uma com sua correção e push | `DONE` (achados bloqueantes que sobram depois da última rodada são aceitos como decisão autônoma), ou `NEEDS_INPUT` (`review-rounds`) com `run_decisions: ask` |

Regras que não cedem:

- **Só o OK de uma pessoa nomeada inicia o desenvolvimento.** O aprovador precisa estar em `sdlc.approvers`. A aprovação
  fica nos checkpoints como `sdlc (OK by <aprovador>, <referência>)`, e a referência é o link da mensagem do OK.
- **As perguntas vêm antes do OK; depois dele, o desenvolvimento decide.** O planejamento pergunta toda decisão de que
  o desenvolvimento pode precisar - as Decisões de Desenvolvimento do Clarify: limites do escopo, dependência nova,
  testes existentes em conflito, mudança de contrato ou de dados, como testar -, várias de uma vez (até
  `sdlc.plan.max_questions`, 4, numa mensagem, respondidas por número; "aceito as recomendações" fica com a opção
  recomendada de cada uma). As tomadas como premissa vão junto com o pedido de OK, para o aprovador ver o que o
  desenvolvimento vai aplicar. Depois do OK, com `sdlc.run_decisions: autonomous` (o padrão), nenhuma decisão para o
  card: a etapa fica com a Decisão de Desenvolvimento, senão com uma resposta anterior de uma pessoa, senão com a opção
  mais razoável, e a registra como decisão autônoma. Uma pergunta que a etapa escreve mesmo assim é respondida com a
  recomendação dela (a etapa que continua perguntando depois de 3 respostas falha o card), e cada parada do
  orquestrador abaixo tem um padrão. No fim de toda execução - concluída, parada ou com falha - toda decisão autônoma,
  as do orquestrador e as que uma etapa registrou sozinha, vai para um comentário no card (atualizado, não repetido),
  para uma seção da descrição do pull request quando ele existe (um pull request mesclado nesse meio-tempo fica como
  está), para a mensagem final do Slack e para o painel central; o aviso de parada no card diz quantas são. O que uma
  delas deixa em aberto - testes de aceitação ou CI não verdes, conflito com a base, achado de guardrail - mantém o pull
  request como rascunho. `run_decisions: ask` mantém cada uma dessas paradas como pergunta para uma pessoa.
- **Gate vermelho nunca é pulado.** A etapa roda de novo com a saída do gate, até `sdlc.attempts` (padrão 3); depois o
  card para em `FAILED`.
- **O desenvolvimento começa pelo teste.** No `execute`, os testes de cada tarefa são escritos e vistos falhando
  (`run_gate.py --level red`) antes da implementação, e o gate da etapa reprova tarefa com testes e sem o red. O gate
  de `tasks` reprova um `tasks.md` sem `**Cycle**: tdd` (ou `**Ciclo**: tdd`) no cabeçalho, que é o que liga essa
  regra. Tarefa que não tem como ter teste falhando (refatoração que não muda comportamento, teste de comportamento
  que já existia) roda com `--no-red "<motivo>"`; essas tarefas e seus motivos vão para o resultado do card (`no_red`
  da etapa `execute`, exibido no painel central) para uma pessoa ler. Correção da validação ou de uma rodada de
  revisão que muda comportamento também começa pelo teste falhando.
- **Um card nunca para em silêncio.** Com o Slack configurado para a empresa, toda execução publica mensagem de início
  e de fim na thread do card, qualquer que seja o desfecho. Com o Slack desligado (`sdlc.slack.enabled: false`) ou não
  configurado, nada é recusado: cada parada que precisa de uma pessoa - uma pergunta, o planejamento esperando o OK,
  uma falha, o limite de uso - vira um comentário no card, que começa com `[jarvis-sdlc]` e diz como pôr o card para
  andar de novo. Os comentários só são escritos nesse caso; com o Slack ligado, o card recebe os comentários que sempre
  recebeu (pull request aberto, revisão concluída, testes de aceitação).
- **Os testes de aceitação rodam antes do push.** Para a empresa com arquivo de testes (`companies[].tests`) e o card
  cujo `tasks.md` tem cenários de aceitação, a etapa `tests` sobe o projeto e os projetos de que ele depende, roda os
  cenários numa sessão nova, para o que subiu e publica o resultado com o relatório no card. Cenário que falha ganha
  uma correção e uma nova rodada, no máximo 3; depois disso o card é publicado sem eles, com os cenários que falharam
  na decisão autônoma e o pull request como rascunho (o mesmo quando os testes não podem ser preparados no runner). Com
  `run_decisions: ask` ele para com uma pergunta (`acceptance-rounds`), e só a resposta de uma pessoa deixa seguir sem
  os testes - registrada com o nome da pessoa e citada no pull request.
  Projeto cuja autenticação exige uma pessoa para fazer login pula a etapa neste fluxo. Sem arquivo de testes a
  etapa fica `skipped`.
  Cada rodada de revisão que muda código roda os cenários de novo antes do push.
- **O que é revisado é o que foi construído e publicado.** O último Build que passou precisa ter rodado no código do
  commit que é publicado (o `validate_state.py` compara a árvore do Build com a árvore do HEAD), o push confirma no
  remoto que a branch está nesse commit e o registra (`Plan/<CHAVE>/push.json`), e o pull request só é aberto a
  partir dele. O gate de `tasks` exige o `## Pre-PR Coverage` do `tasks.md`: cada passo do CI do pull request (Lint,
  Typecheck, Build, Tests) aponta para a parte do comando de Build que o roda, ou `n/a` com um motivo.
- **A branch faz merge com a base antes de ser publicada.** O push para quando a branch conflita com a base do pull
  request: ela é publicada como está, como decisão autônoma, e o pull request fica como rascunho para uma pessoa trazer
  a base. Com `run_decisions: ask` o push para (`base-conflict`): uma pessoa traz a base, ou responde "prosseguir" (ou
  "proceed") para publicar como está.
- **Um push recusado nunca é destravado por uma resposta.** O fluxo não força um push e não publica em branch
  protegida. A parada diz o que uma pessoa precisa corrigir - `push-protected` (a branch do card é protegida),
  `push-rejected` (o remoto recusou: rejeitado, credenciais, rede), `push-moved` (a branch no remoto tem commits que a
  do card não tem) ou `push-blocked` (o repositório não está em condição de ser publicado) - e qualquer resposta roda o
  mesmo push de novo.
- **As rodadas de revisão têm fim.** Quando a última rodada (`review.max_rounds`) ainda tem achado bloqueante, a
  revisão termina com os achados em aberto, como decisão autônoma listada no pull request e no card. Com
  `run_decisions: ask` o card para (`review-rounds`): uma resposta que começa com "prosseguir" (ou "proceed", "aceitar")
  encerra a revisão com os achados em aberto - eles são listados num comentário no pull request e no card, com quem
  aceitou - e qualquer outra resposta dá mais uma rodada.
  Com `companies[].ci.merged_build: true` e uma base que andou, o Build também roda no merge, numa worktree
  descartável, como o CI do pull request faria.
- **O CI do commit publicado antes de uma pessoa revisar.** Com `companies[].ci` ligado (o padrão) e um remoto no
  GitHub, o pull request é aberto como rascunho e a etapa `ci` lê os checks e os status do commit publicado até
  terminarem: verde (ou sem CI, a menos que `ci.required`) marca o pull request como pronto para revisão; vermelho
  vai para uma correção com os checks que falharam, um push e uma nova leitura, até `ci.max_rounds`, e depois para
  (`ci-red`). Ainda rodando depois de `ci.timeout_s` para como `ci-pending`; sem CI com `ci.required` para como
  `ci-none`. Resposta começando com "prosseguir" (ou "proceed") entrega o pull request como está; qualquer outra
  resposta dá mais uma rodada. Com `run_decisions: autonomous`, CI ainda vermelho depois das rodadas, ou ainda
  rodando, é entregue como rascunho - só o `ci-none` para.
- **Ninguém faz merge, nada entra em main/master.** O fluxo abre ou atualiza o pull request e comenta nele; o merge é
  de uma pessoa. Acima de todo agente e de toda configuração, nenhuma etapa faz merge, aprova ou liga o auto-merge, e
  nada recebe commit, merge ou push em `main`/`master` (o `push_feature.py` responde `FORBIDDEN`, `push-forbidden`). As
  ferramentas das etapas não têm hooks, então o orquestrador confere sozinho: quando `main`/`master` recebeu o trabalho do
  card durante uma etapa (`main-moved`) ou um pull request do card recebeu merge durante uma (`pr-merged`), o card falha.
- **Um pull request por branch de destino, pelas regras da empresa.** Com o agente de pull request da empresa
  (`custom_agents.pull_request` - [jarvis-dev › Pull request e seus guardrails](jarvis-dev.md#pull-request-e-seus-guardrails)),
  o `branch` dele dá o nome da branch do card, os `targets` abrem um pull request por branch de destino (QA, HML, PRD...),
  cada um com seus labels, reviewers, rascunho e título, e a entrega escreve o `pull-request.md` pelas regras dele. Agente
  ausente ou inválido para o card, nunca um recuo silencioso. Só a conta da empresa escreve: o dono do remoto precisa
  estar em `pr.owners`, o login do token ser o `pr.account`, e o git faz o push com o token da empresa (HTTPS) ou uma
  chave da `pr.account` (SSH), senão `push-account`. Uma forja que não pode ser lida antes ou depois de uma etapa de
  agente reprova o card (`pr-merged`): o orquestrador não segue sem saber se o pull request foi mesclado.
- **A sessão é do card, não da ferramenta.** Cada etapa é uma sessão nova da ferramenta que a roda, e o orquestrador
  entrega a todas a identidade da tarefa: `JARVIS_RUN_ID` (um comando num card), `JARVIS_TASK`, `JARVIS_STAGE` e
  `JARVIS_ATTEMPT` (e `JARVIS_SESSION_ID` para a ferramenta que não exporta sessão própria). As sessões de uma execução
  compartilham um número de execução, então os documentos da execução são um único `_vN`, seja qual for a ferramenta.
- **Vários cards do mesmo projeto ao mesmo tempo.** Cada card escreve na sua pasta (`Plan/<CHAVE>/`, com o seu próprio
  `handoff.md`); o que os cards compartilham é escrito com trava - as lições (`lessons.json`) e as decisões do
  `state.md`, cujo número AD-NNN vem do `state_memory.py`. Runners em máquinas diferentes se encontram no repositório de
  artefatos, cujo clone recebe merge drivers que juntam os dois lados (lições pela chave, decisões pelo número,
  renumerando uma colisão com uma nota; os logs `*.jsonl` por união), então um rebase não para nesses arquivos. Uma
  worktree do repositório é o mesmo projeto do checkout principal: mesmos artefatos, mesma empresa.
- **Os guardrails da empresa valem em todas as etapas.** Com `companies[].guardrails` preenchido, as regras desse
  arquivo entram no prompt de cada etapa, e depois do gate verde de cada etapa que produz algo (constitution, specify,
  plan, tasks, execute, validation, delivery e cada rodada de correção) uma sessão separada, somente leitura, confere o
  resultado contra elas. `PASS` e `WARN` ficam registrados e o card segue; `FAIL` para o card em `NEEDS_INPUT`
  (`guardrail-fail`) com os achados na thread - resposta começando com "prosseguir" (ou "proceed") aceita o resultado
  como está, qualquer outra resposta é a instrução da correção, e a checagem roda de novo. Depois do OK, com
  `run_decisions: autonomous`, um `FAIL` vai duas vezes para uma correção com os achados e depois é aceito, como
  decisão autônoma (o pull request como rascunho). Checagem que não consegue
  rodar (arquivo ausente, resposta inválida) fica registrada e nunca bloqueia.
- **Uma empresa, um conjunto de credenciais.** As credenciais de Jira, Slack, GitHub e LLM são lidas do bloco ou das
  variáveis da própria empresa e nunca são compartilhadas entre empresas.
- **Jira pela API REST.** As skills interativas preferem o MCP da Atlassian da ferramenta
  ([atlassian-access.md](atlassian-access.md)); este fluxo não: o orquestrador e os gates são scripts num runner,
  que não conseguem chamar o MCP de uma ferramenta e não têm usuário logado. O card é lido, comentado e movido com
  o e-mail e o token da empresa (`JIRA_API_TOKEN_<ID>`).
- **Ou uma issue do GitHub.** Para uma empresa com `companies[].tracker = "github"`, o card é uma issue do repositório
  da empresa, com a chave `GH-<número>` (`#123`, `owner/repo#123` e a URL da issue viram `GH-123`). Ela é lida e
  comentada pela API REST com o token do GitHub da empresa (`JARVIS_GITHUB_TOKEN_<ID>`), os status são as colunas do
  quadro do GitHub Projects da empresa (`github.project`, `sdlc.github_status`) ou, sem quadro, labels
  (`sdlc.github_labels`), o `close` fecha a issue, e o pull request a cita com `Refs`, nunca `Closes #N`. Só os
  comentários de donos, membros e colaboradores do repositório são lidos, e nenhuma label ou comentário aprova um
  card. Veja [github-issues.md](github-issues.md).

### As peças

| Peça | O que faz |
| --- | --- |
| Orquestrador (`scripts/sdlc_run.py`) | Quem conduz o fluxo é uma máquina de estados em Python, não a LLM. Ela chama a ferramenta de LLM uma vez por etapa, em sessão nova, roda entre as etapas os mesmos gates determinísticos do `jarvis-dev` e guarda o estado em arquivos |
| Adaptador de ferramenta (`scripts/agent_driver.py`) | Roda Claude Code (referência), Codex, GitHub Copilot CLI ou Google Antigravity CLI (`agy`) sob um mesmo contrato. O que falta numa ferramenta roda por um caminho neutro e aparece como `reduced` no resultado |
| Provedores e credenciais (`scripts/agent_pool.py`) | Uma assinatura e uma chave de API por provedor (Claude, Codex, Gemini, DeepSeek...). As assinaturas são usadas pela prioridade da `agents.order`; só quando todas estão no limite, as chaves de API na mesma ordem. Contas do mesmo provedor nunca são trocadas |
| Aprovação (`scripts/card_ready.py`, `scripts/approval.py`) | O desenvolvimento só começa com o OK de uma pessoa listada em `sdlc.approvers`, gravado nos checkpoints como `sdlc (OK by <aprovador>, <link>)` |
| Integrações | Jira (`jira_client.py`: ler, comentar, mover) ou, para uma empresa que planeja no GitHub, a issue (`github_issues_client.py`: ler, comentar, labels ou a coluna do quadro do GitHub Projects, fechar - [documents/pt-BR/github-issues.md](github-issues.md)), GitHub (`open_pr.py`: branch - uma worktree por card - e pull request, aberto como rascunho e marcado como pronto quando o CI do commit publicado fica verde - `ci_status.py` -, nunca merge), Slack, quando a empresa tem (`slack_notify.py`: mensagem de início e de fim de toda execução, na thread do card; sem ele o `card_notify.py` escreve cada parada como um comentário no card), artefatos levados de um runner a outro num repositório git (`artifacts_sync.py`) |
| Intake (`scripts/sdlc_intake.py`, `sdlc_run.py intake`) | Coleta os cards no Jira - só os que estão no quadro, com o responsável e na coluna de uma regra da empresa (`sdlc.intake.rules`) - e põe para andar de novo os que pararam, pelos comentários que as pessoas escrevem neles (`@jarvis <resposta>`, `@jarvis ok` de um aprovador, `@jarvis retomar` (ou `@jarvis resume`)) ou por um aprovador movendo o card. Um comando para todas as empresas (`intake --all`), rodado num agendamento: `setups/windows/schedule-intake.ps1` ou o workflow `jarvis-sdlc-intake`. O Jira nunca chama a máquina |
| Runner (`setups/github/`) | Cinco workflows do GitHub Actions: o fluxo, o intake agendado, a retomada dos cards que pararam no limite de uso, o encerramento depois da publicação e a reserva dos futuros testes automatizados |
| Ponte do Slack (`setups/slack/`, opcional) | Transforma menções ao bot em `plan`, `answer` e `approve`; só aceita o OK dos ids de usuário do Slack listados como aprovadores |
| Painel central (`setups/dashboard/`, opcional) | Uma página com todos os cards e a etapa de cada um, alimentada pelo que as execuções enviam; `dashboard.public_url` é o endereço dos links quando a página é acessada por um túnel |

## Onde um card começa e onde as pessoas respondem

Três caminhos, que podem ser combinados. Em todos o estado do card é o mesmo, e as regras acima também.

| Caminho | Um card começa quando | As pessoas respondem e aprovam | Precisa de |
| --- | --- | --- | --- |
| Comandos | alguém roda `sdlc_run.py plan` (um terminal, ou o workflow `jarvis-sdlc` à mão) | com `answer`, `approve`, `resume` | nada mais |
| Ponte do Slack | alguém menciona o bot com o card num canal | na thread; o card segue na hora | a ponte publicada num endereço que o Slack consiga chamar ([setups/slack/README.pt-BR.md](../../setups/slack/README.pt-BR.md)) |
| Intake | o card está no quadro, com o responsável e na coluna de uma regra da empresa | com comentários no card que começam com `@jarvis`, ou movendo o card | `sdlc.intake` e um agendamento |

**O intake** (`sdlc_run.py intake`, `scripts/sdlc_intake.py`), a coleta dos cards, funciona por consulta (pull): o
Jira nunca chama a máquina que roda o Jarvis, então nenhuma porta precisa ser aberta. Uma execução faz duas coisas.

1. **Coleta os cards novos.** Cada regra de `sdlc.intake.rules` nomeia um quadro (a URL dele), um responsável (e-mail,
   id de conta ou `me`, a conta do token da empresa) e uma coluna desse quadro. Um card só é coletado quando atende aos
   três e nunca rodou antes; uma regra em que falta um deles é erro de configuração, nunca uma busca mais ampla. A
   coluna é lida da configuração do quadro, então acompanha os status que o time mapeou para ela. O card coletado
   passa pelo `plan` e vai para `sdlc.jira_status.picked` (quando definido), o que o tira da coluna de onde foi
   coletado. No máximo `max_per_run` cards novos por execução (padrão 1); um card replanejado (`replanejar`) não conta.
2. **Põe para andar de novo os cards que pararam.** Eles são encontrados no estado que o Jarvis guarda de cada card,
   não numa coluna: um card coletado já foi movido. Para cada um, os comentários escritos depois da parada são lidos,
   e só contam os que começam com o prefixo (`sdlc.intake.prefix`, padrão `@jarvis`):

| O card está | Comentário no card | O que acontece |
| --- | --- | --- |
| esperando uma resposta (`NEEDS_INPUT`) | `@jarvis <a resposta>` | `answer` e o card segue; vários comentários são juntados |
| parado com uma escolha (guardrails, CI, testes de aceitação, conflito com a base, rodadas de revisão) | `@jarvis prosseguir` (ou `@jarvis proceed`) ou `@jarvis <instrução da correção>` | aceita o resultado como está, ou roda a correção |
| esperando o OK (`AWAITING_APPROVAL`), `approval: "comment"` | `@jarvis ok`, de um aprovador | `approve`, `run` e, quando o desenvolvimento termina, `review` |
| esperando o OK, `approval: "column"` | nenhum: um aprovador move o card para `jira_status.approved` | o mesmo, com a entrada do histórico do card como referência do OK |
| esperando o OK | `@jarvis replanejar` (ou `@jarvis replan`) | a aprovação é descartada e o planejamento roda de novo a partir da Constitution |
| aprovado, mas recusado no `run` (`card-not-ready`: sem critérios de aceite, card fora do status aprovado) | `@jarvis retomar` (ou `@jarvis resume`), depois de corrigir o card | `run` de novo, com a mesma aprovação |
| com falha (`FAILED`) | `@jarvis retomar` (ou `@jarvis resume`) | `resume` |
| parado no limite de uso | nenhum | `resume` na execução seguinte |

Quem aprova é conferido pelo **id de conta da Atlassian** do autor do comentário (ou da movimentação), nunca pelo nome
de exibição, que o dono pode mudar: `sdlc.intake.approvers` mapeia cada id de conta para o nome listado em
`sdlc.approvers`. Um OK de qualquer outra pessoa não é contado e é avisado uma vez no card. `sdlc.intake.responders`
limita quem pode responder a uma pergunta; vazio, responde qualquer pessoa que consiga comentar no card - e uma
resposta é repetida a todas as etapas seguintes como decisão de uma pessoa, então limite os `responders` num quadro em
que muita gente escreve. Uma resposta é guardada com os segredos mascarados e cortada em 4.000 caracteres. Um comentário
é tratado uma única vez (o id dele fica no `intake.json` do card), os avisos do próprio fluxo nunca são lidos como
respostas, e um card com uma execução em andamento não é tocado. `python scripts/jira_client.py --company <id> user <e-mail>`
imprime um id de conta, e `... board <URL do quadro>` imprime as colunas de um quadro com os status delas.

**A rapidez com que ele reage** é o agendamento. O intake é um comando só para todas as empresas - o
`sdlc_run.py intake --all` trabalha em cada empresa com `sdlc.enabled` e `sdlc.intake.enabled` em `true`, cada uma com
as próprias credenciais do Jira:

| Onde o Jarvis roda | Agendamento |
| --- | --- |
| Uma máquina Windows | o `setups/windows/schedule-intake.ps1` cria uma tarefa agendada (a cada 5 minutos por padrão) para todas as empresas do arquivo de configuração; `-Status`, `-DryRun`, `-Remove` |
| Um runner | o workflow `jarvis-sdlc-intake` (a cada 10 minutos), ligado só com a variável do repositório `JARVIS_INTAKE = true` |
| Sem espera | uma regra de automação do Jira que envia um `repository_dispatch` com o comando `intake` e a chave do card, quando um card entra na coluna ou recebe um comentário: as mesmas checagens, naquele card, na hora |

O `--dry-run` imprime o que uma execução faria e não faz nada. Um card cujo desenvolvimento leva horas segura a
execução em que começou; as agendadas que chegam nesse meio-tempo são puladas, e os outros cards esperam a próxima.

## Ferramentas e provedores de LLM

Uma **ferramenta** é o programa que roda uma etapa (Claude Code, Codex, Copilot, Antigravity). Um **provedor** é uma
entrada de `agents.tools` com as próprias credenciais, executada por uma ferramenta (`driver`; `null` = o id do
provedor). O Gemini roda no Antigravity CLI, e o DeepSeek no Claude Code apontado para a API do DeepSeek compatível com
a da Anthropic.

| Ferramenta | Estado | Assinatura num runner | Chave de API |
| --- | --- | --- | --- |
| Claude Code | Referência; exercitado contra a ferramenta real | token do `claude setup-token` (`CLAUDE_CODE_OAUTH_TOKEN`) | `ANTHROPIC_API_KEY` |
| Codex | Escrito pela documentação; ainda não rodou contra a ferramenta real | não: o login do ChatGPT é um arquivo que a ferramenta renova, usado só como login da própria máquina | `CODEX_API_KEY` |
| GitHub Copilot CLI | Escrito pela documentação; ainda não rodou contra a ferramenta real | token fine-grained com "Copilot Requests" (`COPILOT_GITHUB_TOKEN`) | não existe |
| Google Antigravity CLI (`agy`) | Escrito pela documentação; ainda não rodou contra a ferramenta real ([antigravity.md](antigravity.md)) | não: o login fica no cofre de credenciais, usado só como login da própria máquina | `GEMINI_API_KEY`, com `"modelProvider": "gemini"` no `settings.json` dela |

| Provedor | Ferramenta (`driver`) | Assinatura | Chave de API |
| --- | --- | --- | --- |
| `claude` | claude | sim | sim |
| `codex` (ChatGPT / OpenAI) | codex | só o login da própria máquina | sim |
| `copilot` | copilot | sim | não |
| `gemini` | antigravity | só o login da própria máquina | sim |
| `deepseek` | claude, com `env.ANTHROPIC_BASE_URL = https://api.deepseek.com/anthropic` e `api_key_env = ANTHROPIC_AUTH_TOKEN` | não | sim |

O que uma ferramenta não faz nativamente roda por um caminho neutro, e o resultado do card registra isso em `reduced`:

| Recurso | Claude Code | Codex | Copilot | Antigravity | Caminho neutro |
| --- | --- | --- | --- | --- | --- |
| Resposta estruturada | sim | sim | não | não | `stage.json` escrito pela ferramenta e conferido pelo `sdlc_result.py` |
| Subagentes | sim | não | não | não | um processo por papel |
| Retomar sessão | sim | sim | não | não | sessão nova a partir dos arquivos |
| Tokens e custo | sim | sim | não | tokens, sem custo | "não disponível" |
| Limite de turnos / gasto | sim | não | não | não | limite de tempo da etapa |
| Carrega skills sozinha | sim | não | não | não | o prompt cita os arquivos |

`python scripts/agent_driver.py capabilities` imprime essa tabela a partir do código. O comando e os argumentos de uma
ferramenta são trocados em `agents.tools.<ferramenta>.command` / `.args` sem mexer no código - por exemplo, para
restringir o Copilot de `--allow-all-tools` para `--allow-tool=...`.

**Reserva entre provedores** (`scripts/agent_pool.py`). Cada provedor tem no máximo **uma** assinatura e **uma** chave de
API: contas do mesmo provedor nunca são trocadas, só provedores. A `agents.order` dá a prioridade:

1. As assinaturas, na ordem dos provedores. Um provedor sem nada configurado roda com o login que a máquina já tem, como
   assinatura - exceto um provedor que manda a ferramenta para outra API (um `env` com `*_BASE_URL`, como o DeepSeek),
   que precisa da chave de API dele.
2. Quando todas as assinaturas atingiram o limite, as chaves de API, na mesma ordem.
3. Sem nada disponível, o card para com `limit=true` (código de saída 12) e o workflow de retry o retoma depois.

Com `"order": ["claude", "codex", "gemini", "deepseek"]` num runner: assinatura do Claude → chave do Claude → chave do
Codex → chave do Gemini → chave do DeepSeek. Uma etapa que bate no limite recomeça a partir dos arquivos com a próxima
credencial; isso não conta como tentativa. Uma credencial no limite fica de lado por `agents.cooldown_s` (padrão uma
hora) dentro da execução - depois disso a assinatura volta a ser tentada antes de qualquer chave. Uma execução nova
tenta de novo.

Toda etapa que rodou em chave de API aparece na mensagem final do Slack ("Rodou em API key"): ela é cobrada por uso. O
custo informado por um provedor que manda a ferramenta para outra API é descartado (o Claude Code calcula pelo preço da
Anthropic); os tokens continuam. O ambiente de uma etapa leva só a credencial escolhida: toda variável `JARVIS_AGENT_*`
e as variáveis de credencial das outras ferramentas são removidas, para o código do repositório que a etapa roda não
lê-las. `python scripts/agent_pool.py status` mostra a ordem de uso, nunca um segredo.

**Um card, vários provedores.** `agents.roles` escolhe o provedor de cada etapa (`constitution`, `specify`, `plan`,
`approve`, `tasks`, `execute`, `validation`, `tests`, `delivery`, e as sessões de `review`, `fix` e `guardrail`) -
uma ferramenta da tabela acima ou qualquer provedor de `agents.tools`, como `gemini` ou `deepseek`; a etapa que não
está na lista usa `agents.default`, e o `--tool` na linha de comando vale sobre os dois. O provedor de uma etapa vem
primeiro no fallback daquela etapa. O modelo dele é `agents.tools.<provedor>.models.<etapa>` (senão `.default`, senão
o da própria ferramenta). O resultado do card registra a ferramenta, o provedor e o modelo de cada etapa.

**O diário do card.** Nenhuma sessão lembra da anterior, e a anterior pode ter sido outro provedor. Depois de cada
tentativa de uma etapa, o orquestrador acrescenta uma linha em `Plan/<CHAVE>/diary.jsonl` - etapa, tentativa,
ferramenta, provedor, modelo, desfecho (`done`, `retry`, `needs_input`, `failed`, `skipped`), o resumo da própria
etapa e, numa nova tentativa, o que a parou - e o prompt de cada etapa e tentativa seguinte leva o resumo dele (as
linhas mais recentes, cerca de 3.000 caracteres). `python scripts/task_memory.py show <CHAVE> --company <id>` mostra
tudo.

**Revisor independente (opcional).** Com `sdlc.review.independent_tool: true`, a revisão por agentes do pull request
nunca roda num provedor que escreveu código do card (os provedores registrados em `execute`, `validation`, `tests` e
em cada `fix-N`): usa o provedor pedido para a revisão quando ele não escreveu nada, senão o próximo de
`agents.order`, e o fallback entre provedores também pula os autores. O que conta é o provedor, o modelo que escreve:
o DeepSeek na ferramenta Claude Code revisa código escrito pelo `claude`. Quando todos os provedores disponíveis
escreveram código, o card para com `stop=review-tool`. O provedor de cada rodada fica nos eventos (`review_tool`).

**Vários cards na mesma máquina.** Com as worktrees ligadas, os segmentos plan e run e a revisão trabalham numa
worktree do próprio card - `<dir>/<CHAVE>`, por padrão `<pasta-pai do repositório>/<repositório>-worktrees/<CHAVE>`,
nunca dentro do repositório - em vez de trocar o repositório para a branch do card. O checkout principal nunca é
tocado (não precisa estar limpo), dois cards rodam lado a lado e os artefatos continuam no mesmo projeto. Uma
worktree nova recebe os arquivos do `worktree.copy` da empresa e roda o `worktree.setup` dela (um comando de shell,
executado com o ambiente do processo: quem pode alterar o arquivo de configuração escolhe o que roda); uma branch de card sem
commits próprios é atualizada com a base quando o card volta a ela (um card planejado dias antes da aprovação começa
de uma base atual). O `close` remove a worktree quando nada nela está sem commit (a branch fica). O
`sdlc.worktree.enabled` decide quando diz `true` ou `false`; `null` segue o `worktree.enabled` da empresa (ligado por
padrão), exceto num runner de CI (`CI` ou `GITHUB_ACTIONS` definida), cujo checkout já é só do card. O `review`
sempre põe o repositório (ou a worktree) na branch do card antes de começar. Cada pasta de trabalho tem uma trava
(`worktree.py`): os gates, a checagem do commit e o push se recusam a trabalhar para outro card numa pasta cuja trava
está ocupada.

## Configuração

Tudo fica no arquivo de uso (`jarvis.config.json`, fora do repositório); toda propriedade começa como `null`. O modelo
é `setups/config_template.py`.

Raiz:

```json
"agents": {
  "default": null, "order": ["claude", "codex", "gemini", "deepseek"], "cooldown_s": 3600,
  "roles": { "execute": "codex", "review": "gemini" },
  "tools": {
    "claude":   { "subscription": null, "api_key": null, "timeout_s": 3600, "models": { "default": null } },
    "codex":    { "api_key": null },
    "gemini":   { "driver": "antigravity", "api_key": null },
    "deepseek": { "driver": "claude", "api_key": null, "api_key_env": "ANTHROPIC_AUTH_TOKEN",
                  "env": { "ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic" },
                  "models": { "default": "<um nome de modelo da documentação do DeepSeek>" } }
  }
},
"dashboard": { "url": null, "public_url": null, "token": null }
```

`agents.default` (ou `--tool`) coloca um provedor em primeiro; `null` = o primeiro da `order`, senão `claude`. O modelo
já traz as entradas `gemini` e `deepseek`; elas só são usadas quando aparecem na `order`. A lista antiga `credentials` e
o `wait_s` não são mais lidos: um `credentials` que ficou no arquivo para o card com uma mensagem que aponta para
`subscription`.

`dashboard.public_url` é o endereço em que as pessoas abrem o painel central, quando ele não é o mesmo para o qual as
execuções enviam - um painel na máquina que roda os cards (`url: http://127.0.0.1:8770`) publicado por um túnel. Com um
painel central configurado, as mensagens do Slack e os avisos no card levam o link do card.

Por empresa:

```json
"sdlc": {
  "enabled": true,
  "approvers": ["Maria Silva"],
  "attempts": 3,
  "run_decisions": null,
  "plan": { "max_questions": null },
  "artifacts_repo": "https://github.com/acme-org/acme-artifacts.git",
  "branch": "feature/{key}",
  "worktree": { "enabled": null, "dir": null },
  "pr": { "enabled": true, "base": "main", "draft": false, "token": null },
  "slack": { "enabled": null, "channel": "C0123456789", "token": null, "webhook": null },
  "review": { "max_rounds": 3, "blocking": ["High"], "independent_tool": null },
  "intake": {
    "enabled": true, "max_per_run": 1, "prefix": "@jarvis", "approval": "comment",
    "responders": [],
    "approvers": { "712020:1a2b3c4d-0000-0000-0000-000000000000": "Maria Silva" },
    "rules": [
      { "board": "https://acme.atlassian.net/jira/software/projects/ABC/boards/12", "assignee": "me",
        "column": "Pronto para o Jarvis", "jql": null, "root": "C:/repos/acme-shop" }
    ]
  },
  "jira_status": { "picked": "Em análise", "approved": "Aprovado", "in_progress": "Em andamento", "in_review": "Em revisão", "blocked": "Bloqueado", "done": "Concluído" }
}
```

`pr`: o bloco `pr` da própria empresa (`companies[].pr`: `enabled`, `base`, `draft`, `account`, `owners`, `token`) vence
o `sdlc.pr`, e o agente de pull request da empresa vence os dois. `draft: true` quer dizer sempre rascunho: o pull
request nunca é marcado como pronto para revisão, nem com o CI verde. O token é só o da empresa (`pr.token`, o
`github.token` da empresa, `JARVIS_GITHUB_TOKEN_<ID>` ou o `GITHUB_TOKEN` do runner).

`run_decisions`: `null` ou `autonomous` = depois do OK o desenvolvimento toma as decisões sozinho e as registra (pull
request, card, Slack, painel); `ask` = toda decisão do desenvolvimento para o card para uma pessoa.
`plan.max_questions`: quantas perguntas independentes uma parada do planejamento leva (`null` = 4, no máximo 4).

`slack.enabled`: `null` ou `true` = o Slack é usado quando há um canal e um token (ou um webhook) configurados; `false`
= desligado, mesmo configurado. Desligado ou não configurado, as paradas de um card vão para comentários nele.

`intake`: `enabled` (`null` = desligado), `max_per_run` (cards novos coletados por execução; 1), `prefix` (`@jarvis`),
`approval` (`comment` ou `column`; `column` exige `jira_status.approved`), `responders` (ids de conta que podem
responder; vazio = qualquer pessoa que consiga comentar), `approvers` (id de conta → nome como em `sdlc.approvers`),
`feedback` (`false` desliga a varredura do [feedback da revisão](pr-feedback.md): os comentários das pessoas nos pull
requests do fluxo, destilados em lições no modelo mais barato) e `rules`. Cada regra precisa de `board`, `assignee` e `column`; `jql` é um filtro a mais (uma label, um tipo de issue)
e `root` é a pasta local do repositório em que esses cards são desenvolvidos - obrigatória numa máquina, substituída
pelo checkout num runner. `jira_status.picked` é para onde um card vai quando o planejamento dele começa.

Ao lado do `sdlc`, dois blocos da empresa, lidos também pelo `jarvis-dev`:

```json
"worktree": { "enabled": null, "dir": null, "branch": null, "copy": [".env.local"], "setup": "npm ci" },
"ci": { "enabled": null, "timeout_s": null, "interval_s": null, "appear_s": null, "required": null,
        "max_rounds": null, "ignore": null, "merged_build": null }
```

`worktree`: `enabled` (`null` = ligado), `dir` (pasta das worktrees), `branch` (com `{key}`; `null` = `feature/{key}`),
`copy` (arquivos que o git não leva e de que uma worktree nova precisa, copiados do checkout principal, sem nunca
sobrescrever) e `setup` (o comando que prepara uma worktree nova; um texto, ou `{"<repositório>": "<comando>", "*": "<padrão>"}`).
`ci`: `enabled` (`null` = ligado), `timeout_s` (1800), `interval_s` (30), `appear_s` (quanto esperar pelo primeiro
check, 180), `required` (`true` = um commit sem CI para o card), `max_rounds` (rodadas de correção de um CI vermelho,
2), `ignore` (nomes de checks a deixar de fora, com `*`) e `merged_build` (`true` = o Build também roda no merge com a
base antes do push).

Para uma empresa cujos cards são issues do GitHub, o `jira_status` dá lugar ao `github_status` (a coluna de cada status
no quadro da empresa, `github.project`) ou, sem quadro, ao `github_labels` (a label de cada status;
`null` = o padrão `jarvis:approved`, `jarvis:in-progress`, `jarvis:in-review`, `jarvis:blocked`, sem label para `done`;
`false` = sem label). `done` sempre fecha a issue, e uma coluna ou label de `approved` definida explicitamente também é
exigida pelo `card_ready.py` ([github-issues.md](github-issues.md#jarvis-sdlc-com-issues-do-github)).

**Memória de longo prazo (opcional).** Com `companies[].memory` ligado ([memory.md](memory.md)), o orquestrador consulta
o servidor ai-memory da empresa antes das etapas constitution, specify e plan (o prompt cita o arquivo com os
resultados, como dado não confiável) e, quando o card termina, publica as decisões ativas, as lições confirmadas e o
resumo. Um runner precisa de um servidor remoto (`mode: remote`) e do secret `JARVIS_MEMORY_TOKEN`. Nada disso é gate.

É melhor manter os segredos fora do arquivo. Cada um tem uma variável com o nome da empresa (`<ID>` é o id da empresa
em maiúsculas):

| Segredo | Variável |
| --- | --- |
| Token do Jira | `JIRA_API_TOKEN_<ID>` |
| Token do bot / webhook do Slack | `JARVIS_SLACK_TOKEN_<ID>` / `JARVIS_SLACK_WEBHOOK_<ID>` |
| Token do GitHub para o pull request e o CI dele (e para as issues, com `tracker = "github"`) | `JARVIS_GITHUB_TOKEN_<ID>` |
| Assinatura / chave de API de um provedor | `JARVIS_AGENT_<PROVEDOR>_SUBSCRIPTION` / `JARVIS_AGENT_<PROVEDOR>_API_KEY` |
| Painel central | `JARVIS_DASHBOARD_TOKEN` |

`artifacts_repo` é um repositório git que leva os artefatos e o estado de cada card de um runner para o seguinte. Use
um por empresa.

## Comandos

```bash
python scripts/sdlc_run.py plan    ABC-123 --company acme        # planejamento, até a pergunta ou a aprovação
python scripts/sdlc_run.py answer  ABC-123 --company acme --text "..." --by "Maria"
python scripts/sdlc_run.py approve ABC-123 --company acme --approver "Maria Silva" --reference <link do OK>
python scripts/sdlc_run.py run     ABC-123 --company acme        # desenvolvimento, até o pull request
python scripts/sdlc_run.py review  ABC-123 --company acme        # rodadas de revisão por agentes
python scripts/sdlc_run.py resume  ABC-123 --company acme        # continua de onde parou
python scripts/sdlc_run.py close   ABC-123 --company acme        # depois do merge
python scripts/sdlc_run.py status  ABC-123 --company acme [--json]
python scripts/sdlc_run.py pending --company acme                # cards parados no limite de uso
python scripts/sdlc_run.py intake  --all [--dry-run]             # todas as empresas: coleta os cards, lê as respostas neles
python scripts/sdlc_run.py intake  --company acme [--key ABC-123] [--root <repo>]
```

Opções: `--tool <provedor>` (vai para o topo da ordem), `--from <etapa>` (roda de novo a partir de uma etapa), `--offline` (sem Jira,
Slack, GitHub nem painel central: teste local).

A última linha da saída é sempre `status=<STATUS> key=<CHAVE> ...`.

<p align="center">
  <img src="../assets/sdlc-card-states.pt-BR.png" alt="jarvis-sdlc: os estados de um card" width="880">
  <br><sub><em>jarvis-sdlc: os estados de um card</em></sub>
</p>

| Status | Código de saída | Significado |
| --- | --- | --- |
| `DONE` | 0 | o segmento terminou |
| `NEEDS_INPUT` | 10 | uma pergunta espera uma pessoa |
| `AWAITING_APPROVAL` | 11 | o planejamento espera o OK |
| `FAILED` com `limit=true` | 12 | todas as assinaturas e chaves de API atingiram o limite de uso (aparece como `LIMIT` no Slack e no resumo do job) |
| `FAILED` | 1 | uma etapa falhou depois das tentativas, ou um gate ficou vermelho |
| erro de configuração | 2 | configuração ausente ou inválida, uso incorreto |

O estado de um card fica em `<artefatos>/<Projeto>/Plan/<CHAVE>/sdlc/`: `result.json`, `events.jsonl`,
`answers.jsonl`, `approval.json`, `slack.json`, `intake.json` (os comentários e as movimentações que o intake já
tratou).

## Instalação das peças

Configuração passo a passo de uma empresa, com Jira, Slack e GitHub juntos: [sdlc-setup.md](sdlc-setup.md).

| Peça | Onde | Guia |
| --- | --- | --- |
| Workflows do repositório de código (`jarvis-sdlc`, intake, retry, close, reserva do teste) | `setups/github/` | [setups/github/README.pt-BR.md](../../setups/github/README.pt-BR.md) |
| Intake agendado numa máquina Windows | `setups/windows/` | `setups/windows/schedule-intake.ps1` (o `Get-Help` mostra as opções) |
| Ponte do Slack (planejamento na thread, aprovação) - opcional | `setups/slack/` | [setups/slack/README.pt-BR.md](../../setups/slack/README.pt-BR.md) |
| Painel central (opcional) | `setups/dashboard/` | [setups/dashboard/README.pt-BR.md](../../setups/dashboard/README.pt-BR.md) |

Ordem sugerida para o primeiro card: configurar `sdlc` de uma empresa → `python scripts/card_ready.py ABC-123 --company acme`
→ `sdlc_run.py plan ... --offline` na sua máquina → o intake com `--dry-run`, depois agendado → instalar os workflows
num repositório de teste (um runner) → ponte do Slack e painel central, se quiser.

## O que foi e o que não foi exercitado

Os scripts são cobertos pelos testes automatizados (LLM, Slack, GitHub e Jira falsos; git real e um servidor HTTP local
real). Ainda não feito na data da versão 2.0:

- um card de ponta a ponta com LLM real;
- os workflows num runner real, e a suíte em Linux (o job de CI existe; a primeira execução está pendente);
- Slack, GitHub e Jira contra os serviços reais - incluindo o intake (quadros, ids de conta, histórico de um card) e
  os avisos no card, acrescentados na 2.16;
- os adaptadores do Codex, do Copilot e do Antigravity contra as ferramentas reais, incluindo como cada uma informa o limite atingido;
- a etapa de testes de aceitação (2.9) com um LLM real e num runner real - lá, os repositórios do `depends_on`
  precisam estar ao lado do código ou subir a partir de imagens.

Limites conhecidos: o `jarvis-test` (testes automatizados do card entre a revisão dos agentes e a da pessoa) é só um
workflow de reserva; a ponte do Slack usa a Events API (sem Socket Mode); uma resposta só é aceita enquanto o card
espera por uma; o intake lê quadros do Jira e do GitHub Projects (a empresa cujos cards são issues do GitHub e que não
tem quadro começa os cards por comando ou pela ponte), e uma execução do intake trabalha em um card por vez.
