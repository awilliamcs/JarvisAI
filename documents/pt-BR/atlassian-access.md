# Acesso à Atlassian: MCP primeiro, API REST como alternativa

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../atlassian-access.md">English</a> · <b>Português</b></p>

Uma regra para todo agente e skill do Jarvis IA que lê ou escreve no Jira ou no Confluence: **quando a ferramenta da sessão oferece um MCP da Atlassian conectado ao site da empresa, use o MCP. Caso contrário, use a API REST com o e-mail e o token da empresa.** Este documento é a verificação que decide entre os dois.

**Conteúdo**

<!-- toc -->

- [De onde vem o MCP](#de-onde-vem-o-mcp)
- [A verificação](#a-verificação)
- [Depois da verificação](#depois-da-verificação)
- [O que cada canal precisa](#o-que-cada-canal-precisa)
- [Onde a regra não se aplica](#onde-a-regra-não-se-aplica)

<!-- /toc -->

## De onde vem o MCP

O Jarvis IA não instala, não configura e não faz login em servidor MCP. O MCP é **da ferramenta** que executa a skill (VS Code, Claude Code, GitHub Copilot, Codex): o usuário adiciona o servidor da Atlassian nela e faz o login com a própria conta Atlassian. Nada sobre isso é gravado no `jarvis.config.json`, e o `setup.py` nunca pergunta por ele.

Duas consequências:

- **O nome do servidor e das ferramentas dele muda de uma instalação para outra.** Nunca procure um nome fixo: procure a capacidade (uma ferramenta que lê uma issue do Jira, uma ferramenta que cria uma página no Confluence).
- **A conta é do usuário, não da empresa.** O mesmo MCP atende todas as empresas com que o usuário trabalha, então estar logado não diz qual site ele alcança. O site da empresa precisa ser comparado, toda vez.

## A verificação

Rode **uma vez por execução**, antes do primeiro acesso ao Jira ou ao Confluence. É somente leitura e custa uma ou duas chamadas de ferramenta.

| Passo | Pergunta | Como | Se não |
| ----- | -------- | ---- | ------ |
| 1 | A sessão tem um MCP da Atlassian? | Procure nas ferramentas da sessão uma que faça o que você precisa: ler uma issue, buscar, comentar, criar ou atualizar uma página. Ferramentas listadas só pelo nome (adiadas) contam: carregue-as com a busca de ferramentas da sessão. | API REST |
| 2 | Ele responde? | Chame a leitura mais leve dele: a lista de sites que a conexão alcança (no MCP da Atlassian, os recursos acessíveis, que devolvem o nome, a URL e o cloud id de cada site) ou o usuário atual. Erro de autenticação, pedido de login ou timeout é um "não". Nunca peça ao usuário um código, um token ou uma URL de callback para completar um login. | API REST |
| 3 | Ele alcança o site da empresa? | Obtenha o site da empresa com `python3 <jarvis-root>/scripts/jarvis_company.py site <id>` (imprime o host, ex.: `acme.atlassian.net`) e compare com os hosts dos sites do passo 2, sem diferenciar maiúsculas. Guarde o id do site que bateu (o cloud id) e passe-o em toda chamada. | API REST |

Três "sim": o canal desta execução é o **MCP**, restrito ao site que bateu.

**O passo 3 não é opcional.** Um MCP logado em outro site leria ou escreveria no Jira da empresa errada. Quando não dá para determinar o site do MCP (nenhuma ferramenta o lista), a resposta é "não".

**Nenhuma empresa configurada** (`jarvis_company.py list` sai com 2): não há site para comparar nem credencial para usar como alternativa, então o passo 3 vira: o MCP alcança um único site, ou o pedido traz uma URL cujo host é um dos sites dele. Caso contrário, pergunte qual site (um agente devolve a pergunta ao orquestrador, não pergunta ao usuário por conta própria).

## Depois da verificação

- **Mantenha o canal a execução inteira.** Não misture: card lido pelo MCP é comentado pelo MCP.
- **Erro no meio da execução** (a ferramenta falha, a operação não existe neste MCP, 401/403 no site): tente mais uma vez com a entrada corrigida; se falhar de novo, troque para a API REST no restante da execução e avise. Um `404` num card ou numa página não é erro de canal: o item não existe no site da empresa, então não tente outro site nem outra empresa.
- **A alternativa é a API REST com as credenciais da mesma empresa**: `jira.ps1 -Company <id>` ([jira-api.md](jira-api.md)) ou `publish_docs.py confluence ... --company <id>` ([confluence-api.md](confluence-api.md)). Nunca o token de outra empresa, nunca um token pedido no chat.
- **Nenhum dos dois funciona:** Jira → o conteúdo do card colado pelo usuário; Confluence → a publicação Local.
- **Registre o canal** onde o resultado é gravado: `Card source: Jira (MCP)` ou `Jira (REST API)` no arquivo do card, o canal no resumo que o agente devolve, `via` no `publish.json`. Quando o MCP foi descartado, dê o motivo em uma linha (`no Atlassian MCP in the session`, `MCP not signed in`, `MCP on another site: <host>`).
- **As regras de escrita não mudam com o canal.** Criar, editar, comentar ou mover uma issue e publicar uma página continuam exigindo a autorização explícita do usuário para aquela ação.

## O que cada canal precisa

| | MCP | API REST |
| --- | --- | --- |
| Configurado em | Na ferramenta (VS Code, Claude Code, Copilot, Codex), pelo usuário | `companies[].jira` do `jarvis.config.json`, por `python setups/setup.py --company <id>` |
| Conta | A conta Atlassian do usuário | O e-mail e o API token da empresa (Cloud), ou o personal access token dela (Server / Data Center) |
| Site | Conferido contra o da empresa a cada execução | O `base_url` da empresa; a implantação e a versão da API são detectadas por empresa (Cloud v3 / Confluence v2, Data Center v2 / Confluence v1 - [jira-api.md](jira-api.md#cloud-e-data-center)) |
| Jira | As ferramentas do MCP | `setups/jira/jira.ps1 -Company <id>` |
| Páginas do Confluence | As ferramentas do MCP, seguindo o `publish_docs.py confluence-plan` | `publish_docs.py confluence` |
| Anexos do Jira (o relatório dos testes de aceitação) | Não disponível: o MCP não envia anexos | `jira_client.py attach` (pelo `publish_acceptance.py`) |
| Anexos do Confluence (diagramas PNG) | A ferramenta de upload do MCP, quando ele tem uma | `publish_docs.py attach` |

Empresa sem token funciona só com o MCP; empresa com token e sem MCP funciona como antes. Ter os dois é a configuração mais robusta: o MCP é usado, e a API cobre o que o MCP não faz (os anexos, quando o MCP não envia arquivo) e as execuções sem MCP.

## Onde a regra não se aplica

- **`jarvis-sdlc`, o fluxo desassistido.** O orquestrador e os gates dele são scripts Python num runner (`sdlc_run.py`, `card_ready.py`, `jira_client.py`): um script não consegue chamar o MCP de uma ferramenta, e um runner não tem usuário logado. Eles usam a API REST com as credenciais da empresa. As etapas que o orquestrador entrega à ferramenta de LLM seguem a verificação acima e, sem MCP no runner, também terminam na API.
- **O setup** (`setup.py` testando as credenciais de uma empresa) testa a API REST, que é o que ele configura.
- **Integrações que não são Atlassian** (Slack, GitHub, JEV) têm as próprias referências. Uma empresa cujos cards são issues do GitHub (`companies[].tracker = "github"`) não acessa o Jira para os cards: os canais de leitura dela (MCP do GitHub, `gh` CLI, API REST) estão em [github-issues.md](github-issues.md).
