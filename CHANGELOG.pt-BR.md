# Changelog

> **English version:** [CHANGELOG.md](CHANGELOG.md)

Versões do Jarvis IA. A fonte única da versão é o arquivo [`VERSION`](VERSION); para subir de versão,
`python setups/bump_version.py <nova>` (grava `VERSION`, `.claude-plugin/plugin.json`, as SKILL.md e os READMEs e abre a
seção aqui e no [CHANGELOG.md](CHANGELOG.md)) e reinstale com `python setups/setup.py --non-interactive`. `/jarvis version` mostra a versão instalada.

## [2.22] - 2027-01-01

**Qualquer versão das APIs do Jira e do Confluence.** Uma camada de compatibilidade detecta, por empresa, se o site
Atlassian dela é Cloud ou Server / Data Center e qual versão de API tem, e os clientes montam a partir disso os caminhos,
os textos e a autenticação. Uma configuração sem os campos novos se comporta exatamente como antes. Guia:
[jira-api.md › Cloud e Data Center](documents/pt-BR/jira-api.md#cloud-e-data-center).

- **`scripts/atlassian_compat.py`.** Resolução por empresa: o override do bloco `jira` > um host `*.atlassian.net` é
  Cloud sem chamada de rede > um cache de 24 horas (`~/.jarvis/cache/atlassian.json`, `JARVIS_ATLASSIAN_CACHE`; nenhum
  segredo nele) > detecção (`/rest/api/2/serverInfo`; Confluence `/wiki/api/v2/spaces`, depois a v1 nos context paths
  nenhum, `/confluence` e `/wiki`). Uma rota que responde 410, ou 404 que não é um "não encontrado" da API, faz o
  cliente detectar de novo e refazer uma vez. Markdown → ADF e Markdown → wiki markup. `caps --company <id>` mostra o
  que está em uso.
- **Campos opcionais novos em `companies[].jira`:** `deployment` (auto | cloud | server), `jira_api` (auto | 3 | 2),
  `confluence_api` (auto | v2 | v1), `confluence_base_url` e `auth` (auto | basic | bearer). Com personal access token
  (Bearer) o `email` deixa de ser obrigatório.
- **`jira_client.py`:** REST v3 com ADF no Cloud, REST v2 com wiki markup e Bearer no Data Center (Basic com usuário e
  senha como alternativa a um Bearer recusado); pessoas por `accountId` ou por nome de usuário; o histórico de um card
  do Data Center por `expand=changelog`. Comandos novos `create`, `update` (labels substituídas, acrescentadas ou
  removidas), `search` (`/search/jql` com `nextPageToken`, caindo para `/search` com `startAt`; `--count`), `link`
  (relido depois de criado; um vínculo que saiu invertido é criado do outro jeito) e `caps`. `--epic`: o campo
  `parent` no Cloud, o campo "Epic Link" quando o Jira recusa e no Data Center.
- **`publish_docs.py` na v2 do Confluence.** Os endpoints de conteúdo da v1 do Confluence Cloud respondem 410: páginas,
  espaços, filhas e a lista de anexos vão por `/wiki/api/v2`, e os anexos sobem por `POST` (criar) ou
  `POST .../{id}/data` (nova versão) - o `PUT` foi removido. Uma chave de espaço na URL que é alias (`ENG` → `ENGINEERING`) é
  resolvida pela API. Server / Data Center: a v1 sob o context path do site, Bearer, anexos por `PUT`; caminhos base
  `/display/KEY/Título`, `viewpage.action?pageId=` e `/spaces/KEY/pages/ID`. A classe mantém a interface: o
  `publish_confluence`, o plano do MCP e o `publish.json` não mudam.
- **`jira.ps1`** segue as mesmas regras e compartilha o cache: caminhos versionados, ADF ou wiki markup, Basic ou
  Bearer, o fallback da busca, `-Epic` e o comando `caps`.
- **Setup:** o teste de credenciais detecta a implantação e lê o `myself` na versão detectada (não mais um
  `/rest/api/3/myself` fixo); a URL de um Jira próprio mantém o context path (antes era cortada para o host); num site
  que não é Cloud o setup pede um personal access token e nenhum e-mail.

## [2.21] - 2026-12-30

**Medir antes de escolher um modelo; aprender com quem revisa.** Os evals agora comparam modelos nos mesmos casos, o
`stats.py models` mostra para onde vai o dinheiro por papel e modelo, mais quatro agentes têm casos, e o que as pessoas escrevem
na revisão dos pull requests do fluxo vira lição. Guias: [evals.md › Comparando modelos](documents/pt-BR/evals.md#comparando-modelos-nos-mesmos-casos)
e [pr-feedback.md](documents/pt-BR/pr-feedback.md).

- **`evals_run.py compare`.** Roda os casos de um papel no modelo que ele usa hoje e nos modelos informados
  (`--models sonnet,haiku --role <agente> --trials 3 --max-cost-usd <n>`; o teto é obrigatório) e imprime, por modelo,
  a taxa de aprovação, os defeitos plantados encontrados, os casos limpos que continuaram limpos, o custo e os segundos
  por tentativa, com uma sugestão por papel: `cheaper: <modelo>` só quando ele é pelo menos tão bom em todas as taxas e
  custa menos, senão `keep`, `insufficient` (menos de 2 casos ou 3 tentativas) ou `no-cost`. Nunca é aplicada nem gravada
  no ledger; o relatório vai para `.stats/evals/compare/`.
- **`stats.py models --company <id> [--days <n>]`** (alias `modelos`). O gasto das features da empresa por papel e
  modelo (`main` = a sessão que conduz o fluxo), a partir do novo `owner_models` de cada sessão; uma sessão gravada
  antes desta versão é atribuída pelos agentes e modelos dela. Nas 91 features medidas ao escrevê-lo, a sessão principal
  foi ~44% do gasto, os workers de lote ~18% e o Verifier ~17%; os redatores da PR e das decisões e o `jira-history`
  ficaram abaixo de 1% cada.
- **Oito casos de eval novos, a partir de sementes.** `verifier` (um critério sem a asserção → FAIL; tudo coberto →
  PASS), `pull-request-writer` e `decisions-writer` (inglês e português, texto autocontido, sem ID interno) e
  `jira-history` (card colado; um segredo num comentário fica de fora). Uma **semente** (`evals/seeds/<nome>/`) planta os
  artefatos de uma pequena feature já feita na fixture - spec, clarify, `tasks.md`, relatórios de validação, registro de
  perguntas, log de gates - com os hashes dos commits do sandbox preenchidos; os casos ganham `seed`, `company` (o
  sandbox recebe arquivo de uso e pasta de artefatos próprios) e o alvo `artifact:<glob>`; o avaliador `gate` funciona em
  casos de agente. Bytecode Python não entra mais nos commits de um sandbox. Os oito são `capability`: conferidos com
  respostas perfeitas escritas à mão e os scripts de gate reais, ainda não executados contra um modelo.
- **Feedback da revisão (`pr_feedback.py`, `pr-feedback-analyst`).** O `collect` lê os pull requests que uma feature
  abriu (`Plan/<ID_Task>/pull-requests.json`) com o token da própria empresa e guarda só os comentários de pessoas -
  nenhum bot, nada que o Jarvis publicou (os comentários dele agora levam um marcador oculto), sem autor, segredos
  mascarados - mais os commits enviados depois da abertura. O novo agente `pr-feedback-analyst` (haiku) classifica cada
  comentário novo: um `defect`, uma lacuna de `spec` ou uma `convention` vira lição com o novo sinal `human_review` e o
  link do comentário como fonte, e os candidatos de eval são capturados de novo; uma convenção também pode virar sugestão
  para o `guidelines.md` da memória do projeto, aplicada pelo `project-memory-keeper` só depois do sim de uma pessoa.
- **Onde roda.** `/jarvis feedback [<ID_Task>]` sob demanda; o início de uma feature do `jarvis-dev` acrescenta um aviso
  de uma linha quando uma feature anterior tem comentários a coletar ou classificar (só arquivos locais); o intake do
  `jarvis-sdlc` roda a varredura depois dos cards, no modelo mais barato (`agents.tools.<provedor>.models["pr-feedback"]`,
  senão haiku no Claude Code), com `feedback=<n>` na última linha; `sdlc.intake.feedback: false` desliga e uma falha ali
  nunca para um card. O painel mostra, junto de cada pull request, os comentários das pessoas, quantos viraram lição e
  os commits depois da abertura.
- **Não exercitado:** o `compare` e os casos novos com um modelo real; o feedback da revisão contra um pull request real.

## [2.20.1] - 2026-12-30

**As decisões autônomas são avisadas também quando o card para ou falha.** Na 2.20 elas chegavam ao pull request e ao
card só quando o desenvolvimento ou a revisão terminavam. Guia: [sdlc.md › Como funciona](documents/pt-BR/sdlc.md#como-funciona).

- **Avisadas no fim de toda execução.** O `jarvis-sdlc` publica as decisões que a execução tomou sozinha no fim de toda
  execução de um segmento - concluída, parada (`ci-none`, um push recusado) ou com falha (`autonomy-loop`, um gate
  vermelho, o limite de uso, o próprio orquestrador quebrando): o comentário `[jarvis-sdlc] Decisões autônomas` no
  card e a seção da descrição do pull request quando o pull request existe. Um card que falhou porque o pull request
  foi mesclado (`pr-merged`) ou a main andou (`main-moved`) deixa esse pull request intocado; o card recebe o
  comentário mesmo assim. Retomar o card não as repete.
- **A mesma contagem em todo lugar.** As decisões que o agente de uma etapa registra sozinho (`decisions_log.py --by
  autonomous`) entram junto com as do orquestrador no resultado do card, casadas pelo id do registro de perguntas, e a
  mensagem final do Slack e o painel central contam as mesmas decisões que o pull request e o card listam.
- **Os avisos apontam para elas.** O aviso de parada ou de falha no card diz quantas decisões foram tomadas até ali e
  cita o comentário que as lista. A mensagem final do Slack de um card sem pull request diz que elas estão listadas no
  card.

## [2.20] - 2026-12-30

**Toda pergunta antes do desenvolvimento; depois do OK, o desenvolvimento decide.** As perguntas de que uma feature
precisa são feitas no início, várias de uma vez, e no `jarvis-sdlc` o desenvolvimento não para mais por uma decisão:
segue a recomendada e a informa no pull request e no card. Guia: [sdlc.md › Como funciona](documents/pt-BR/sdlc.md#como-funciona).

- **Decisões de Desenvolvimento no Clarify (jarvis-dev e jarvis-sdlc).** Uma quarta categoria do Clarify da Specify
  pergunta agora o que o Execute e a Validation parariam para perguntar: o limite do escopo, uma dependência nova (a
  emenda ao Constitution é perguntada aqui), testes existentes que contradizem o comportamento novo, mudança de
  contrato ou de dados, como testar. Cada linha é resolvida (um ID de requisito, `Fora do Escopo`) ou tomada como
  premissa, e o checkpoint as lista. A spec inline pequena - e o fluxo compacto - as leva na nova linha `**Decisões**` do
  `tasks.md`. O Execute, os workers de lote e o Tasks as leem antes de decidir qualquer coisa. `validate_spec.py` e
  `validate_tasks.py` as exigem (aviso para a spec aprovada antes desta versão).
- **Até quatro perguntas por vez.** Toda rodada de perguntas dos fluxos interativos - Specify, discuss, a aprovação única
  do fluxo compacto - faz até quatro perguntas independentes numa chamada, com "aceitar as recomendações", nunca uma de
  cada vez. No `jarvis-sdlc` uma parada do planejamento leva várias perguntas (`questions`, até
  `sdlc.plan.max_questions`, 4), juntadas numa mensagem numerada; "aceito as recomendações" é escrito por extenso como a
  opção recomendada de cada uma, para toda etapa seguinte ler a própria decisão. O pedido de OK lista as Decisões de
  Desenvolvimento tomadas como premissa (Slack e o aviso no card).
- **O desenvolvimento decide (jarvis-sdlc).** Com o novo `sdlc.run_decisions: autonomous` (o padrão), depois do OK
  nenhuma decisão para o card: a etapa fica com a Decisão de Desenvolvimento, senão com uma resposta anterior de uma
  pessoa, senão com a opção mais razoável, e a registra com o novo `decisions_log.py --by autonomous` (alias `autonomo`;
  `list --by` filtra). Uma pergunta que a etapa escreve mesmo assim é respondida com o `recommended` dela e a etapa roda
  de novo; a que continua perguntando depois de 3 respostas falha o card (`autonomy-loop`). As paradas do orquestrador
  têm padrão: um FAIL de guardrail ganha duas rodadas de correção e depois é aceito; testes de aceitação que ainda falham
  depois da última rodada, ou que não puderam ser preparados, são dispensados com os cenários que falharam na decisão;
  CI ainda vermelho depois das rodadas, ou ainda rodando, é entregue; conflito com a base é publicado como está; as
  rodadas de revisão terminam com os achados em aberto. Só o push recusado e o CI exigido ausente (`ci-none`) ainda
  param. `run_decisions: ask` mantém cada parada como pergunta.
- **Informado onde as pessoas olham.** As decisões autônomas vão, montadas a partir do registro de perguntas e nunca por
  um LLM (`autonomous_decisions.py`), para uma seção "Decisões autônomas" no fim da descrição do pull request (reescrita
  quando uma rodada posterior de CI ou de revisão acrescenta uma; o texto do agente da empresa não é tocado), para um
  comentário no card (`[jarvis-sdlc] Decisões autônomas`, atualizado em vez de repetido), para a mensagem final do Slack
  e para o painel central. O que uma decisão deixa em aberto mantém o pull request como rascunho (`open_pr.py --draft`;
  o CI não o marca mais como pronto).
- **Achado Alto autônomo nunca é aprovação fingida.** `validate_validation.py --autonomous` (passado pelo `jarvis-sdlc`
  com `run_decisions: autonomous`) aceita um achado Alto `Descartado - risco aceito (autônomo): ...` e uma linha
  `**Decisão do usuário**: autônomo - ...`; sem a flag, os dois são erro.
- Diagramas `sdlc-card-flow` e `sdlc-card-states` redesenhados.

## [2.19.1] - 2026-12-30

**Correções dos guardrails da 2.19: o push prova a conta, aprovar continua sendo de uma pessoa, e uma forja ilegível para
o card.**

- **O push prova a conta com que o git entra.** Na 2.19 o push conferia só o dono do remoto (`pr.owners`). Agora, num
  remoto HTTPS do GitHub com o token da empresa, o `push_feature.py` primeiro confere a conta do token (`pr.account`, ou
  a permissão de push quando não há conta). Depois faz o push só com esse token: as credenciais guardadas do git ficam
  de fora, então um token recusado nunca cai em outra conta. O token vai pelo ambiente, nunca pela linha de comando.
  Num remoto SSH com `pr.account`, a chave precisa ser reconhecida como esse login (`ssh -T`). Com `pr.account`
  preenchido e sem como provar (sem token no HTTPS, uma chave que não se identifica), o push para com `WRONG_ACCOUNT`
  (saída 6). Sem conta e sem token, ele segue com um aviso, como antes. O token de um runner de CI não é conferido.
- **Aprovar um pull request nunca é do Jarvis.** O conector `github-pr` não tem mais a operação `APPROVE`: aprovar e
  fazer merge respondem `NOT_ALLOWED`, e a pessoa aprova no GitHub. Pedir mudanças continua exigindo o OK explícito do
  usuário. O `code-reviewer` e o `git-expert` dizem o mesmo.
- **Uma forja ilegível para o card.** Antes e depois de cada etapa de agente, o `jarvis-sdlc` lê os pull requests
  mesclados do card. Quando a forja não pode ser lida (duas tentativas), o card agora reprova com `pr-merged`, em vez
  de seguir como se nenhum tivesse sido mesclado. Execuções offline não a leem.
- **Um destino que fica sempre em rascunho, sem base, continua rascunho.** `pr.draft: true` sem `pr.base` é a branch padrão
  do remoto (um destino do agente de pull request da empresa sempre tem base). O `ci_status.py ready` marcava esse pull
  request como pronto para revisão; agora ele continua rascunho. Quando a branch padrão não pode ser lida, nenhum pull
  request é marcado.
- **O painel acompanha o `ci_status.py ready`.** Os pull requests que ele marca como prontos deixam de aparecer como
  rascunho (`pull-requests.json`).
- **Correções menores.** O `pr.store_token`, sem uso, saiu do modelo de configuração (o `pr.token` é usado quando
  preenchido). A política do `jarvis-sdlc` descreve o `push-forbidden` como uma parada para uma pessoa, que é o que o
  orquestrador faz, e o `push-account` com a conta com que o git entra. Os testes dos guardrails do push e do pull
  request (`test_merge_guard`, `test_pr_account`, `test_pr_agent`, `test_pr_targets`, `test_pr_open_flow`) passam a ser
  obrigatórios na CI também no Linux, com testes novos para cada correção e para as paradas `push-forbidden` e
  `push-account`.

## [2.19] - 2026-12-30

**O fluxo abre o pull request, pelas regras da empresa, e nunca faz o merge.** No fim da Entrega - e do fluxo
compacto - o próprio Jarvis abre o pull request da feature; uma empresa pode definir o seu agente de pull request
(branches, branches de destino, labels, reviewers, rascunhos e as regras do texto), que vence a configuração. O merge é
sempre de uma pessoa, e nada entra em `main`/`master`. Guia: [jarvis-dev › Pull request e seus guardrails](documents/pt-BR/jarvis-dev.md#pull-request-e-seus-guardrails).

- **Nunca merge, nunca main/master - acima de todo agente.** Nada de merge, aprovação ou auto-merge de pull request, e
  nada de commit, merge ou push em `main`/`master`, nem com `--allow-protected` (o `push_feature.py` responde
  `FORBIDDEN`, exit 3; o `worktree.py` e o `open_pr.py` recusam esses nomes de branch). Um hook novo nas skills
  (`git_guard.py hook`, depois do RTK) nega esses comandos no Claude Code e no Codex, inclusive encadeados (`git
  checkout main && git commit`). O `jarvis-sdlc` falha o card com `main-moved` quando `main`/`master` recebe o trabalho
  dele durante uma etapa, e com `pr-merged` quando um pull request do card recebe merge durante uma.
- **Só a conta da empresa.** O token é só o da empresa (`pr.token`, o `github.token` da empresa,
  `JARVIS_GITHUB_TOKEN_<ID>`); `GITHUB_TOKEN`/`GH_TOKEN` só num runner de CI, e nunca o `gh auth token` - o
  `ci_status.py` não recorre mais a ele. O bloco novo `companies[].pr` (`enabled`, `base`, `draft`, `account`,
  `owners`, `token`) vence o `sdlc.pr`: o dono do remoto precisa estar em `owners` e o login do token ser o `account`
  (sem ele, o token precisa poder fazer push no repositório), senão `WRONG_ACCOUNT` - o push para com exit 6, e o pull
  request, o comentário dele e o "pronto" também param.
- **O agente de pull request da empresa.** O `custom_agents.pull_request` aponta para um arquivo cujo frontmatter traz
  `branch` e `targets`, e cujo corpo traz as regras do texto ([setups/pull-request-agent.example.md](setups/pull-request-agent.example.md);
  `pr_agent.py show`, `jarvis_company.py pr-agent`). Ele vence a configuração; arquivo ausente ou inválido para o fluxo
  (`AGENT_INVALID`), nunca um recuo silencioso. O `pull-request-writer` escreve pelas regras dele, e o
  `validate_resume.py --company` confere só o que nenhuma empresa sobrepõe (frontmatter, título, descrição, nada da
  máquina do fluxo, nada de `Closes`).
- **Um pull request por branch de destino.** O `open_pr.py open` abre (ou atualiza) um pull request por destino - QA,
  HML, PRD... no mesmo repositório - com seus labels, reviewers (`org/time` = um time), rascunho e modelo de título; um
  label ou reviewer que a forja recusa vira aviso. O push confere o conflito com cada base. **Significado alterado:**
  `pr.draft: true` (ou `draft: true` num destino) agora quer dizer sempre rascunho - o `ci_status.py ready` nunca o marca
  como pronto.
- **O jarvis-dev abre o pull request.** O `open_pr.py check` diz antes da Entrega se o fluxo vai abri-lo (`ON`:
  `pr.enabled` não falso e um remoto do GitHub). Com `ON`, o `pull-request.md` é obrigatório - a seleção só decide sobre
  o `decisions.md`, e o `delivery_prepare.py` e o `validate_resume.py` recusam uma seleção sem ele - e depois do gate o
  fluxo roda o `open_pr.py open` sem perguntar, lê o CI do pull request e o marca como pronto quando verde. Os links vão
  para `Plan/<ID_Task>/pull-requests.json`, a mensagem de fechamento, o Handoff e o painel (etapa Entrega). Outra forja
  (GitLab, Azure DevOps) fica de fora: o push e os documentos como antes.
- **Fluxo compacto e jarvis-sdlc.** O fluxo compacto escreve um `pull-request.md` curto (pelo agente da empresa) e abre o
  pull request depois do push. A entrega do `jarvis-sdlc` escreve o texto pelas regras do agente e o orquestrador abre um
  pull request por destino; linhas novas na política: `push-forbidden`, `push-account` e `pr-open`.
- **Correção.** O `open_pr.py` mandava o frontmatter do `pull-request.md` como primeiras linhas do pull request (e
  respondia `NO_TEXT` para um arquivo que começa com ele).
- **Não exercitado** contra uma forja real nesta versão: os testes usam forjas falsas. Os agentes de plugin do Claude
  Code ignoram hooks; o push (`FORBIDDEN`) e as conferências do orquestrador continuam valendo ali.

## [2.18] - 2026-12-30

**Quadros do GitHub Projects, escrita em issues do GitHub e chamadas ao GitHub mais seguras.** Uma empresa cujos cards
são issues do GitHub pode planejar num quadro do GitHub Projects: os status do fluxo são as colunas dele, o intake pega
issues dali, e os agentes que escrevem stories e pré-refinam tarefas também trabalham com issues. Guia:
[github-issues.md](documents/pt-BR/github-issues.md).

- **O quadro de uma empresa.** `companies[].github.project` diz o quadro - a URL dele, ou `owner`, `number` e
  `status_field` (padrão `Status`) - e `sdlc.github_status` liga cada status do fluxo (`picked`, `approved`,
  `in_progress`, `in_review`, `blocked`, `done`) a uma coluna. O status de um card passa a ser a coluna dele, lida e
  movida pela API GraphQL ao lado do endereço REST da empresa (GitHub Enterprise incluído); sem quadro, as labels de
  `sdlc.github_labels` funcionam como antes, e `done` sempre fecha a issue. Uma issue fora do quadro, uma coluna que o
  quadro não tem ou um token sem a permissão Projects é um erro claro, e o fluxo nunca coloca sozinho uma issue que já
  existe num quadro. Um quadro que não pode ser lido não esconde a issue: o card volta com o motivo, e o gate de entrada
  o recusa com esse motivo.
- **Gate de entrada.** Com quadro, o `card_ready.py` exige a coluna `github_status.approved` em vez da label; continua
  nunca sendo uma aprovação sozinha.
- **Setup.** `--github-project <URL>` (ou a pergunta do setup interativo) configura o quadro, confere e lista as
  colunas; `--github-project none` tira o quadro. O `github_issues_client.py board` também mostra o quadro.
- **Escrever issues.** O `github_issues_client.py create` abre uma issue no repositório da empresa (ou `--repo`, no
  mesmo GitHub) e a coloca no quadro; uma falha ali não desfaz a issue. O `update` muda título, corpo, responsáveis ou
  estado, e adiciona ou tira labels uma a uma, nunca as substituindo.
- **Agentes nas issues do GitHub.** Para uma empresa cujos cards são issues do GitHub, `jira-story`,
  `pre-refinement-dev`, `pre-refinement-qa`, `design-feasibility` e `e2e-qa` recebem uma issue como tarefa. Eles leem
  pelo MCP do GitHub, pelo `gh` no repositório da empresa ou pelo cliente, e escrevem só pelo cliente com o token da
  empresa - nunca pelo MCP nem pelo `gh`, que escrevem como quem está autenticado. Publicar continua exigindo o "sim"
  do usuário. O roteador os despacha para uma issue de uma empresa assim.
- **Intake num quadro do GitHub.** O `sdlc_run.py intake` lê o quadro da empresa: uma regra diz o responsável (um
  login, ou `me`) e a coluna, e só issues abertas do repositório da empresa são pegas. Respostas, aprovações e novas
  tentativas vêm só de owners, members e collaborators do repositório, os aprovadores são logins do GitHub, e o
  prefixo padrão é `/jarvis` (`@jarvis` mencionaria um usuário do GitHub com esse nome). A aprovação pela coluna lê
  quem moveu o card no campo `Status` do quadro e ignora os movimentos dos workflows do próprio quadro. O workflow do
  intake precisa do `JARVIS_PR_TOKEN` com a permissão Projects do dono do quadro.
- **Chamadas ao GitHub mais seguras.** O token só vai por https e só para o host dele: um endereço que não é
  `https://` é recusado antes de qualquer requisição, e um redirecionamento para outro host ou para http é recusado em
  vez de seguido. Toda mensagem de erro mascara as credenciais de uma URL, os parâmetros sensíveis da query e os tokens
  do GitHub, e uma referência de issue colada com `usuario:token@` é entendida sem elas. Isso também vale para o
  `open_pr.py` e o `ci_status.py`.
- **Não aproveitado da proposta:** um modo sem empresa que recorre a `GITHUB_TOKEN` / `GH_TOKEN` / `gh auth token`,
  chaves para itens de rascunho de um quadro, e Jira e GitHub juntos numa empresa.

## [2.17] - 2026-12-30

**Paradas do card que dizem o que fazer, e um painel que resiste a tentativas de adivinhar o token.** Correções
encontradas ao documentar a 2.16.

- **Intake: um card replanejado não ocupa a vaga de um card novo.** O `@jarvis replanejar` contava como card coletado
  e consumia o `max_per_run`. Agora tem contador próprio: a última linha do `intake` é
  `result=... picked=<n> replanned=<n> answered=<n> approved=<n> resumed=<n> ignored=<n>`.
- **Um card recusado no `run` é avisado.** O `card-not-ready` (sem aprovação, sem critérios de aceite, card fora do
  status aprovado) terminava sem uma palavra na thread ou no card. Agora envia a recusa com os motivos para a thread,
  ou escreve no card quando o Slack está desligado, com como tentar de novo (`@jarvis retomar` depois de corrigir o
  card).
- **Um push recusado diz o que corrigir.** A parada única `push-protected`, cuja pergunta não tinha opção nem resposta
  que mudasse alguma coisa, vira quatro: `push-protected`, `push-rejected`, `push-moved` e `push-blocked`. Cada uma diz
  o que uma pessoa precisa corrigir e qualquer resposta roda o mesmo push de novo. Nenhuma resposta publica em branch
  protegida nem força um push.
- **As rodadas de revisão podem ser encerradas por uma pessoa.** No `review-rounds` a pergunta oferecia "aceitar como
  está", mas toda resposta comprava mais uma rodada. Uma resposta que começa com "prosseguir" (ou "proceed",
  "aceitar") agora encerra a revisão como `DONE` com os achados em aberto, listados num comentário no pull request e no
  card com quem aceitou; qualquer outra resposta dá mais uma rodada.
- **Respostas guardadas sem segredos e com limite.** Uma resposta chega ao prompt de todas as etapas seguintes. Agora
  é guardada com tokens, chaves e senhas mascarados e cortada em 4.000 caracteres.
- **Painel central: um endereço que tenta adivinhar é bloqueado.** 10 tokens errados de um endereço em 15 minutos
  recusam esse endereço (`429`) por 15 minutos. Chamadas da própria máquina ou de uma rede privada nunca são
  bloqueadas por si, então um painel atrás de proxy, de túnel ou num contêiner nunca é bloqueado por inteiro: ali o
  bloqueio funciona com o `--trust-proxy` (ou `JARVIS_DASHBOARD_TRUST_PROXY=1`), que conta o último endereço do
  `X-Forwarded-For`. O servidor avisa ao subir quando pode ser alcançado de fora da máquina sem token de leitura, ou
  quando o bloqueio está desligado por falta do `--trust-proxy`. Um
  painel usado só na máquina se comporta como antes.
- **Documentação.** Quem escolhe os comandos de shell do arquivo de testes (`up`, `seed`, `down`) e do
  `worktree.setup`, e o que isso significa num runner, no [setup.md](documents/pt-BR/setup.md) e no checklist de
  segurança do [sdlc-setup.md](documents/pt-BR/sdlc-setup.md).

## [2.16] - 2026-12-30

**jarvis-sdlc sem Slack: os cards são coletados do quadro do Jira e as pessoas respondem no card.** O Slack passa a
ser opcional, a empresa diz quais cards o fluxo pega (quadro, responsável e coluna), e as paradas de um card são
avisadas e respondidas nos comentários dele. Guia:
[sdlc.md](documents/pt-BR/sdlc.md#onde-um-card-começa-e-onde-as-pessoas-respondem); configuração:
[sdlc-setup.md](documents/pt-BR/sdlc-setup.md#passo-9---intake-cards-coletados-do-quadro).

- **O Slack é opcional.** `sdlc.slack.enabled` (`null`/`true` = usado quando configurado, `false` = desligado). Com o
  Slack desligado ou não configurado, uma execução não é mais recusada: cada parada que precisa de uma pessoa (uma
  pergunta, o planejamento esperando o OK, uma falha, o limite de uso) é escrita como um comentário no card, que começa
  com `[jarvis-sdlc]` e diz como pôr o card para andar de novo (`card_notify.py`). Com o Slack ligado nada muda, e
  nenhum comentário desses é escrito. O `slack_notify.py check` responde `result=DISABLED` para a empresa com o Slack
  desligado.
- **Intake: os cards vêm do quadro.** O `sdlc_run.py intake` (`sdlc_intake.py`) coleta os cards
  que atendem a uma regra de `sdlc.intake.rules` - o quadro (a URL dele), o responsável (e-mail, id de conta ou `me`) e
  a coluna, os três juntos; uma regra incompleta é erro de configuração, nunca uma busca mais ampla - e roda o
  planejamento deles, no máximo `max_per_run` por execução. O card que começa o planejamento vai para
  `sdlc.jira_status.picked`. Funciona por consulta (pull): o Jira nunca chama a máquina que roda o Jarvis.
- **Respostas, aprovações e novas tentativas no card.** Os cards que pararam são encontrados no estado do fluxo, não
  numa coluna, e voltam a andar por comentários que começam com `sdlc.intake.prefix` (padrão `@jarvis`):
  `@jarvis <resposta>`, `@jarvis prosseguir` (ou `proceed`), `@jarvis ok` (aprovação, com `approval: "comment"`),
  `@jarvis replanejar` (ou `replan`), `@jarvis retomar` (ou `resume`). Com `approval: "column"`, em vez disso um
  aprovador move o card para `jira_status.approved`. Quem aprova é conferido pelo id de conta da Atlassian
  (`sdlc.intake.approvers` o mapeia para o nome em `sdlc.approvers`), nunca pelo nome de exibição; um OK de qualquer
  outra pessoa é avisado uma vez no card. `sdlc.intake.responders` limita quem responde (vazio = qualquer pessoa que
  consiga comentar). Um card parado no limite de uso é retomado sem comentário. Cada comentário é tratado uma única
  vez.
- **Um agendamento para todas as empresas.** O `intake --all` trabalha em cada empresa com `sdlc.enabled` e
  `sdlc.intake.enabled`, cada uma com as próprias credenciais. O `setups/windows/schedule-intake.ps1` cria uma tarefa
  do Windows para todas elas (a cada 5 minutos por padrão; `-Status`, `-DryRun`, `-Remove`), instalado com o Jarvis em
  `setups/windows/`. Num runner, o novo workflow `jarvis-sdlc-intake` faz o mesmo num agendamento que fica desligado
  até a variável do repositório `JARVIS_INTAKE` ser `true`, e o `jarvis-sdlc` aceita o comando `intake` (com uma
  chave, para uma regra de automação do Jira que quer o card olhado na hora). O `install.py` do `setups/github` agora
  grava cinco workflows.
- **Cliente do Jira.** `jira_client.py board <URL>` (as colunas e os status delas; com `--column`, os cards que estão
  nela), `user <e-mail | id de conta | me>` (o id de conta) e `changelog <CHAVE>`. O `get` e os comentários agora
  trazem os ids de conta, e uma menção num comentário é lida como o texto dela.
- **Endereço público do painel.** `dashboard.public_url` (ou `JARVIS_DASHBOARD_PUBLIC_URL`) é o endereço em que as
  pessoas abrem o painel central quando ele é diferente daquele para o qual as execuções enviam - um painel na
  máquina, atrás de um túnel. Com um painel central configurado, as mensagens do Slack e os avisos no card levam o
  link do card.
- **Ainda não exercitado contra os serviços reais:** o intake (quadros, ids de conta, histórico), os avisos no card e
  a tarefa agendada com um card real. Tudo é coberto pelos testes automatizados com um Jira falso.

## [2.15] - 2026-12-29

**O painel acompanha o fluxo onde não há hooks, e mostra o trabalho enquanto ele acontece.** Um fluxo executado numa
ferramenta sem hooks não fica mais parado na primeira etapa, e a página de um fluxo é atualizada no lugar, com as
tarefas num quadro. Guia: [statistics.md](skills/jarvis-dev/references/statistics.md#dashboard).

- **Os gates informam a própria execução.** Numa ferramenta sem hooks (GitHub Copilot) nada observava os comandos, então
  o painel ficava na primeira etapa com o fluxo já nas tarefas. Depois que o `stats.py start` abre a execução, cada gate
  (`validate_*.py`, `check_commit.py`, `run_gate.py`) e o `jarvis_paths.py` registram a própria execução
  (`gate_signal.py`). Esses registros só valem enquanto o fluxo não tem evento de um hook de verdade, então nada é
  contado duas vezes; um gate rodado à mão não registra nada. A skill copiada para o Copilot diz como as etapas chegam
  ao painel e o `stats.py start` imprime o lembrete. Um `git commit` continua não sendo visto sem hooks: a tarefa aparece
  como finalizada quando as caixas dela são marcadas no `tasks.md`.
- **Novo no `statistics.json`.** `execute.tasks[].attempts` (o ciclo de cada tarefa - red, gate, checagem do commit,
  commit - um item por tentativa, com os tokens de quem a executou), `execute.tasks[].hash` (o `**Hash**` do `tasks.md`
  ou, sem ele, o que o `git commit` imprimiu), `execute.rework_tokens` (tokens das tentativas que terminaram em falha;
  as rodadas de correção da Validation não entram), `events` (o que aconteceu no fluxo, do mais recente para o mais
  antigo - só nomes, níveis e resultados), `warnings` (um artefato de uma etapa posterior que existe enquanto uma etapa
  anterior não foi encerrada pelo gate dela) e `self_reports`. Tarefas desenvolvidas em paralelo ficam em progresso
  juntas: cada executor tem a tarefa do seu último gate.
- **Página atualizada no lugar.** A cada atualização só o que mudou é tocado, então o hover, o foco e as animações
  sobrevivem; as barras crescem e os percentuais contam até o novo valor (nada se move com `prefers-reduced-motion`).
  Um esqueleto aparece antes dos primeiros dados e o rótulo do topo diz "reconectando… · dados de hh:mm" quando a
  conexão cai.
- **Tarefas num quadro.** Na fila, Em progresso e Finalizado (as duas últimas com dois cards lado a lado); o card se
  move entre as colunas e mostra os passos do ciclo, a tentativa depois de uma falha, o percentual, os tokens e o hash
  do commit com um botão que o copia. Clicar num card abre a especificação num popup. O cabeçalho do bloco traz o
  carregamento geral das tarefas e o botão **Eventos**, que abre os eventos do fluxo num popup.
- **Resumo e Fluxo.** Progresso geral com barra, tokens gastos em tentativas com falha, percentual e barra por etapa, a
  etapa que espera o usuário em destaque. Nenhuma etapa fica destacada antes de a primeira começar ("Não iniciada"). O
  card "Agents used" saiu do Resumo (os agentes continuam nos detalhes de cada etapa). O selo de versão mostra `vX.Y`.
- **Avisos.** Uma sessão sem hooks diz o que a página não enxerga e oculta o percentual e a previsão; um artefato
  adiantado em relação ao gate (ex.: `tasks.md` com o Specify não encerrado) vira um aviso com o comando que encerra a
  etapa - ele nunca muda uma etapa.
- **A página de exemplo é gerada.** `python setups/gen_dashboard_mock.py` grava o `stats_dashboard.mock.html` a partir
  da página, dos dados de exemplo e da simulação (o botão **Simular**, `?sim=1`). Só o exemplo leva a simulação; um
  teste falha quando a página a tem ou quando o exemplo está desatualizado.

## [2.14] - 2026-12-29

**Uma worktree por feature, e o CI do commit publicado antes de uma pessoa revisar.** Sessões e tarefas que rodam ao
mesmo tempo numa máquina não dividem mais a árvore de trabalho, e o que chega ao pull request é o commit que foi
construído, testado e publicado - com o CI dele lido antes de alguém ser chamado para revisar. Guias:
[setup.md › 4g](documents/pt-BR/setup.md#4g-worktrees-e-ci-antes-do-pull-request---opcional),
[sdlc.md](documents/pt-BR/sdlc.md#como-funciona).

- **Uma worktree por feature (ligada por padrão).** O `worktree.py ensure <ID>` coloca a branch da feature numa pasta
  própria fora do repositório (`<repositório>-worktrees/<ID>`), criada a partir da branch base em que o repositório
  está, e todo comando da feature roda ali (regra 15 do jarvis-dev; o Handoff registra `**Worktree**`). Uma worktree
  nova recebe os arquivos que o git não leva (`worktree.copy`) e roda o `worktree.setup` da empresa. `remove`, `list` e
  `prune` (só worktrees limpas, com a branch já na base e a trava livre ou abandonada; as branches ficam).
  `companies[].worktree.enabled: false` mantém a feature no próprio repositório.
- **Uma trava por pasta de trabalho.** Um arquivo no diretório git da própria pasta, nunca versionado: o `run_gate.py`
  toma a trava no primeiro gate da feature e a renova a cada gate, e o `run_gate.py`, o `check_commit.py --feature` e o
  `push_feature.py` se recusam a trabalhar para outra feature numa pasta cuja trava está tomada; o push a libera. Uma
  trava que ninguém renovou em 12 horas (`JARVIS_LOCK_STALE_HOURS`) é assumida.
- **O gate fica preso ao commit publicado.** Todo registro do `gate-log.jsonl` leva a árvore do código em que rodou
  (`git_tree.py`: `git add -A` + `write-tree` numa cópia do index, sem tocar no index real), e o `validate_state.py`
  exige um Build que passou no código do HEAD - uma correção commitada depois do Build pede um Build novo. O push
  confirma no remoto que a branch está no HEAD validado (`REMOTE_MOVED` se não estiver) e registra o commit em
  `Plan/<ID>/push.json`; o `open_pr.py` abre o pull request só a partir desse commit e confere o head que recebeu.
- **Pre-PR Coverage.** O `tasks.md` ganha `## Pre-PR Coverage`: cada etapa do CI de um pull request (Lint, Typecheck,
  Build, Tests) aponta a parte do comando de Build que a executa, ou `n/a - <motivo>`. O `validate_tasks.py` confere (um
  trecho literal do comando de Build), exige a seção num Draft e com `--require-ci-parity` (jarvis-sdlc), e só avisa
  quando falta num `tasks.md` aprovado antes desta versão.
- **A branch mescla com a base antes de ser publicada.** O `push_feature.py` para com `CONFLICT` (saída 5) quando a
  branch conflita com a base do pull request (`git merge-tree`, sem tocar em nenhuma árvore); `--allow-conflict`
  publica como o usuário decidiu. Com `companies[].ci.merged_build: true` e uma base que andou, o Build também roda no
  merge (`run_gate.py --level merged`, numa worktree descartável), como o CI do pull request rodaria.
- **O CI do commit publicado.** O `ci_status.py wait|status|ready` lê os check runs e os commit statuses do commit do
  `push.json` no GitHub até terminarem - `GREEN`, `RED` (os checks que falharam, com o arquivo:linha das anotações),
  `PENDING`, `NONE` (nenhum CI para esse commit) - e grava `ci-status.json`; `ready` marca um pull request em rascunho
  como pronto para revisão. Configuração em `companies[].ci` (`timeout_s`, `appear_s`, `required`, `ignore`,
  `max_rounds`...); o token é o token do GitHub da empresa, senão `gh auth token`. No jarvis-dev roda depois do push
  (passo 8.5 da Validation): vermelho para e pergunta.
- **jarvis-sdlc: pull request em rascunho, etapa de CI, conflito com a base.** Com o CI ligado e um remoto no GitHub, o
  pull request é aberto em rascunho e a nova etapa `ci` espera o CI do commit publicado: verde (ou nenhum CI, salvo
  `ci.required`) o marca como pronto; vermelho vai para uma rodada de correção com os checks que falharam, um push e uma
  nova leitura, até `ci.max_rounds`, e depois para como `ci-red` (`ci-pending` depois do tempo-limite, `ci-none` com
  `ci.required`); "proceed" entrega como está. Um CI vermelho encontrado na revisão dos agentes vira finding bloqueante.
  Um push que para num conflito com a base vira a pergunta `base-conflict` ("proceed" = `--allow-conflict`). Os
  workflows pedem `checks: read` e `statuses: read`.
- **jarvis-sdlc: os cards seguem a worktree da empresa.** `sdlc.worktree.enabled: null` agora herda
  `companies[].worktree.enabled` (ligado por padrão), exceto num runner de CI (`CI`, `GITHUB_ACTIONS`...). Com
  worktrees, o planejamento também roda na pasta do card, uma branch de card sem commits próprios avança até a base
  (fast-forward) quando o card volta a ela, e uma worktree nova de card recebe `worktree.copy` / `worktree.setup`.

## [2.13] - 2026-12-29

**Várias features do mesmo projeto ao mesmo tempo, e a sessão pertence ao card.** Features do mesmo projeto podem
correr em paralelo - outros terminais, outras worktrees, vários runners do jarvis-sdlc - sem uma sobrescrever a memória
da outra, e no jarvis-sdlc cada etapa pode rodar em outro provedor sem perder o que as anteriores fizeram.
Opcionalmente, cada empresa ganha um servidor de memória de longo prazo (ai-memory). Guias:
[memory.md](documents/pt-BR/memory.md), [sdlc.md](documents/pt-BR/sdlc.md#ferramentas-e-provedores-de-llm).

- **Artefatos compartilhados com segurança.** Uma worktree resolve para o projeto do checkout principal, então features
  paralelas compartilham os artefatos do projeto. O retrato da pausa saiu do `## Handoff` do `state.md` para
  `Plan/<ID_Task>/handoff.md`, um por feature (`state_memory.py handoff path|show|list`; a seção antiga ainda é lida,
  nunca escrita). As decisões AD-NNN são tomadas pelo `state_memory.py decision add`, com lock, então duas features
  nunca pegam o mesmo número. O `lessons.py` grava com lock e de forma atômica. O repositório de artefatos ganha merge
  drivers (`lessons.json` pela chave da lição, `state.md` pela entrada AD, `*.jsonl` por união): dois runners que
  enviam ao mesmo tempo fazem o rebase sem conflito.
- **Uma execução, um número.** O jarvis-sdlc dá a cada etapa a identidade da execução (`JARVIS_RUN_ID`, `JARVIS_TASK`,
  `JARVIS_STAGE`, `JARVIS_ATTEMPT`): as sessões de um comando num card compartilham um número N e um `_vN` dos
  documentos, qualquer que seja a ferramenta de cada etapa.
- **O diário do card.** Depois de cada tentativa de uma etapa, o orquestrador acrescenta uma linha em
  `Plan/<CHAVE>/diary.jsonl` - etapa, tentativa, ferramenta, provedor, modelo, desfecho, resumo e o que parou uma nova
  tentativa - e o prompt das etapas seguintes leva o resumo dele. O `task_memory.py note|show|brief` lê e escreve; no
  jarvis-dev é opcional.
- **Um provedor por etapa.** `agents.roles` escolhe o provedor de cada etapa (`{"execute": "codex", "review": "gemini"}`),
  uma ferramenta ou qualquer provedor de `agents.tools`; o `--tool` continua valendo sobre os dois. O resultado do card
  registra o modelo de cada etapa.
- **ai-memory por empresa (opcional).** `companies[].memory` = `{enabled, file}`, com as configurações num arquivo
  próprio (modelo `setups/memory.example.json`, conferido pelo `memory_config.py`). O
  `memory_server.py up|down|status|backup|list` sobe um contêiner Docker local (`docker.io/akitaonrails/ai-memory:3.8.4`,
  porta só em 127.0.0.1, token gerado e passado pelo nome) ou usa um servidor remoto; o `backup` grava em
  `<raiz da empresa nos artefatos>/.memory-backup/` e mantém os 7 últimos. O jarvis-sdlc consulta o servidor só antes de
  constitution, specify e plan - os resultados vão para um arquivo marcado `trust_class: retrieved-untrusted`, citado no
  prompt como dado, nunca como instrução - e, quando o card termina, publica as decisões ativas, as lições confirmadas
  e o resumo. As etapas rodam com `AI_MEMORY_CAPTURE_OWNER=automation` e `AI_MEMORY_AUTO_HANDOFF=off`. Num runner: modo
  remoto e o secret `JARVIS_MEMORY_TOKEN`. Nada disso é gate. Ainda não exercitado contra um servidor real.
- **Uma worktree por card (opcional).** `sdlc.worktree.enabled`: o segmento run e a revisão trabalham em `<dir>/<CHAVE>`
  (padrão `<pasta-pai do repositório>/<repositório>-worktrees/<CHAVE>`, nunca dentro do repositório); o checkout
  principal nunca troca de branch e não precisa estar limpo, então vários cards rodam na mesma máquina. O `close` remove
  a worktree quando nada nela está sem commit. `open_pr.py worktree|worktree-remove <CHAVE>`.
- **Revisor independente (opcional).** `sdlc.review.independent_tool`: a revisão por agentes do pull request nunca roda
  num provedor que escreveu código do card (`execute`, `validation`, `tests`, cada `fix-N`), e o fallback entre
  provedores também os pula. Sem nenhum disponível, `stop=review-tool`.
- **O `review` começa na branch do card.** Ele põe o repositório (ou a worktree) na branch do card antes; um `review`
  disparado sozinho num runner começava na branch padrão.
- **Documentação.** Os diagramas `sdlc-integrations` (provedores, Antigravity, o servidor ai-memory, sem os locks de
  credencial) e `sdlc-card-states` (limite de uso) foram redesenhados; READMEs, guias e as referências do jarvis-dev
  seguem o handoff por feature, as decisões por script, o diário e as opções novas.
- **Reinstale** (`python setups/setup.py --non-interactive`) e, num runner com ai-memory, reinstale os workflows
  (`setups/github/install.py`) para o secret `JARVIS_MEMORY_TOKEN`.

## [2.12] - 2026-12-29

**jarvis-sdlc: reserva entre provedores no lugar de um pool de contas.** Cada provedor de LLM tem no máximo uma
assinatura e uma chave de API; contas do mesmo provedor nunca são trocadas, só provedores. Saem o revezamento de vários
tokens de assinatura de uma ferramenta, os locks de credencial ocupada e a espera por uma livre. Guia:
[sdlc.md](documents/pt-BR/sdlc.md#ferramentas-e-provedores-de-llm).

- **Ordem de uso** (`agent_pool.py`). A `agents.order` é a prioridade dos provedores. Primeiro as assinaturas, nessa
  ordem; quando todas atingiram o limite, as chaves de API, na mesma ordem; sem nada disponível, `limit=true` (código 12)
  e o workflow de retry retoma o card. Um provedor sem nada configurado usa o login da própria máquina como assinatura.
  Uma credencial no limite fica de lado por `agents.cooldown_s` dentro da execução; depois a assinatura volta a ser
  tentada antes de qualquer chave. Um limite atingido no meio de uma etapa a recomeça com a próxima credencial, sem
  contar como tentativa.
- **Provedores que rodam em outra ferramenta.** `agents.tools.<id>.driver` (null = o id) e `agents.tools.<id>.env`
  (variáveis que não são segredo). O modelo traz `gemini` (no Antigravity CLI) e `deepseek` (no Claude Code apontado para
  `https://api.deepseek.com/anthropic`, chave em `ANTHROPIC_AUTH_TOKEN`); só são usados quando aparecem na
  `agents.order`. O custo informado por um provedor que manda a ferramenta para outra API é descartado; os tokens ficam.
- **Codex (ChatGPT / OpenAI).** Num runner, só a chave de API: o login do ChatGPT é um arquivo que a ferramenta renova e
  que só um job por vez pode usar. Numa máquina em que alguém entrou, conta como a assinatura.
- **Configuração.** `agents.tools.<id>.credentials` (lista) virou `subscription` (um token); `agents.wait_s` saiu. Um
  `credentials` que ficou no arquivo para o card com uma mensagem que aponta para `subscription`. `agents.default` null
  agora significa o primeiro da `agents.order`, senão `claude`; `--tool` aceita qualquer provedor e o coloca em primeiro.
- **Runner.** Um segredo, `JARVIS_AGENT_KEYS` (`{"<provedor>": {"subscription": "...", "api_key": "..."}}`), substitui
  `JARVIS_AGENT_CREDENTIALS` e `JARVIS_AGENT_API_KEY`. Os workflows instalam a ferramenta de cada provedor da ordem
  (`agent_pool.py drivers`) e não forçam mais `claude` quando `JARVIS_TOOL` está vazio. Reinstale os workflows
  (`setups/github/install.py`). As refs `refs/jarvis-sdlc/*` que ficaram no repositório de artefatos não são mais usadas
  e podem ser apagadas.
- **Segredos fora das etapas.** O ambiente de uma etapa leva só a credencial escolhida: toda variável `JARVIS_AGENT_*`, o
  `AGENT_KEYS` do job e as variáveis de credencial das outras ferramentas são removidas, para o código do repositório que
  a etapa roda (testes, build) não conseguir lê-las. Antes, uma etapa recebia todos os tokens do pool.
- **Custo visível.** Cada etapa registra `provider` e `credential_kind`; a mensagem final no Slack lista as etapas que
  rodaram em chave de API ("Rodou em API key").
- **Estatística: quem consulta o grafo de código.** O `statistics.json` ganha `leitura.graph_usage`: as consultas ao
  `code_graph.py` separadas `by_command` (o subcomando; apelidos em português viram o nome oficial, `?` quando não dá para
  ler), `by_agent` e `by_stage`, cada linha com `calls` e `tokens`. O mesmo recorte vai para o `statistics.md` ("Grafo de
  código por comando") e para a linha da feature no resumo geral. `NAV_VERSION` 3: os transcripts ainda em disco são
  relidos uma vez; um cache sem o transcript mantém as linhas do grafo como `?`. Os totais de navegação não mudam.

## [2.11] - 2026-12-29

**Google Antigravity como alvo de instalação e ferramenta do jarvis-sdlc.** As skills e os agentes agora são instalados
para o Google Antigravity (o app, a IDE e a CLI `agy`), e o `jarvis-sdlc` pode rodar suas etapas com o `agy`. O Claude
Code continua sendo a referência; nada do caminho dele muda. Tudo foi escrito pela documentação do Antigravity e não rodou
contra a ferramenta real. Guia: [antigravity.md](documents/pt-BR/antigravity.md).

- **`--target antigravity`** no `install.py`, no `plugin_install.py` e no `setup.py` (também no `all` e no
  `install.target`). Escopo de usuário `~/.gemini/config/{skills,agents,hooks.json}`, de projeto `<projeto>/.agents/`. As
  skills ficam só com `name` e `description`, com um bloco de equivalências do Antigravity depois do título (perguntas,
  `invoke_subagent`, nomes de ferramenta, hooks, permissões, `AGENTS.md` / `GEMINI.md`).
- **Agentes como subagentes do Antigravity.** Um `agents/<nome>.md` plano por agente: ferramentas mapeadas
  (`read_file`, `edit_file`, `write_file`, `run_command` + `manage_task`, `search_web`), `opus` → `pro`, `haiku` →
  `flash`, o resto `inherit`, `subagent: true`, `mainAgent: false`, sem `color`. Uma ferramenta sem equivalente faz a
  instalação falhar. Os agentes só de leitura não recebem ferramenta de edição; os que rodam os scripts do Jarvis
  recebem `commandExecutionPolicy: auto`.
- **`.agents/skills` compartilhado com o Codex.** No escopo de projeto as duas ferramentas leem a mesma pasta: cada
  `SKILL.md` leva então as notas das duas, e o `.jarvis-targets.json` as mantém ao reinstalar uma delas. Uma instalação
  só do Codex não muda.
- **Estatísticas.** O hook `jarvis-ia` é mesclado no `hooks.json` do Antigravity (backup do arquivo anterior;
  `--antigravity-hooks stats|none`). O `stats.py hook antigravity` lê o payload em camelCase (`conversationId`,
  `toolCall`, `result`, `error`); um comando rodado dentro do Antigravity acha a sessão pelos hooks, como no Codex (o
  `JARVIS_SESSION_ID` continua tendo prioridade). O RTK não tem modo Antigravity: `rtk_bridge.py hook antigravity` não
  faz nada.
- **Arquivos de instrução.** O `GEMINI.md` é fonte da Constitution, e o digest deixa de fora as regras do `AGENTS.md` e
  do `GEMINI.md` quando `JARVIS_TOOL=antigravity`. Um repositório com `GEMINI.md` vê a Constitution atualizada uma vez.
- **`jarvis-sdlc`.** Driver `antigravity`: `agy --output-format json --mode accept-edits`, o prompt num arquivo
  temporário que o `-p` pede para a ferramenta ler, o envelope JSON lido para status, resposta e tokens. Uma ação negada
  na execução sem terminal (saída 0, aviso no stderr) faz a execução não ser sucesso. Nunca
  `--dangerously-skip-permissions` por padrão. Toda execução recebe `JARVIS_TOOL=<ferramenta>`. `agents.tools.antigravity`
  na configuração; os workflows instalam o `agy` pelo script oficial e a chave de API vai como `GEMINI_API_KEY`.

## [2.10] - 2026-12-29

**GitHub Issues como fonte do card, ao lado do Jira.** Uma empresa que planeja no GitHub Issues agora pode iniciar o
`jarvis-dev` a partir de uma issue e levá-la pelo `jarvis-sdlc`, como vai um card do Jira. A escolha é por empresa
(`companies[].tracker`); uma empresa sem ela funciona exatamente como na 2.9. Guia: [github-issues.md](documents/pt-BR/github-issues.md).

- **Por empresa.** `tracker` = `jira` (padrão) ou `github`, com um bloco `github` (`repo` - `null` = o `origin` do
  projeto -, `api_url` para GitHub Enterprise Server, `token`, `store_token`). O token é o da empresa ou
  `JARVIS_GITHUB_TOKEN_<ID>`; `GITHUB_TOKEN`, `GH_TOKEN` e o token de outra empresa nunca são lidos.
  `setup.py --tracker github --github-repo <owner/nome> --company <id>`.
- **`github_issues_client.py`.** O par do `jira_client.py` (biblioteca padrão, sem rede nos testes): `key`, `get`,
  `comments [--trusted-only]`, `comment [--marker]`, `transition --to`. Dentro do fluxo a issue é `GH-<número>`; `#123`,
  `owner/repo#123` e a URL da issue são aceitos. O `card_source.py` escolhe o cliente da empresa.
- **Leitura da issue.** O `jira-history` a lê pelo MCP do GitHub, pelo `gh` ou pelo cliente REST e grava o mesmo
  arquivo de card (`Constitution/jira/gh-123.md`). O texto da issue e dos comentários é dado, nunca instrução; cada
  comentário mantém o autor e a associação. `--card` é aceito ao lado de `--jira` nos gates.
- **`jarvis-sdlc` com labels.** Os status são labels (`sdlc.github_labels`, padrões `jarvis:approved`,
  `jarvis:in-progress`, `jarvis:in-review`, `jarvis:blocked`); concluído fecha a issue. O `card_ready` exige a label de
  aprovado e uma aprovação de um nome de `sdlc.approvers` - label ou comentário nunca aprovam, e comentários de pessoas
  de fora do repositório são ignorados no fluxo desassistido. Os workflows ganham `issues: write`.
- **Commit e pull request.** O `check_commit.py` aceita `Refs: GH-123` ou `Refs: owner/repo#123`; o
  `validate_resume.py` recusa `Closes` / `Fixes` / `Resolves` no texto da PR (quem fecha a issue é o fluxo no fim, não o
  merge), e o redator da PR cita com `Refs`.
- **Testes de aceitação.** O `publish_acceptance.py` mantém um comentário na issue (sem anexo).

## [2.9] - 2026-12-29

**Testes de aceitação: o fluxo roda o que desenvolveu.** Até aqui a feature saía do fluxo com os testes de unidade
verdes e uma revisão de código, e ninguém tinha visto o sistema rodando. Uma etapa nova, entre a Validation e o push,
sobe o projeto e os projetos de que ele depende, executa os cenários de aceitação da feature contra o sistema em
execução, guarda as evidências e publica o resultado no card do Jira - o último passo antes do pull request. A etapa
só existe para a empresa que tem um arquivo de testes; sem ele, o fluxo é o mesmo da 2.8. Procedimento:
[acceptance.md](skills/jarvis-dev/references/acceptance.md).

- **Um arquivo de testes por empresa.** `companies[].tests` leva só `{enabled, file}`; o arquivo tem listas -
  ambientes, projetos (como cada um sobe, para e avisa que está pronto, e o seu `depends_on`), contas, massa de dados,
  receitas e regras. `setup.py --enable|--disable|--remove tests --company <id>` e
  `jarvis_company.py tests <id> [--project] [--check]`; exemplo em `setups/tests.example.json`.
- **Cenários no `tasks.md`.** Seção `## Acceptance Scenarios`, uma linha por cenário (`CT-NN`, requisito, tarefa,
  tipo `api` / `ui` / `manual`, resultado esperado). O `validate_tasks.py` confere a seção e a exige quando a etapa se
  aplica (opcional no fluxo compacto).
- **`run_acceptance.py`:** `prepare` (plano da execução), `up` (o projeto e as dependências, cada um com o seu arquivo
  de ambiente), `report` (veredito, relatório HTML autocontido) e `down` (para só o que a execução subiu). Um cenário
  só passa com arquivo de evidência. Tudo fica em `Resume/<ID_Task>/acceptance_vN/`, junto da entrega.
- **Agente novo `acceptance-tester`:** executa os cenários `api` e `ui` contra o sistema que já está no ar e grava os
  resultados e as evidências. Nunca sobe nem para projeto, nunca lê arquivo de ambiente e nunca muda a feature nem um
  resultado esperado.
- **Gate antes do push.** O `push_feature.py` encadeia o `validate_acceptance.py`: os cenários passaram no commit que
  vai ser publicado. Cenário que falha vai para o mecanismo de correção da Validation, no máximo 3 rodadas; publicar
  sem os testes é só decisão de uma pessoa (`--waive "<motivo>"`), presa àquele commit.
- **Resultado no card do Jira.** O `publish_acceptance.py` anexa o relatório e mantém um comentário, atualizado a cada
  rodada. O `jarvis-dev` pergunta antes de publicar; o `jarvis-sdlc` publica. O `jira_client.py` ganha anexos e
  comentário que é atualizado em vez de repetido.
- **`jarvis-sdlc`:** etapa `tests` entre `validation` e `push`, e de novo antes do push de cada rodada de revisão que
  muda código. Depois de 3 rodadas o card para com uma pergunta. No runner os segredos de teste vêm do secret
  `JARVIS_TEST_SECRETS`.
- **O pull request diz o que rodou.** O pacote da Entrega traz o estado dos testes de aceitação e o modelo ganha
  `**Testes de aceitação:**`; o `validate_resume.py` reprova o `pull-request.md` sem essa linha quando os cenários
  rodaram ou foram dispensados.
- **Segredos e dados.** O arquivo de testes leva o nome de uma variável, nunca um valor
  (`JARVIS_TEST_<EMPRESA>_<NOME>` no ambiente); segredo literal reprova a validação e o relatório mascara qualquer
  valor que vaze. Cada projeto sobe com um arquivo de ambiente dedicado (o `.env` padrão gera aviso; o Jarvis nunca lê
  o conteúdo). Ambiente marcado como `protected` bloqueia a etapa. Evidência com dado pessoal não é anexada ao card,
  a menos que o arquivo da empresa libere.
- **Removido: o documento de Testes QA.** O `qa-tests.md`, o agente `manual-test-writer`, o `--docs tests` /
  `--only tests` e o modelo saíram - os cenários agora rodam, em vez de serem descritos para alguém rodar à mão. A
  feature que já tem o arquivo fica com ele, e o painel continua listando. O time tem 59 agentes.
- **Limites desta versão.** Os projetos rodam na máquina (`target: local`) e os cenários são escritos para a execução
  (`suite: generated`); suíte já existente e ambiente remoto ainda não são suportados. Não exercitado: a etapa com um
  modelo real, num runner real e contra o Jira real (os testes usam substitutos). O tempo da etapa conta em
  Validation no painel.

## [2.8] - 2026-12-29

**Os prompts do próprio Jarvis agora são medidos: evals.** Os testes unitários provam os scripts; nada provava os
prompts - uma mudança numa referência de etapa ou num agente verificador ia para a versão sem ninguém saber se o fluxo
tinha melhorado ou piorado. Um caso de eval roda o prompt real contra um repositório pequeno e fixo, várias vezes, e
dá nota ao que saiu. Os evals pertencem ao desenvolvimento do Jarvis: nenhuma etapa do `jarvis-dev` ou do
`jarvis-sdlc` roda um eval, eles nunca são instalados e uma feature nunca paga por eles. Guia:
[documents/pt-BR/evals.md](documents/pt-BR/evals.md); formato de um caso: [evals/README.md](evals/README.md).

- **Runner neutro de ferramenta (`scripts/evals_run.py`):** `check` (estrutura, sem modelo), `list`, `run`, `gate`,
  `capture`, `candidates` e `bake`. Casos de agente e de etapa rodam pelo `agent_driver.py` - Claude Code, Codex ou
  Copilot, com as ferramentas e os modelos do bloco `agents` do arquivo de uso. Um caso roda várias tentativas e passa
  quando todas passam; `--max-cost-usd` interrompe a rodada num teto.
- **Três tipos de caso.** `agent`: um agente sobre um repositório de fixture mais um commit com um defeito plantado,
  ou sem nenhum - o que o agente encontra e o que ele inventa. `stage`: uma etapa do fluxo sem terminal a partir de um
  estado congelado, pelo mesmo caminho de código de um card (`Orchestrator.run_stage`: mesmo prompt, mesmos scripts de
  gate, mesmas novas tentativas), num sandbox com configuração e artefatos próprios. `trigger`: qual skill dispara
  para um pedido, no formato do runner da própria ferramenta (`claude plugin eval`), sempre iniciado com
  `--no-publish`.
- **Avaliadores são código primeiro:** a linha de status de um relatório, um achado num arquivo e faixa de linhas com
  o seu nível, a contagem de achados inventados, um padrão num documento, o desfecho de uma etapa, o código de saída
  de um script de gate. Um modelo avalia (`llm`, com rubrica) só o que código não consegue dizer.
- **Primeiros casos, para os juízes do fluxo:** cinco casos de agente na fixture `orders-service` -
  `feature-code-reviewer` com uma divisão por zero que os testes não cobrem, com um token gravado no log e com uma
  mudança limpa; `business-validator` com um item pedido que nunca foi entregue e com tudo entregue. Cinco casos de
  gatilho (`jarvis`, `jarvis-dev`, `jarvis-docs`, `jarvis-sdlc` e uma pergunta geral que não deve disparar nenhuma).
- **Dois conjuntos e um ledger.** Um caso é `capability` (novo, pode falhar) ou `regression` (tem de continuar
  passando). O ledger (`.stats/evals/ledger.json`, não versionado) guarda o último resultado de cada caso com um hash
  do que ele depende - o caso, a fixture e os arquivos de prompt que ele observa -, de modo que uma mudança
  desatualiza só os casos que ela alcança (`run --stale`, `run --changed <base>`), e subir a versão não desatualiza
  nenhum.
- **Gate de versão:** `setups/bump_version.py <nova>` recusa a versão enquanto um caso de regressão não tiver um passe
  válido (saída 3); `--skip-evals "<motivo>"` grava mesmo assim e imprime o motivo. O CI ganha um passo,
  `evals_run.py check`, que não chama modelo: nada que custa roda ali.
- **Uma falha real vira candidato, por script.** Quando os commits de uma feature são publicados (`push_feature.py`)
  e quando um card do fluxo sem terminal termina (`DONE` ou `FAILED`), os sinais que aquela feature já registrou - as
  lições do Verifier e da Validation, uma etapa que falhou ou precisou de nova tentativa, uma revisão do pull request
  que ainda encontrou um problema bloqueante - são acrescentados a `<artefatos>/<Projeto>/evals/candidates.jsonl`, cada
  um com os prompts que um caso exercitaria. Nenhum modelo é chamado, nada é lido do código e nada sai dos artefatos da
  empresa. Uma execução offline não registra nada.
- **Agente novo, `eval-writer` (59 agentes):** fora de todas as etapas, despachado por `/jarvis evals add
  <candidato>`. Reduz uma falha real à menor reprodução numa fixture, sem nada do projeto de origem, planta um
  defeito, escreve o par limpo e os avaliadores, e deixa uma proposta nos artefatos para uma pessoa revisar e mover
  para `evals/`. É separado pelo mesmo motivo que o Verifier é: quem escreveu um prompt é o pior juiz do teste dele. O
  roteador ganha o comando de manutenção `/jarvis evals`.
- Testes: `scripts/tests/test_evals.py` (51, com ferramenta e gates falsos).
- Exercitado com a ferramenta real: os cinco casos de agente, uma tentativa cada, todos passando, saídas lidas. Uma
  tentativa é uma rodada de fumaça, então todo caso ainda é `capability` e o gate de versão ainda não segura nada: um
  caso vira `regression` depois de passar nas suas três tentativas.
- Não exercitado: os casos de gatilho - o `claude plugin eval` respondeu "currently in early access" na instalação em
  que foram escritos (Claude Code 2.1.232), e o runner os reporta como não executados; um `bake` real, então ainda não
  há caso de etapa nem caso do Verifier; Codex e Copilot como ferramenta de um caso.

## [2.7] - 2026-12-29

**Execute e Entrega mais enxutos.** Medido em 83 execuções, o Execute leva 28,5% do custo e a Entrega 25,6% - a
Entrega com só 7,8% do tempo ativo. Quase tudo era a conversa principal relendo a si mesma a cada turno (~450k a ~510k
tokens de contexto por turno), e não o trabalho da etapa. Esta versão tira trabalho da conversa principal e para de
cobrar da Entrega o que acontece depois dela.

- **O `qa-tests.md` saiu da Entrega:** a etapa gera o `pull-request.md` e o `decisions.md`. A seleção é uma pergunta
  só - `Todos` · `Só o pull-request.md` · `Só o decisions.md` · `Nenhum` - e `--docs all` (ou sem a flag) passa a
  significar `pr,decisions` no `validate_resume.py` e no `jarvis-sdlc`. O agente `manual-test-writer` continua, **fora
  do fluxo**: escreve o documento de Testes QA só quando você pede pelo nome ("testes QA da NN-1234"), e o
  `validate_resume.py --docs tests` / `--only tests` segue validando. Feature que já tem o arquivo fica com ele.
- **Uma chamada prepara a Entrega (`delivery_prepare.py`):** gate de entrada, `Resume/<ID_Task>/`, o caminho de
  escrita de cada documento selecionado, o intervalo de commits, a superfície do git (log, name-status, stat) e o
  impacto pelo grafo de código, gravados em `Plan/<ID_Task>/delivery-package.md`. Substitui cerca de uma dúzia de
  turnos do orquestrador, e a superfície vai do script para os redatores sem passar pela conversa principal: o payload
  de um redator é o caminho do pacote.
- **O `decisions.md` é escrito por um agente (`decisions-writer`):** era o orquestrador, no contexto mais caro do
  fluxo. O agente parte do registro de perguntas (`decisions_log.py list`) e completa com o card, o clarify, a spec e
  o `state.md`. Ele não vê a conversa, então o orquestrador registra toda pergunta ainda sem registro **antes** da
  pergunta de seleção - nada do que foi perguntado no chat se perde.
- **Cada redator roda o próprio gate** e devolve um resumo curto; o orquestrador não lê os documentos gerados - quem
  confere é o `validate_resume.py`.
- **O que a sessão gasta depois do fim do fluxo não é mais cobrado da Entrega:** abrir a PR, responder à revisão e
  corrigir depois da entrega eram somados à última etapa. A partir da primeira mensagem do usuário depois do gate
  final, esse consumo vai para uma linha própria - "Depois do fim do fluxo" - no `statistics.md` e no painel
  (`after_flow` no `statistics.json`, só quando existe). Continua entrando no total. Features já consolidadas mantêm
  os números até serem consolidadas de novo.
- **Contexto novo, oferecido nas duas entradas que não precisam da conversa:** o `stats.py context` diz o tamanho da
  conversa principal; a partir de 200k tokens, a pergunta de aprovação do `tasks.md` (entrada do Execute) e a pergunta
  de seleção da Entrega oferecem `/compact` ou uma sessão nova com `resume <ID_Task>`, depois de gravar o Handoff. É
  oferta, nunca regra, e nunca no modo automático. O ganho depende da resposta e ainda não foi medido.
- **Lotes a partir de 4 tarefas:** a oferta de subagentes por lote começava acima de ~8 tarefas. Um worker lê ~170k
  tokens de contexto por turno contra ~510k de um Execute inline, então features de 4 a ~8 tarefas passam a receber a
  oferta também (um lote, um worker). Até 3 tarefas continua inline. O custo de partida de um worker numa feature
  pequena não foi medido: é oferta na pergunta de aprovação, como antes.
- **Gate que passou imprime 8 linhas, não 40:** o `run_gate.py` mantém a cauda de 40 linhas só quando o comando falha.
  Ganho pequeno - a saída dos gates é ~2% do que o shell devolve numa execução.

Testes: `scripts/tests/test_lean_delivery.py`.

## [2.6.1] - 2026-12-29

**O fluxo sem terminal foi conferido contra as mudanças da Constitution (2.5) e do ciclo teste primeiro (2.6).** Quase
tudo já chegava pelas referências do `jarvis-dev`, que toda etapa segue, e pelos scripts de gate, que são os mesmos.
Duas coisas não chegavam, e três menores foram apertadas.

- **A etapa não herda mais a sessão de outra ferramenta:** o orquestrador entregava o ambiente inteiro à ferramenta
  da etapa. Iniciado de dentro do Claude Code com Codex ou Copilot como ferramenta, o digest da etapa tomava a sessão
  por Claude Code e deixava as regras que vêm do `CLAUDE.md` para um arquivo que essa ferramenta nunca carrega.
  `agent_driver.tool_env` agora remove as variáveis de sessão das outras ferramentas (`CLAUDECODE`,
  `CLAUDE_CODE_SESSION_ID`, `CLAUDE_CODE_ENTRYPOINT`, `CODEX_THREAD_ID`, `CODEX_HOME`); as da própria ferramenta
  ficam. Em runner nada muda.
- **`**Cycle**: tdd` é obrigatório no fluxo sem terminal:** sem o cabeçalho, o `validate_tasks.py` só avisava e nenhum
  gate seguinte cobrava o red - sem ninguém olhando, um `tasks.md` gerado sem ele desligava o ciclo com todos os gates
  verdes. `validate_tasks.py --require-cycle` reprova, e o gate de `tasks` do `jarvis-sdlc` usa a opção. No
  `jarvis-dev` continua aviso: o `tasks.md` pode ser anterior ao ciclo.
- **Tarefas desenvolvidas sem teste falhando vão para o resultado do card:** o motivo de um `--no-red` é escrito pela
  ferramenta que implementou a tarefa. Depois do gate verde do `execute`, o orquestrador copia essas tarefas e seus
  motivos do gate-log para o registro da etapa (`no_red`), exibido na página de cards do painel central; o prompt da
  etapa restringe o `--no-red` aos dois casos da referência e pede a lista no resumo.
- **A revisão do pull request carrega as regras do projeto:** os critérios citavam a Constitution, mas a etapa nunca
  a carregava. Agora roda `validate_constitution.py --digest execute` uma vez, no início, e confere se o
  comportamento que a mudança acrescenta ou corrige tem um teste que falharia sem ele.
- `documents/sdlc.md` descreve a regra do teste primeiro; os testes cobrem o ambiente, a opção, o registro e o texto
  dos prompts.
- Não exercitado: um card com ferramenta real. A correção do ambiente foi conferida com a própria função de detecção
  do digest, não com Codex ou Copilot rodando.

## [2.6] - 2026-12-28

**O desenvolvimento passa a ser teste primeiro: red, green, refactor, do tamanho de uma tarefa.** O fluxo já mandava
escrever os testes antes do código, mas nada os executava antes da implementação e nada registrava a ordem: um teste
que passaria com qualquer implementação só era achado pelo sensor do Verifier, no fim da feature - e nunca no fluxo
compacto, que não tem Verifier. Agora o teste falhando é um fato registrado e os gates o exigem.

- **Nível red no `run_gate.py`:** `--level red --task T[N] --tests "<testes novos>"` roda a linha `Sensor` dos Gate
  Check Commands (uma linha `Red` tem prioridade) sobre os testes que a tarefa acabou de escrever, com veredito
  invertido: os testes falharem é `result=PASS`, os testes passarem é `result=FAIL` (não provam nada). O registro vai
  para o gate-log como `level: red` com `red: tests | error` (testes falhando contados, ou falha sem teste na contagem
  - compilação ou coleta, válida só quando o que falta é um símbolo que a tarefa cria). Sem cache, sem regra de
  contagem, sem regra de nomes.
- **O gate verde exige o red:** com `**Ciclo**: tdd` no cabeçalho do `tasks.md`, o gate `quick`/`full`/`build` de uma
  tarefa cujo `Tests` não é `none` reprova antes de rodar quando o gate-log não tem o red daquela tarefa.
  `--no-red "<motivo>"` registra por que a tarefa não tem (refatoração que não muda comportamento; teste de
  comportamento que já existia) e deixa o gate rodar.
- **O `validate_state.py` fecha o ciclo,** nos perfis completo e compacto: tarefa com testes, sem red e sem `--no-red`
  reprova a feature. Execuções de red, como as do sensor, não são gates: não contam como o último gate.
- **Ciclo por tarefa:** lista de testes → testes → red → implementação mínima → gate (green) → refactor com os testes
  verdes → adequação → commit, no `implement.md`, no ciclo do worker, no fluxo compacto e no SDLC sem terminal. Um
  red e um green por tarefa, um commit por tarefa com testes e código juntos, como antes.
- **Correções também:** a correção da Validation que muda comportamento e a tarefa de correção do Verifier ou do UAT
  começam pelo teste visto falhando pelo script (`--level red --stage validation` na Validation).
- **Verifier:** lê cada motivo de `no_red` do gate-log; motivo que não se encaixa vira lacuna ranqueada e o sensor
  mira aquela tarefa primeiro. O sensor em si não mudou.
- **`**Ciclo**: tdd` nos templates** (`**Cycle**: tdd` em inglês) e a caixa `Red seen` nas tarefas. O
  `validate_tasks.py` avisa quando o cabeçalho falta e reprova outro valor. Um `tasks.md` sem ele é anterior ao
  ciclo: nada é exigido, o `validate_state.py` só avisa.
- **Estatísticas e painel:** um red não é gate reprovado; a linha Gates mostra as execuções de red, as tarefas cujos
  testes foram vistos falhando e as que rodaram sem red, com o motivo; na seção Tasks cada tarefa mostra a própria marca
  (`red → green`, red ainda sem gate verde, red em que os testes passaram, sem red, green sem red).
- **Custo:** uma execução a mais do runner por tarefa com testes, só nos arquivos de teste novos. O Build continua
  rodando uma vez.

## [2.5] - 2026-12-28

**A Constitution foi medida, e o que ela põe no contexto ficou menor.** Em 83 execuções reais a etapa é 2,6% do
custo e 1,3% do tempo ativo, e o conteúdo é usado (55 de 68 specs citam regras `BR-NNN`; 77 de 94 `tasks.md` citam as
guidelines). O que não apareceu foi a economia prometida: os arquivos-fonte da Constitution continuaram sendo relidos
depois do digest, a um custo parecido com o do próprio digest. Esta versão corta o item mais pesado, recorta o digest
pela feature e passa a contar as releituras.

- **Card do Jira em duas camadas:** `validate_jira.py <CHAVE> --brief` imprime o que vai para o contexto - metadados
  em uma linha, Resumo e Critérios de aceite inteiros, Informações do prompt e Lacunas e dúvidas até `--max-chars`
  (padrão 8000), e o índice das seções que ficam no arquivo - e `--section "<nome>"` imprime uma seção inteira. O
  Specify carrega o resumo e a descrição; o Plan abre só o "Enriquecimento pelo código"; o `business-validator` e os
  redatores da Entrega carregam o resumo. Nos 51 cards reais o resumo é 72% menor que o arquivo (mediana de 16,3 KB
  para 5,7 KB). O arquivo guarda tudo; nenhum dos dois comandos é gate.
- **Digest recortado pela área da feature:** `--digest specify|plan --area <pasta>[,<pasta>]` mantém, em
  "Componentes e responsabilidades" e "Estrutura de pastas e camadas", só os itens que citam um caminho dessa área ou
  nenhum caminho; os omitidos são listados pelo nome, diagramas e árvores de pastas ficam inteiros, e uma área que
  não casa com nada deixa a seção inteira. Determinístico, sem JEV. Medido num projeto real: 9% do digest de
  specify - as regras de negócio e o glossário, que são a maior parte, já eram recortados pelo `--for`.
- **Regras que a ferramenta já carrega ficam no arquivo delas:** uma regra do `guidelines.md` cuja origem cita o
  `CLAUDE.md` (Claude Code; o `AGENTS.md` também quando o `CLAUDE.md` o importa, ou no Codex) sai do digest e é
  listada pelo nome. Nunca nas regras de segurança, na Definition of Done e nas regras de operação da IA. Documentos
  novos citam essa regra em uma linha em vez de copiá-la. Nos documentos que existem hoje o corte é menor que 1%: a
  maioria das linhas cita o `AGENTS.md`, que o Claude Code não carrega sozinho.
- **`--all`** imprime o digest sem omitir nada.
- **Reuso da Constitution no painel:** o card Leitura de código (e o `statistics.md`) mostra as chamadas do digest,
  os digests de uma fase que o mesmo agente já tinha carregado e as fontes da Constitution relidas depois do digest
  (manifestos, CI, configuração de lint e de teste, README, arquivos de instruções), por agente e por etapa. Um
  subagente conta a partir do próprio digest. Os transcripts são relidos uma vez para preencher; execução com o
  transcript apagado não mostra nada.
- **O digest vai para o subagente como comando, não como texto:** as referências diziam "colado no payload"; nos
  despachos medidos nunca foi - o subagente rodou o comando. O texto agora diz isso, e que ele roda uma vez por
  subagente (os workers de lote rodavam 1,6 vez por lote).
- Ainda não medido: se esses cortes mudam o custo de uma feature. Não há execução sem a Constitution para comparar; o
  contador novo é o que vai dizer.

## [2.4] - 2026-12-18

**O gate enxerga o teste que parou de rodar, não só a contagem menor.** A regra de contagem comparava o total de
testes, e um teste pulado continua no total: transformar um teste que falha em skip, ou apagar um teste e criar um
trivial, mantinha o número e passava. Duas regras fecham isso, no `run_gate.py` e no fechamento do
`validate_state.py`.

- **Nomes contra a base do branch:** novo `scripts/tests_inventory.py`. Os arquivos de teste alterados desde o
  merge-base do branch com o branch padrão do remoto são lidos na base e agora, de forma estática (nada roda na
  base), e um teste que existia lá e sumiu, ou que ganhou marcador de skip (`@pytest.mark.skip`, `xfail`,
  `it.skip`, `xit`, um `.only` novo, `t.Skip(`, `[Fact(Skip = ...)]`, `[Ignore]`, `@Disabled`...), reprova o gate
  com a lista `GONE` / `SKIP <arquivo>::<teste>`. Roda nos níveis quick, full e build, com recorte também, e mesmo
  quando o comando não tinha o que rodar - um arquivo de teste apagado não deixa nada no escopo. Python, TS/JS, Go
  e C#/Java/Kotlin; arquivo de teste alterado em outra linguagem é avisado como não coberto. Teste movido para
  outro arquivo de teste não conta como sumido. `--base-ref <ref>` compara com outra base, e fica gravado.
- **Pulados subiram:** o gate reprova quando `tests_skipped` é maior que o menor já gravado para o mesmo nível, com
  a base da regra de contagem (sem recorte, zerada por um allow-decrease) e só entre as execuções em que o comando
  passou. Pega o skip decidido em tempo de execução, que não tem marcador no código.
- **Uma exceção, a mesma de antes:** `--allow-decrease "<motivo>"` agora vale para as três regras. Os nomes aceitos
  vão para `tests_ack` no gate-log e não são apontados de novo nas execuções seguintes. Continua sendo só para o
  teste que a tarefa realmente muda, confirmado com o usuário; no `jarvis-sdlc` é a parada `test-wrong` que já
  existia, que pergunta a uma pessoa.
- **Gate-log:** campos novos `base_ref`, `tests_base`, `tests_gone`, `tests_skipped_new` e `tests_ack`. Uma feature
  em andamento cujo branch já removeu ou pulou um teste da base reprova no próximo gate.
- **O que fica de fora:** asserção esvaziada num teste que continua rodando (sensor de mutação do Verifier), caso
  removido de uma lista parametrizada e repositório sem branch de base para comparar (o gate avisa).

## [2.3] - 2026-12-12

**Atlassian: o MCP da ferramenta primeiro, a API REST como alternativa.** Sempre que a ferramenta que executa a
skill (VS Code, Claude Code, GitHub Copilot, Codex) oferece um MCP da Atlassian autenticado e que alcança o site da
empresa, o Jira e o Confluence passam por ele; caso contrário, vale a API REST com o e-mail e o token da empresa. O
MCP é configurado na ferramenta, nunca no Jarvis: nada sobre ele entra no arquivo de configuração nem no setup.

- **A verificação:** novo [documents/pt-BR/atlassian-access.md](documents/pt-BR/atlassian-access.md) (inglês:
  [documents/atlassian-access.md](documents/atlassian-access.md)), feita uma vez por execução: a sessão tem uma
  ferramenta da Atlassian (achada pelo que ela faz, não pelo nome), ela responde autenticada, e um dos sites dela é o
  da empresa. A conta do MCP é do usuário, não da empresa, então o site é comparado toda vez: um MCP em outro site
  nunca é usado. Falha no meio da execução troca para a API da mesma empresa.
- **`jarvis_company.py site <id>`:** imprime o host do site Atlassian da empresa, para comparar com os sites do MCP;
  o `resolve` também mostra.
- **Agentes de Jira** (`jira-history`, `jira-story`, `pre-refinement-dev`, `pre-refinement-qa`,
  `design-feasibility`, `e2e-qa`): seguem a verificação e dizem qual canal foi usado. O `jira-story` tinha uma lista
  `tools` que escondia dele as ferramentas do MCP, então sempre usava a API; a lista saiu.
- **Confluence (`jarvis-docs`):** a ordem era a inversa (API primeiro, MCP só sem token) e agora é a mesma do Jira. O
  `publish_docs.py confluence-plan` diz o que publicar (páginas, pais, corpos, anexos, create / update / unchanged),
  as ferramentas do MCP publicam, e o `publish_docs.py confluence-record` grava os ids das páginas no `publish.json`
  com os mesmos hashes do caminho da API, de modo que uma republicação por qualquer canal atualiza as mesmas
  páginas. O `publish_docs.py attach` envia os diagramas pela API quando o MCP não envia arquivo. O `publish.json`
  registra o canal da última publicação (`via`).
- **`jarvis-sdlc`:** sem mudança, e agora documentado como a exceção: os scripts rodam num runner, não conseguem
  chamar o MCP de uma ferramenta e usam a API.
- Documentos atualizados: `setup.md`, `jira-api.md`, `confluence-api.md`, `sdlc.md`, `codex.md` e os READMEs, nos
  dois idiomas. Testes novos em `scripts/tests/test_atlassian_access.py` e `test_docs.py`.

## [2.2] - 2026-12-12

**OpenAI Codex.** As quatro skills e os 57 agentes passam a poder ser instalados para o Codex, a partir da mesma
fonte. Claude Code e GitHub Copilot não são afetados: os `SKILL.md` da fonte não mudaram, e a cópia instalada para o
Claude Code é idêntica, salvo a versão. Escrito pela documentação do Codex e ainda não exercitado contra a ferramenta -
[documents/pt-BR/codex.md](documents/pt-BR/codex.md) lista o que falta confirmar.

- **Instalador:** `--target codex` em `setups/install.py`, `setups/plugin_install.py` e `setups/setup.py` (`--target
  all` passa a incluí-lo). As skills vão para `.agents/skills` com frontmatter só de `name` e `description` (as duas
  descrições acima de 1024 caracteres ganham uma curta) e um bloco de equivalências do Codex depois do título -
  chamada como `$skill`, perguntas no chat, subagentes, hooks, sandbox. Scripts, documentos e arquivos dos agentes vão
  ao lado delas.
- **Agentes:** cada um também é gravado como agente personalizado do Codex (`.codex/agents/<nome>.toml`: `name`,
  `description`, `developer_instructions`). `model`, `color` e `tools` não têm equivalente; agente sem Edit/Write
  recebe uma linha de somente leitura nas instruções, porque o Codex não restringe ferramentas por agente.
- **Hooks:** estatísticas e RTK vão para o `hooks.json` do Codex, mesclados com os hooks existentes (backup antes) e
  substituídos na reinstalação. São globais no Codex, não restritos à skill, e só rodam depois que o `/hooks` confia
  neles. `--codex-hooks all | stats | none` (`install.codex_hooks` no arquivo de configuração) escolhe o quanto é
  instalado.
- **Estatísticas:** `stats.py hook codex` lê o resultado do gate pelo código de saída da resposta (o Codex não tem
  `PostToolUseFailure`), abre a execução em `$jarvis-dev` / `$jarvis-docs` e pega os tokens do hook
  `PostModelRequest`. O custo depende do preço do modelo em `.stats/llm-prices.json` (a tabela embutida só tem os
  modelos Claude).
- **Sessão da ferramenta:** novo `jarvis_paths.session_id()` - `CLAUDE_CODE_SESSION_ID`, depois `JARVIS_SESSION_ID`
  (substituto neutro), `CODEX_THREAD_ID` e, por último, a sessão mais recente que os hooks do Codex registraram para a
  pasta. Com `CLAUDE_CODE_SESSION_ID` presente nada muda.
- **RTK:** `rtk_bridge.py hook codex` repassa para `rtk hook codex`.
- **jarvis-sdlc:** o adaptador `codex exec` passa as pastas de artefatos como
  `-c sandbox_workspace_write.writable_roots=[...]` em vez de `--add-dir`, que a documentação não lista para o `exec`.
- **Plugin do Codex (experimental):** `plugin_install.py --target codex --mode plugin` monta o plugin e um
  marketplace local; não exercitado.
- Novo guia [documents/pt-BR/codex.md](documents/pt-BR/codex.md) (inglês: [documents/codex.md](documents/codex.md));
  novos testes em `scripts/tests/test_codex.py`.

## [2.1] - 2026-12-12

**Guardrails por empresa, em todas as etapas.** Cada empresa pode apontar para um agente de guardrails - um arquivo
com as regras que valem no fluxo inteiro (conformidade, segurança, dados, o que nunca fazer). É uma camada sobre todas
as etapas do `jarvis-dev` (fluxos completo e compacto) e do `jarvis-sdlc`; o `jarvis-docs` e o roteador `/jarvis` não
usam. Sem nada configurado, nada muda.

- **Configuração:** propriedade nova `guardrails` em cada empresa (caminho de um agente `.md` - absoluto, relativo à
  pasta do arquivo de configuração ou começando com `~`; `null` = nenhum). O setup completa com `null` um arquivo
  existente; o `setup.py --show` lista por empresa.
- **Dois momentos em cada etapa:** as regras são restrições do trabalho desde o início da etapa (e vão no payload dos
  subagentes que escrevem ou revisam); com o gate da etapa verde, uma checagem somente leitura compara o que a etapa
  produziu com as regras e termina com `PASS`, `WARN` ou `FAIL`. A checagem nunca altera código nem artefatos.
- **`FAIL` nunca é gate.** No `jarvis-dev` entra na pergunta de avanço da etapa (corrigir · seguir assim mesmo ·
  ajustar; o modo automático para e pergunta) - regra 14 do SKILL.md e `references/delegation.md › Guardrails of the
  company`. No `jarvis-sdlc` o card para em `NEEDS_INPUT` com o novo marcador de política `guardrail-fail` e os achados
  na thread do Slack: resposta começando com "prosseguir" (ou "proceed") aceita o resultado, qualquer outra resposta é
  a instrução da correção, e a checagem roda de novo. Arquivo ausente é aviso (`MISSING`), nunca bloqueio.
- **`jarvis_company.py`:** o `resolve` mostra a linha `guardrails`; novo `guardrails <id>` (saída 0 = ok, 1 = nenhum,
  3 = arquivo ausente; avisa quando o mesmo arquivo é o agente personalizado de uma etapa - ali ele roda uma vez, como
  guardrail).
- **Estatísticas e painel:** novo `stats.py guardrail --stage <etapa> --agent <caminho> --phase start|end --result
  PASS|WARN|FAIL|MISSING`; `guardrails[]` no `statistics.json`, seção "Guardrails" do `statistics.md` e cartão da
  etapa no painel, separados dos agentes personalizados; relatório em `Plan/<ID_Task>/guardrails/`.
- **`jarvis-sdlc`:** o `sdlc_run.py` roda a checagem como um passo próprio depois de cada etapa que produz algo
  (constitution, specify, plan, tasks, execute, validation, delivery e cada rodada de correção), em sessão nova da
  ferramenta configurada (prompt `references/stages/guardrail.md`); o resultado vai para o registro da etapa no
  `result.json`, para os eventos, para o painel central e para a mensagem de fim da thread.
- Testes: `scripts/tests/test_company_guardrails.py`.
- **Documentação:** os READMEs destacam agentes personalizados e guardrails logo depois das skills, com ideias do que
  conferir por etapa, temas e exemplos de regra para os guardrails, uma comparação entre os dois e arquivos prontos
  para copiar em `documents/examples/` (`custom-agent-example.md`, `guardrails-example.md`).

## [2.0] - 2026-12-11

**jarvis-sdlc: um card do Jira do planejamento ao pull request, sem ninguém no teclado.** Uma quarta skill e um conjunto
de scripts rodam o fluxo do `jarvis-dev` sem uma pessoa no teclado: as pessoas planejam o card numa thread do Slack, um
aprovador nomeado dá o OK, o desenvolvimento roda num runner e uma pessoa revisa o pull request. `jarvis`, `jarvis-dev`
e `jarvis-docs` se comportam como antes; sem configuração, nada da nova skill roda. Guia:
[documents/pt-BR/sdlc.md](documents/pt-BR/sdlc.md); configuração passo a passo com Jira, Slack e GitHub: [documents/pt-BR/sdlc-setup.md](documents/pt-BR/sdlc-setup.md).

**Diagramas como imagens.** Os fluxos que estavam desenhados em texto nos READMEs e nos guias do jarvis-sdlc agora são
imagens PNG em `documents/assets/` (inglês e pt-BR), com novas para a visão geral das skills, as etapas do
`jarvis-dev`, as três raias do roteador, as etapas do `jarvis-docs` e os estados de um card. São geradas por
`python setups/gen_diagrams.py` (precisa do matplotlib); rode de novo depois de alterar um fluxo.

**Layout da documentação.** Os READMEs e os guias de `documents/` e `setups/` agora têm índice, uma linha de navegação
(README, documento irmão, outro idioma), os diagramas embutidos como imagens centralizadas com legenda e, nos READMEs,
os blocos longos de referência recolhidos. Os índices ficam entre marcadores `<!-- toc -->` e são escritos por
`python setups/gen_docs_toc.py`; o `--check` roda no CI.

- **Orquestrador fora da LLM:** `scripts/sdlc_run.py` é uma máquina de estados (`plan`, `answer`, `approve`, `run`,
  `resume`, `review`, `close`, `status`, `pending`). Chama a ferramenta de LLM uma vez por etapa, em sessão nova, roda
  entre as etapas os mesmos gates do `jarvis-dev` (gate vermelho devolve a etapa, até `sdlc.attempts`) e guarda o
  estado em arquivos (`result.json`, `events.jsonl`). Códigos de saída: 0 concluído, 10 pergunta, 11 aguardando
  aprovação, 12 sem credencial disponível, 1 falhou, 2 configuração.
- **Neutro de ferramenta:** `scripts/agent_driver.py` roda Claude Code (referência, exercitado contra a ferramenta
  real), Codex e GitHub Copilot CLI (ambos escritos pela documentação das ferramentas, ainda não rodados contra elas)
  sob o mesmo contrato. O que falta numa ferramenta roda por um caminho neutro e é registrado como `reduced`. Os
  prompts das etapas (`skills/jarvis-sdlc/references/`) não citam ferramenta.
- **Aprovação humana:** o planejamento para nas perguntas e no OK. Só um aprovador listado em `sdlc.approvers` inicia
  o desenvolvimento; a aprovação fica nos checkpoints como `sdlc (OK by <aprovador>, <referência>)`
  (`scripts/approval.py`, `scripts/card_ready.py`).
- **Pool de credenciais:** `scripts/agent_pool.py` reveza os tokens de assinatura da empresa (lock por execução,
  espera ao bater no limite), usa a chave de API só quando todos os tokens estão no limite e recorre às ferramentas de
  `agents.order`.
- **Integrações:** cliente do Jira Cloud em Python (`scripts/jira_client.py`), pull request aberto ou atualizado pela
  API do GitHub e nunca com merge (`scripts/open_pr.py`), mensagem de início e de fim de toda execução na thread do
  card no Slack (`scripts/slack_notify.py`), artefatos levados de um runner a outro num repositório git
  (`scripts/artifacts_sync.py`).
- **Revisão por agentes:** `review` roda rodadas de revisão → correção → push no pull request
  (`sdlc.review.max_rounds`, níveis bloqueantes em `sdlc.review.blocking`), comentando cada rodada.
- **GitHub Actions:** `setups/github/` (workflows `jarvis-sdlc`, retry, close e a reserva do futuro `jarvis-test`,
  mais o `install.py`); todo valor externo chega aos scripts pelo ambiente (`scripts/sdlc_ci.py`).
- **Ponte do Slack:** `setups/slack/bridge.py` transforma menções ao bot na thread do card em pedidos `plan`,
  `answer` e `approve`; confere a assinatura do Slack e só aceita o OK dos ids de usuário listados como aprovadores.
- **Painel central (opcional):** `scripts/sdlc_dashboard.py` recebe os retratos das execuções
  (`scripts/dashboard_client.py`) e mostra os cards e a página de fluxo; token obrigatório. Com `dashboard.url`
  configurado o painel local encaminha seus fluxos e o link impresso é o do central; sem isso, nada muda. Implantação
  em `setups/dashboard/`.
- **Configuração:** novos blocos `agents` e `dashboard` (raiz) e `sdlc` (por empresa), todos `null` por padrão; o
  setup os acrescenta a um arquivo existente sem alterar nenhum valor.
- **Referências do `jarvis-dev`:** 17 marcadores invisíveis (`<!-- stop:<id> -->`) nomeiam os pontos em que o fluxo
  interativo pergunta ao usuário, para que a política da execução sem pessoa possa citá-los. O texto que a skill segue
  não mudou.
- **CI:** o job também roda em Linux (os testes do `jarvis-sdlc` são obrigatórios lá; a suíte inteira informa sem
  falhar o job até a primeira execução verde).
- **Ainda não exercitado:** um card de ponta a ponta com LLM real, os workflows num runner real, os serviços reais de
  Slack, GitHub e Jira, e os adaptadores do Codex e do Copilot contra as ferramentas reais.
- Reinstale com `python setups/setup.py --non-interactive`.

## [1.24.0] - 2026-12-11

**Três skills, três nomes: `jarvis` (roteador), `jarvis-dev` (desenvolvimento) e `jarvis-docs` (documentação).** A skill
SDD agora é a `jarvis-dev`, em todo lugar que a nomeia: a pasta `skills/jarvis-dev/`, o comando `/jarvis-dev`, o roteador
(`/jarvis dev <pedido>` encaminha para ela; `/jarvis quick` não muda), a opção `route` do JEV, a seção
`## Conventions for jarvis-dev tasks` dos agentes, os scripts, os testes, o painel (agora intitulado "Jarvis IA") e a
documentação. O nome anterior da skill não é mais aceito em lugar nenhum.

- **Fluxo compacto pela skill:** `/jarvis-dev quick <pedido>` (aliases `compact`, `compacto`, `rapido`) executa
  `references/quick.md` diretamente - o mesmo fluxo compacto que o roteador executa com `/jarvis quick`.
- **Seção de convenções dos agentes:** `agent_conventions.py` aceita só o título em inglês
  `## Conventions for jarvis-dev tasks`; o título em português das versões anteriores deixou de ser alias. Os
  `custom_agents` de uma empresa (fora do repositório) precisam renomear a seção.
- **Estatísticas:** `stats.py` reconhece `/jarvis-dev` (prompt digitado e tool Skill) e o Verifier inline pelo
  `jarvis-dev/references/validate.md`. Execuções gravadas com o nome anterior mantêm os dados, mas `resumo --recalcular`
  não detecta mais aquele nome nos transcripts, e as respostas `route` antigas do roteador aparecem como discordância
  até saírem da janela de 30 dias.
- **Instalador:** `setup.py` remove de `~/.claude/skills` as junções de skills que esta versão não tem mais (penduradas
  após a reconstrução), de modo que só `/jarvis`, `/jarvis-dev` e `/jarvis-docs` ficam registradas. Reinstale com
  `python setups/setup.py --non-interactive`.
- **Histórico:** as seções anteriores deste changelog foram reescritas com o nome novo.

## [1.23.2] - 2026-12-08

**Painel: a lista "Artefatos" de uma execução do `jarvis-docs` mostra os seus documentos.** Antes ela listava só os
arquivos fixos do `jarvis-dev` (Constitution, state, lessons) do diretório de artefatos e nenhum dos documentos, que
ficam no diretório de documentação (`docs.dir`).

- **O que é listado (perfil `docs`):** "Documentos" - todas as versões de todos os pacotes do modo, inclusive os por
  serviço (ex.: "D1 · Arquitetura As-Is v1", no idioma configurado) - e "Diagramas e anexos" (os PNGs e o
  OpenAPI/AsyncAPI de `assets/`), além dos arquivos da própria execução (tasks e estatísticas). Os arquivos do
  `jarvis-dev` saem da lista.
- **Onde estão os documentos:** `jarvis_docs.py start` e `tasks` gravam o ponteiro `Plan/docs-<m>/docs.json` nos
  artefatos; execuções abertas antes dele resolvem a pasta pelo arquivo de configuração (empresa + projeto).
- **Links:** `/artifact?...&root=docs` serve `.md`, `.json`, `.txt`, `.yaml`/`.yml` e `.png` (como imagem) só de dentro da
  pasta de documentação do modo daquela execução, com a mesma proteção contra sair dela; a raiz dos artefatos não muda
  (só texto).
- **Execução do `jarvis-docs` aberta sem `--profile docs`** (o hook abriu antes, ou `stats.py start` sem a opção) aparecia
  como execução do `jarvis-dev` - cartões de Specify/Plan e os arquivos do `jarvis-dev` nos artefatos. A tarefa
  `docs-as-is` / `docs-to-be` só existe no `jarvis-docs`, então o perfil dela passa a ser sempre `docs`.

## [1.23.1] - 2026-12-08

**Correções vindas da primeira execução real do `jarvis-docs` (D12 de um repositório numa branch divergente).**

- **Commit fixado (`jarvis-docs`):** `jarvis_docs.py start --mode <m> --commit <sha>` fixa a execução no commit
  documentado. O `stamp` grava esse commit como `source_commit` (antes gravava o HEAD do checkout) e calcula o hash dos
  arquivos citados nesse commit (`git show`); o `validate_docs.py` confere as evidências `path:line` nele; o pedido aos
  agentes leva `Code version: <commit>`, e eles leem o código com `git show`, nunca o checkout.
- **Divergência detectada:** `status` e `start` mostram um `WARNING` quando o checkout não contém o commit documentado
  (commits à frente e atrás); o Escopo faz uma pergunta - fixar a execução nele, atualizar para a branch atual ou
  cancelar. O hash dos arquivos citados ignora o fim de linha (`norm` no `.sources.json`): o blob do git e um checkout
  CRLF dão o mesmo valor; carimbos anteriores continuam comparando como antes.
- **`--root` do `stats.py`:** um `--root` igual à pasta atual passa a valer quando a sessão conhece outro repositório -
  `cd <repo> && stats.py bind ... --root <repo>` numa sessão iniciada em outro lugar mantinha o projeto antigo e gravava
  as estatísticas nele.
- **`decisions_log.py` sem `--root`:** usa o projeto da sessão vinculada ao ID_Task (o do painel); senão, a pasta atual,
  com aviso. Os modelos do `decisions_log` no `jarvis-docs` e no `jarvis-dev` passam a trazer `--root <repository>`; o
  `jarvis-docs` diz que todo script roda de qualquer pasta, com `--root`.
- **UTF-8 nos hooks:** `rtk_bridge.py hook`, os hooks do `stats.py` e o `check_commit.py` leem a entrada em UTF-8
  (`scripts/stdin_text.py`). No Windows ela era decodificada como cp1252: um comando reescrito pelo RTK voltava com
  "negÃ³cio", assim como textos gravados pelos hooks de estatística e mensagens de commit conferidas pela entrada.
- **RTK no modo automático:** o hook do RTK não reescreve o comando quando a sessão está num modo de permissão de
  `rtk.skip_permission_modes` (novo; null = `["auto"]`): o modo automático do Claude Code recusa avaliar uma entrada
  alterada por hook, e cada comando reescrito virava uma chamada bloqueada. Fora desses modos, nada muda. O setup
  acrescenta a chave com null.

## [1.23] - 2026-12-08

**`jarvis-docs`: novo pacote As-Is D12 - Guia de regras de negócio, cada regra explicada em linguagem simples.** O D4
(Catálogo de regras de negócio) continua sendo o inventário técnico - campos, limites, códigos de status e `path:line`
por regra; o D12 traz as mesmas regras escritas para quem é de negócio, produto, QA e operação.

- **D12 (`business-rules-guide`, escrito pelo `domain-analyst` no modo linguagem simples):** como ler (público e
  termos), o negócio de ponta a ponta, **cada regra do D4 explicada** (`#### BR-NNN - <nome de negócio>` com o que diz a
  regra, por que existe - com fonte ou marcado como inferência -, quando se aplica, o que acontece quando não é atendida,
  um exemplo que passa e um que não passa, e a situação: vigente, revogada mas ativa, não implementada, implementada de
  outro jeito), cálculos explicados passo a passo com exemplo numérico, e divergências e pontos de atenção.
- **Onda 4 da Geração As-Is** (depois do D4, D5 e D6); uma seleção com D12 e sem D4 reaproveita o D4 existente.
- **Gate (`validate_docs.py`) para pacotes em linguagem simples (`plain` no catálogo):** recusa bloco de código, código
  entre crases, caminhos de arquivo e `path:line`, rotas, códigos de status HTTP e identificadores snake_case; todo `BR`
  vivo do D4 precisa do seu bloco (nenhum faltando, nenhum que o D4 não defina; linhas marcadas como removidas ficam de
  fora) e cada bloco precisa dos seis rótulos obrigatórios. O D12 é o único pacote As-Is sem `path:line`: ele se liga ao
  D4 pelo ID `BR`.
- **Sync:** um pacote que explica outro (`follows`: D12 → D4) fica desatualizado quando o D4 é afetado ou foi carimbado
  depois dele. O `jarvis_docs.py trace` e a checagem de IDs únicos ignoram o D12 (ele não define ID).
- **`docs-verifier`:** confere uma amostra do D12 contra o D4 e o código - condições mantidas, exemplos que obedecem à
  regra (recalculados; exemplo que contradiz a regra é Alto), motivos marcados como inferência, situação coerente.
- **To-Be S1 "Requisitos do produto" (PRD):** além dos IDs, explica em linguagem de negócio cada regra que o serviço
  aplica (o quê, quando, o que acontece quando não é atendida, exemplo, o que muda em relação ao As-Is), com base no D12
  quando ele existe (`senior-product-owner`).
- Catálogo: 22 pacotes (As-Is D1-D12). Execuções existentes: `/jarvis-docs as-is D12` gera só o guia.

## [1.22] - 2026-12-08

**`jarvis-docs`: os documentos da execução são as suas tasks, acompanhadas no painel.** O fluxo deixa de carregar as
etapas Specify e Plan copiadas do `jarvis-dev`: Empresa → Modo → Escopo → **Tasks** → Geração → Verificação →
Aprovação → Publicação.

- **Etapa Tasks nova:** `jarvis_docs.py tasks --mode <m> --packages <IDs|all> [--service <s>]...` grava o `tasks_vN.md`
  da execução nos artefatos da empresa (`<artefatos>/<Projeto>/Plan/docs-<m>/`, ao lado das estatísticas da execução) -
  uma task por documento, com o ID do pacote (`D2`, `T3`, `S1-orders`), agrupadas nas ondas da Geração, com os agentes
  que escrevem, o caminho de saída e as seções. A lista é apresentada e confirmada (uma pergunta) antes da Geração;
  rodar de novo mantém o que já foi feito.
- **Os scripts movem as tasks:** `jarvis_docs.py path <ID> --write` marca a primeira caixa (task em execução - uma onda
  inteira de uma vez) e `jarvis_docs.py stamp <ID>` a segunda (finalizada). Sem `tasks.md` nada muda para os documentos.
- **A Discovery é a primeira onda da Geração** (task D2), não mais parte do Escopo; o `codebase-cartographer` conta na
  Geração no painel.
- **Painel (perfil `docs`):** Specify e Plan somem (sem cartões N/A); Tasks é etapa de verdade, com um cartão por
  documento; a **Verificação é etapa própria** (antes era fundida na Geração como passo final); o card da Geração mostra
  "X de Y documentos gerados (carimbados)" em vez de commits; o `statistics.md` acompanha (sem linhas de Specify/Plan,
  seção "Geração" com os documentos); estimativa inicial da etapa Tasks: 3 min.
- Execuções abertas antes desta versão: a etapa Tasks aparece como pulada e a lista de tasks surge quando
  `jarvis_docs.py tasks` roda para a execução aberta (os documentos já escritos ou carimbados já entram marcados).

## [1.21] - 2026-12-08

**Agentes personalizados por empresa no fim do Execute, da Validation e da Entrega.** Cada empresa pode rodar um agente
seu depois do gate de saída dessas três etapas, no fluxo completo e no compacto, com a execução registrada nas
estatísticas.

- **Configuração:** bloco novo `custom_agents` em cada empresa (`execute`, `validation`, `delivery`; caminho de um agente
  `.md` - absoluto, relativo à pasta do arquivo de configuração ou começando com `~`; `null` = nenhum). O setup completa
  instalações anteriores com o bloco em `null` e o `setup.py --show` o lista; nenhuma outra etapa aceita agente.
- **`jarvis_company.py`:** o `resolve` mostra a linha `custom agents`; novo `custom-agent <id> --stage <execute|validation|delivery>`
  (0 = configurado, 1 = nenhum, 3 = arquivo ausente; apelidos `implement`, `validacao`, `entrega`, `resume`).
- **Fluxo (regra 13 do `jarvis-dev`):** uma vez por etapa, depois que o gate de saída fica verde (Execute: depois do
  PASS do Verifier - compacto: depois do `validate_state.py`; Validation: antes do push; Entrega: depois do
  `validate_resume.py`, também sob demanda numa feature compacta), como subagente genérico com a descrição
  `[custom] <Etapa> - <agente>`, somente leitura no repositório, com o relatório em
  `Plan/<ID_Task>/custom/<etapa>-<agente>_vN.md`. `PASS`/`WARN` entram no resumo da etapa; `FAIL` não é gate - entra na
  pergunta de avanço (corrigir · seguir assim mesmo · ajustar; o modo automático para e pergunta) e a correção segue o
  mecanismo da própria etapa. Arquivo ausente é aviso (`MISSING`), nunca bloqueio. Procedimento em
  `references/delegation.md › Custom agents of the company`.
- **Estatísticas:** novo `stats.py custom-agent --stage --agent --phase start|end --result PASS|WARN|FAIL|MISSING [--report]`
  (o `start` imprime o caminho do relatório); `custom_agents[]` no `statistics.json` (por execução e no agregado da
  feature: etapa, nome, caminho, resultado, modo subagente/inline, duração, tokens, relatório), seção "Agentes
  personalizados" do `statistics.md`, o agente `custom:<nome>` em `agents_used` e um bloco com o resultado no cartão da
  etapa do painel. O agente personalizado nunca move a linha do tempo (a etapa é a declarada), e um fluxo sem ele gera
  exatamente as mesmas estatísticas de antes.
- Testes: `scripts/tests/test_custom_agents.py`.

## [1.20] - 2026-12-04

**`jarvis-docs`: documentação de um sistema inteiro, independente de como ele é desenvolvido.** Caso típico: um
monolito sem documentação que será migrado para microsserviços - primeiro a base de contexto (As-Is), depois o alvo e a
migração (To-Be), e a atualização depois de cada entrega, venha ela do `jarvis-dev` ou não.

- **Nova skill `jarvis-docs`** (`/jarvis-docs` ou `/jarvis docs`): Empresa → Modo (`as-is`, `to-be`, `sync`, `publish`,
  `status`) → Escopo (pacotes + Descoberta) → Geração (um agente especialista por pacote, em ondas) → Verificação (gate +
  verificador independente, até 3 rodadas) → Aprovação → Publicação. Uma pergunta por transição (avanço automático só
  por pedido literal no prompt), decisões no `decisions_log.py`, painel com o novo perfil `docs` (Escopo, Geração,
  Verificação, Aprovação, Publicação).
- **21 pacotes no lugar de 82 documentos** (`scripts/docs_catalog.json`, fonte única do esqueleto, do gate, dos títulos e
  dos testes): As-Is D1-D11, To-Be T1-T8 e, por serviço, S1 (especificação) e S2 (runbook). Seções em português e em
  inglês; o documento segue o `language` configurado (inglês por padrão).
- **Evidência e rastreabilidade:** fatos do As-Is citam `caminho:linha` (o gate abre cada um), IDs estáveis (`BR-NNN`,
  `UC-NNN`, `CTX-NNN`, ...), documentos To-Be citam os IDs do As-Is que cobrem e o T8 é gerado (`jarvis_docs.py trace`:
  status da migração por serviço + matriz de rastreabilidade com cobertura).
- **Documentos fora do repositório**, em `docs.dir` (bloco novo do arquivo de configuração; padrão
  `<pasta do arquivo de configuração>/docs`), versionados por execução (`_vN`), com o hash de cada arquivo citado - o
  `sync` (`jarvis_docs.py sync-plan`) regenera só os pacotes que o código alterado afeta (arquivos citados que mudaram,
  mais as mudanças do git categorizadas pelo caminho: dados, API, eventos, jobs, auth, testes, infra, domínio, configuração).
- **A publicação é um repositório, não parte da documentação**, e o destino é **sempre perguntado**: Local
  (`published/` + `index.md`) ou Confluence (`publish_docs.py confluence --parent <URL da página | ESPAÇO | ESPAÇO/Título/...>`:
  página de tópico + uma subpágina por pacote, diagramas PNG como anexos, idempotente pelo `publish.json`, só com o
  e-mail e o token Atlassian da empresa escolhida; sem token, o MCP da Atlassian). Cópia opcional no repositório
  documentado, nunca commitada: `docs.repo_copy` (`setup.py --docs-repo-copy on`). Referência:
  [documents/pt-BR/confluence-api.md](documents/pt-BR/confluence-api.md). Issues opcionais no Jira para as tarefas de
  implementação dos serviços, pelo `jira-story`, só quando pedido.
- **Scripts novos:** `jarvis_docs.py` (configuração, catálogo, execuções, esqueleto, stamp, approve, sync-plan, trace,
  copy-to-repo), `validate_docs.py` (seções pt/en, marcadores de preenchimento, evidência que existe, diagramas, IDs
  únicos, links, `--approved`, `--coverage` de rotas, tabelas e jobs encontrados no código), `publish_docs.py` (Local,
  Confluence, conversor Markdown → storage).
- **Agentes novos (57 no total):** `codebase-cartographer` (Descoberta, D2/D10/D11), `domain-analyst` (D3, D4, T2),
  `functional-analyst` (D5, D6), `data-cartographer` (D7), `migration-strategist` (T5), `runbook-writer` (S2) e o
  interno `docs-verifier`. Catorze agentes existentes ganharam a seção "Documentation mode (jarvis-docs)": grava só na
  pasta da documentação, idioma configurado, evidência; o `system-architect` produz o C4 como lista estruturada e o
  `architecture-diagram` tem modo C4; `api-contract` design-first + AsyncAPI; `integration-architect` em modo inventário;
  `security-specialist` em modo documento; `test-plan` em modo regressão e equivalência; `adr` dentro do T3.
- **Roteador:** `/jarvis docs`, a rota `jarvis-docs` do JEV e a regra de que documentar um sistema inteiro vai para o
  `jarvis-docs` (um documento de uma área fica com o seu agente).
- **Setup:** `docs.dir` e `docs.repo_copy` no modelo (`--docs-dir`, `--docs-repo-copy`, `--docs-repo-path`; o `--show`
  lista). **Reinstale** (`python setups/setup.py --non-interactive`) para receber a skill e os agentes novos.

## [1.19] - 2026-12-04

**Scripts na raiz, compartilhados pelas skills.** Nenhuma mudança de comportamento: os mesmos scripts, gates e painel, em outro lugar.

- `skills/jarvis-dev/scripts/` foi para `scripts/` na raiz do Jarvis. Skills, referências e agentes rodam os scripts como
  `python3 <jarvis-root>/scripts/<nome>.py`, com `<jarvis-root>` = `<skill-dir>/../..` (a pasta que tem `skills/`,
  `agents/`, `documents/`, `setups/` e `scripts/`). Prepara a segunda skill de fluxo, `jarvis-docs`, que usa os mesmos
  scripts sem depender da pasta do `jarvis-dev`.
- Hooks das duas skills: os candidatos agora são `${CLAUDE_SKILL_DIR}/../..`, `${CLAUDE_PLUGIN_ROOT}`,
  `${CLAUDE_PLUGIN_ROOT}/../..` e a base da instalação; o hook RTK dos agentes aponta para `<base>/scripts/rtk_bridge.py`.
- Instaladores: o `install.py` copia `scripts/` para `<base>/scripts` (e apaga a cópia antiga dentro da skill); o
  `plugin_install.py` põe `scripts/` no plugin, cria a junção `~/.claude/scripts` no modo links (uma cópia antiga vai
  para o backup; uma pasta do usuário com esse nome interrompe o setup com erro, em vez de misturar) e copia para o
  Copilot. **Reinstale** (`python setups/setup.py --non-interactive`).
- Testes: `cd scripts && python -m unittest discover -s tests -p "test_*.py"` (e no CI).

## [1.18] - 2026-12-04

**Menos leitura, mesma revisão.** Em 30 dias de fluxo, a ferramenta `Read` trouxe 13,5M tokens para o contexto e o diff
da feature outros ~6M; boa parte era o mesmo conteúdo lido duas vezes. Os revisores continuam lendo o diff inteiro e o
Verifier continua lendo a spec do zero: muda como e quantas vezes.

- **Diff em blocos (`diff_blocks.py`):** divide o diff de um intervalo em blocos de arquivos inteiros abaixo de ~24 mil
  caracteres (`--show N` imprime o bloco N, cru - sem resumo, sem filtro, sem RTK); um arquivo maior que isso é
  dividido nas fronteiras de hunk, com o cabeçalho repetido. Uma saída de Bash acima de ~30 mil caracteres virava
  arquivo e era relida aos pedaços (1,4M tokens em 30 dias, 39 vezes só no `feature-code-reviewer`). Usado pelo
  `feature-code-reviewer`, pelo Verifier, pelo `business-validator` e pelos redatores da Entrega.
- **O orquestrador não lê o diff da feature** na Validation: a superfície (`--stat`, `--name-status`, `log`) vai nos
  payloads; para corrigir um apontamento, o `arquivo:linha` citado e, se preciso, o diff só daquele arquivo.
- **Não reler:** trecho já lido continua no contexto; nada de reler depois de `Edit`/`Write` para conferir; para voltar a
  um ponto, `grep -n` + `Read` com `offset`/`limit`; antes do commit, o `git diff --staged --stat` é a conferência. No
  `SKILL.md`, no worker, no `implement.md`, na linha do grafo de código dos sub-agentes e na revisão do Plan pelo
  `system-architect`. O mesmo trecho relido era 36% do que o orquestrador lia.
- **A re-verificação lê o relatório anterior por um resumo:** `validate_state.py --reuse-digest <relatório>` imprime só
  o que a re-verificação incremental reaproveita (cabeçalho, critérios, sensor, casos de borda, gate, planos de
  correção), com as linhas do arquivo; conclusão das tarefas, UAT, qualidade, rastreabilidade e resumo são rederivados
  de qualquer forma. Cerca de um quarto a menos do relatório anterior.
- Testes: `test_reading.py` (11).

## [1.17] - 2026-12-04

**Mais JEV, menos turnos do LLM.**

- **Uma chamada `spec` no Specify:** `jev_decide.py spec --spec-file` responde as 9 dimensões implícitas, "discuss
  necessário?", a superfície sensível e "pular o Plan?" numa chamada só (17 Nouls) em vez de três comandos e três
  turnos. `dimensions`, `sensitive` e `skip-plan` continuam existindo sozinhos.
- **Agentes de todas as tarefas numa chamada:** `jev_decide.py agent --tasks-file <tasks.md>` (lotes de 12 tarefas)
  traz, por tarefa, o agente ou `NONE`, um `atomic_warning`, a camada de código e um `gate_hint` (`check`/`quick`/`full`)
  - o Tasks fazia uma chamada por tarefa (18 por feature em média).
- **Ação por item:** as decisões por item (`spec`, `agent --tasks-file`, `dimensions`, `sensitive`) carregam uma
  `action` por item e `detail.review` com os itens em dúvida; a `action` global é `act` quando nada está em dúvida.
  Antes, `dimensions` saía como `hint` em 90% das features porque a confiança era o mínimo dos 9 Nouls, e o prompt
  refazia a varredura inteira. Novos limiares: `dimensions`/`sensitive`/`spec` act 0.60, hint 0.35.
- **Gates consultam o JEV sozinhos:** `validate_spec.py` e `validate_tasks.py` rodam o lint do JEV sempre que o bloco
  da empresa está habilitado (`--no-jev` desliga; `--jev` só acrescenta a linha `INFO` quando indisponível).
- **Roteador coleta os próprios sinais:** `jev_decide.py route --root <repositório>` detecta manifestos, frameworks,
  IaC e CI pelos nomes de arquivo (dois níveis, sem conteúdo); 43% das decisões do roteador saíam como `hint`/`defer`
  por falta de `--signals`.
- **Ciclo de medição sem modo sombra:** o `stats.py` concilia cada evento `jev` com o desfecho - o escopo com o último
  `stats.py scope`, os agentes com as linhas `Agent` do `tasks.md` aprovado, "pular o Plan?" com a existência do
  `plan.md`, e o roteador com o primeiro subagente despachado nos 15 minutos seguintes da mesma sessão.
  `--llm-answer --why` registra um override (a nota vai para o evento). O card do painel passa a ler
  "concordância LLM×JEV (sombra ou desfecho)".
- **Saída compacta:** `jev_decide.py` imprime `answer`, `confidence`, `action`, `detail` e `summary`; `--json`
  acrescenta limiares, uso, latência e as probabilidades brutas.
- **Prompts:** `lessons.py list --status confirmed --for "<resumo>"` é o comando canônico no Specify, Plan, Tasks e
  fluxo compacto; a superfície sensível roda uma vez no Specify, vai para o novo cabeçalho `**Segurança**` do
  `tasks.md` e só é refeita no Plan para uma integração, armazenamento ou canal novo; o escopo sempre recebe
  `--files-touched` do grafo de código e o escopo confirmado é registrado de novo quando o usuário o muda; todo
  resumo de transição termina com uma linha `JEV:` (`JEV: off` sem JEV); o fluxo compacto usa `sensitive` na spec
  inline como critério de escalada e `agent --tasks-file` nas suas tarefas; o `jev.md` documenta a calibração por
  desfechos e os vieses vistos nas primeiras 57 features (`scope` puxando para Grande, `skip-plan` para plan).

## [1.16] - 2026-12-04

**RTK nos sub-agentes.**

- **Hook do RTK nos agentes:** o hook das skills não alcançava os sub-agentes, que produzem cerca de 2/3 da saída de
  ferramentas do jarvis-dev e usavam o RTK em ~1% dos comandos (instrução no payload). No Claude Code, o instalador
  (`install.py`, `plugin_install.py`) agora coloca o mesmo hook PreToolUse (`rtk_bridge.py hook`) no frontmatter de
  cada agente - injetado na instalação, os 50+ arquivos de `agents/` ficam como estão; o Copilot não recebe hook. Ele
  continua só reescrevendo com `rtk.enabled: true` e fora do `rtk.exclude` (`git diff`/`git show` seguem crus para os
  revisores).
- **Linha do payload só quando precisa:** o `rtk_bridge.py status` diz `agents: hook` ou `agents: payload line`. Com o
  hook nos agentes, as skills não acrescentam nada ao payload; na instalação como plugin (o Claude Code ignora hooks de
  agentes de plugin) ou no Copilot, a linha do RTK da `delegation.md` vai no payload como antes.
- **Aviso do RTK desligado:** o `setup.py --enable rtk` liga o `suppress_hook_warning` no config.toml do próprio RTK
  (com backup; `rtk_bridge.py quiet`). Todo comando pelo RTK imprimia "No hook installed - run rtk init -g" no
  contexto - tokens gastos e uma sugestão contrária ao desenho (o Jarvis não usa `rtk init -g`).
- **Painel:** o bloco do RTK traz `oversized_excluded` (saídas acima do limite de ~30 mil caracteres do agente, que o
  `rtk gain` deixa fora dos totais); acima de zero, o painel e o `statistics.md` avisam que a economia real é maior.

## [1.15] - 2026-12-03

**Fluxo compacto e triagem no roteador.**

- **Triagem na skill `jarvis`:** um pedido que altera código do repositório segue uma de três raias - direta (um
  agente, quando nenhum código muda), **fluxo compacto** (`/jarvis quick`, apelidos `compacto`, `rapido`) ou o
  `jarvis-dev` completo. Critérios duros para a raia compacta (até três arquivos, uma frase, 1 a 3 tarefas, nada
  novo, sem superfície sensível, não é épico do Jira), confirmados com o grafo de código; a decisão `route` do JEV
  ganhou a opção `jarvis-quick`. Na dúvida, o fluxo completo.
- **Fluxo compacto** (`skills/jarvis-dev/references/quick.md`, executado pelo roteador sem ativar o `jarvis-dev`):
  Specify inline (problema, 1 a 3 critérios EARS, fora do escopo) → Tasks (`tasks.md` com `**Perfil**: compacto`) →
  Execute (ciclo por tarefa com gate e um commit, sem Verifier) → Validation (validação de negócio + code review, no
  máximo 2 rodadas) → push, com uma única pergunta. Constitution lido só como digest (nunca regenerado); sem Plan e sem
  Entrega (documentos sob demanda com `/jarvis dev delivery <ID_Task>`). Uma alteração que cresce é escalada para o
  fluxo completo.
- **Gates:** o `validate_state.py` lê o cabeçalho `**Perfil**` do `tasks.md` (`--profile` sobrepõe): no perfil compacto
  o relatório do Verifier não é exigido - o hash de cada tarefa no intervalo `<primeira>^..HEAD`, o último gate verde e
  a árvore limpa provam a conclusão. `validate_validation.py` e `push_feature.py` herdam pelo encadeamento. Novo par de
  rótulos `Perfil`/`Profile` (`compacto`/`quick`, `completo`/`full`).
- **Painel:** as execuções carregam um perfil (`stats.py start --profile quick|full`, `stats.py profile`); uma execução
  compacta mostra só as quatro etapas (Constitution, Plan, Verifier e Entrega como N/A), termina quando a Validation
  termina, e o resumo geral ganhou coluna e filtro `Perfil`. O `statistics.md` traz a linha `Perfil`.
- **Pergunta de dimensionamento do `jarvis-dev`:** um escopo Pequeno que cabe no fluxo compacto o oferece como opção.
- A skill `jarvis` passa a ter os mesmos hooks de estatística do `jarvis-dev` (sem execução aberta, não registram nada).

## [1.14] - 2026-11-30

**Primeira versão pública.**

- **Agentes:** 50 especialistas em seis categorias (desenvolvimento, infraestrutura, banco de dados, negócio, design e
  ferramentas), compatíveis com Claude Code e GitHub Copilot.
- **Skill `jarvis`:** roteador que despacha o agente indicado no pedido ou escolhe um ou mais agentes para ele.
- **Skill `jarvis-dev`:** fluxo SDD Constitution → Specify → Plan → Tasks → Execute → Validation → Entrega, com gates
  determinísticos encadeados, um commit por tarefa, Verifier independente, validação de negócio e code review da feature
  inteira, e painel local de estatísticas (tempo, tokens e custo estimado).
- **Configuração:** arquivo de uso fora do repositório, por empresa (Jira, diretório de artefatos e idioma); o setup
  completa as propriedades novas de cada versão sem alterar o que já foi preenchido.
- **Idioma:** tudo o que é gerado (artefatos, com títulos, rótulos e status, `statistics.md` e comentários no Jira)
  segue o `language` configurado, inglês por padrão; com `pt`, a estrutura sai em português. Os gates aceitam as duas
  formas. Painel em português e inglês.
- **Integrações opcionais:** Jira, JEV (TypeSafe) e RTK, todas desligadas até serem configuradas.
