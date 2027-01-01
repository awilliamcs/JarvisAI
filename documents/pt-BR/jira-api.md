# Acesso ao Jira (API REST por empresa: Cloud e Data Center)

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../jira-api.md">English</a> · <b>Português</b></p>

Referência compartilhada pelos agentes `jira-history` (somente leitura) e `jira-story` (leitura e escrita). Descreve o canal **alternativo**: como conectar no Jira - Cloud ou Server / Data Center - pela API REST, com as credenciais **da empresa** escolhida no primeiro passo do fluxo. O canal padrão é o MCP da Atlassian da ferramenta, quando a sessão tem um no site da empresa - a verificação que decide entre os dois está em [atlassian-access.md](atlassian-access.md).

**Índice**

<!-- toc -->

- [Por que "por empresa"](#por-que-por-empresa)
- [Cloud e Data Center](#cloud-e-data-center)
- [Configuração (uma vez por máquina)](#configuração-uma-vez-por-máquina)
- [Ordem de acesso para os agentes](#ordem-de-acesso-para-os-agentes)
- [Cliente `jira.ps1`](#cliente-jiraps1)
- [Sem PowerShell: `curl`](#sem-powershell-curl)
- [Regras de escrita](#regras-de-escrita)

<!-- /toc -->

## Por que "por empresa"

O Jarvis IA é usado em projetos de empresas diferentes, e cada uma tem o seu Jira (URL, conta e token). Por isso as credenciais ficam no bloco `companies[]` do arquivo de configuração, uma entrada por empresa, e todo acesso informa qual empresa usar. A skill `jarvis-dev` pergunta a empresa no primeiro passo de cada sessão (`scripts/jarvis_company.py list`) e repassa o id aos agentes.

## Cloud e Data Center

Cada empresa pode estar no Jira Cloud ou no Jira Server / Data Center, e a API muda. O Jarvis detecta qual vale para cada empresa (`scripts/atlassian_compat.py`) e os clientes - `jira.ps1`, `jira_client.py`, `publish_docs.py` e o teste de credenciais do setup - montam a partir disso os caminhos, os textos e a autenticação. Uma configuração escrita antes dessa camada continua funcionando sem mudança.

| | Jira Cloud | Jira Server / Data Center (8.x, 9.x, 10.x) |
| --- | --- | --- |
| API REST | `/rest/api/3` (a `/rest/api/2` também existe) | Só `/rest/api/2`, sob o context path do site (`https://jira.acme.com/jira/rest/api/2`) |
| Descrição e comentários | Atlassian Document Format (ADF, JSON) | Uma string em wiki markup (`h1.`, `*`, `{code}`) |
| Busca | `POST /rest/api/3/search/jql`, paginada por `nextPageToken`; um site que responde 404 cai para `/rest/api/3/search` com `startAt` | `POST /rest/api/2/search` com `startAt` |
| Épico do card | O campo `parent`; quando o Jira recusa (projetos company-managed antigos), o campo customizado "Epic Link", achado em `/rest/api/*/field` | O campo customizado "Epic Link" |
| Autenticação | Basic: e-mail + token de API | Bearer: personal access token (PAT); Basic com usuário + senha como alternativa |
| Pessoas | `accountId` | o nome de usuário (`name`) |
| Agile, anexos, `myself`, transições | `/rest/agile/1.0`; `/rest/api/3/issue/{chave}/attachments` (`X-Atlassian-Token: no-check`) | As mesmas rotas em `/rest/api/2` |

**Como a implantação é decidida**, o primeiro que responder:

1. o override da empresa, no bloco `jira` dela (abaixo);
2. o host: `*.atlassian.net` (e `*.jira.com`) é Cloud, sem chamada de rede;
3. o cache, `~/.jarvis/cache/atlassian.json` (a variável `JARVIS_ATLASSIAN_CACHE` aponta outro lugar), válido por 24 horas. Guarda só o que foi detectado (implantação, versão, rota de busca, tipo de autenticação): nunca token, senha, e-mail ou nome de usuário;
4. `GET /rest/api/2/serverInfo`, que responde no Cloud e no Data Center com `deploymentType` e `versionNumbers` (anônimo primeiro, com as credenciais quando o site pede).

Uma rota que responde **410**, ou **404** com algo que não é um "não encontrado" da API (uma página HTML, `null for uri`), faz o cliente detectar o site de novo e refazer a operação uma vez. Um 404 de recurso ("Issue does not exist") continua sendo erro. Num site próprio, um token Bearer recusado com 401, quando a empresa tem um usuário em `email`, é refeito uma vez com Basic (usuário + senha).

**Ver o que está em uso:** `python3 <jarvis-root>/scripts/jira_client.py --company <id> caps` (ou `jira.ps1 caps -Company <id>`; `--refresh` / `-Refresh` detecta de novo), e `python3 <jarvis-root>/scripts/atlassian_compat.py caps --company <id>` para Jira e Confluence juntos.

### Empresa com Jira (ou Confluence) Data Center

Todos os campos são opcionais; `null` ou `"auto"` é a detecção automática.

```json
"jira": {
  "base_url": "https://jira.acme.com/jira",
  "email": "",
  "token": "",
  "store_token": false,
  "deployment": "server",
  "jira_api": "2",
  "confluence_api": "v1",
  "confluence_base_url": "https://wiki.acme.com/confluence",
  "auth": "bearer"
}
```

| Campo | Valores | O que faz |
| --- | --- | --- |
| `deployment` | `auto` · `cloud` · `server` | Pula a detecção (`server` = Server ou Data Center) |
| `jira_api` | `auto` · `3` · `2` | A versão REST do Jira |
| `confluence_api` | `auto` · `v2` · `v1` | A API do Confluence ([confluence-api.md](confluence-api.md)) |
| `confluence_base_url` | URL | Confluence em outro host ou context path; sem ele, `<base_url>/wiki` no Cloud e, num site próprio, os context paths nenhum, `/confluence` e `/wiki` do host do Jira são testados |
| `auth` | `auto` · `basic` · `bearer` | `bearer` = personal access token (o `email` pode ficar vazio); `basic` = e-mail ou usuário + token de API ou senha |

- `base_url` mantém o context path de um site próprio (`https://jira.acme.com/jira`); o setup não corta mais para o host.
- O personal access token é criado no perfil do usuário do Data Center (**Perfil > Personal Access Tokens**). Vai em `token` ou na variável `JIRA_API_TOKEN_<ID>`, como no Cloud.
- `python setups/setup.py --company acme --jira-base-url https://jira.acme.com/jira` detecta o site, pede o personal access token (sem e-mail quando o site não é Cloud) e testa no `myself` da versão detectada.

## Configuração (uma vez por máquina)

O caminho recomendado é o setup unificado, `python setups/setup.py`: ele completa e testa o Jira de cada empresa listada no arquivo de uso (`<install.project_dir>/jarvis.config.json` (ex.: `C:\Users\voce\source\IA\jarvis.config.json`); veja [setup.md](setup.md)) (ou de uma só, com `--company <id>`), e grava a variável `JARVIS_CONFIG` apontando para o arquivo usado.

| Comando | O que faz |
| --- | --- |
| `python setups/setup.py` | Completa todas as empresas do arquivo |
| `python setups/setup.py --company acme --jira-base-url acme --jira-email voce@acme.com` | Uma empresa (cria se não existir); token digitado sem eco |
| `python setups/setup.py --company acme --company-name "Grupo Acme" --company-group Acme` | Nome e subdiretório dos artefatos |
| `python setups/setup.py --show` | Empresas e origem de cada token (mascarado) |
| `python setups/setup.py --enable jira --company globex` | Reabilita o Jira de uma empresa (sem --company: todas) |
| `python setups/setup.py --remove jira [--company <id>]` | Apaga tokens e credenciais (de todas, ou de uma) |

Formato de cada empresa no arquivo:

```json
{
  "id": "acme",
  "name": "Grupo Acme",
  "group": "Acme",
  "jira": {
    "base_url": "https://acme.atlassian.net",
    "email": "voce@acme.com",
    "token": "",
    "store_token": true
  }
}
```

- `id`: identificador curto, em minúsculas (é o `--company <id>` dos scripts e o `-Company <id>` do `jira.ps1`).
- `group` (opcional): subdiretório dos artefatos da empresa no diretório padrão (`artifacts.dir`) (`<base>/Acme/<Projeto>`).
- `store_token: true` guarda o token no arquivo (texto puro); `false` guarda-o só na variável de ambiente `JIRA_API_TOKEN_<ID>` (`<ID>` = id em maiúsculas, com o que não for letra ou número trocado por `_`; ex.: `JIRA_API_TOKEN_ACME`).
- O token é criado em <https://id.atlassian.com/manage-profile/security/api-tokens> (Cloud; no Data Center, um personal access token - veja [Cloud e Data Center](#cloud-e-data-center)). O setup detecta a implantação e testa as credenciais no `myself` da versão detectada (`/rest/api/3/myself` no Cloud, `/rest/api/2/myself` no Data Center) antes de gravar.
- Campos opcionais do bloco `jira` - `deployment`, `jira_api`, `confluence_api`, `confluence_base_url`, `auth` - sobrepõem a detecção; uma empresa sem eles funciona como antes.
- **Reinicie o terminal e o editor** (VS Code / Claude Code) depois do setup. Processos já abertos não enxergam variáveis novas.

Onde os scripts procuram o arquivo, nesta ordem: `--config`/`-Config`, variável `JARVIS_CONFIG` (o arquivo de uso), `~/.jarvis/config.json`.

## Ordem de acesso para os agentes

1. **MCP da Atlassian da ferramenta**, quando passa na verificação de [atlassian-access.md](atlassian-access.md): presente na sessão, autenticado e conectado ao site da empresa (`jarvis_company.py site <id>`). É o padrão sempre que está disponível.
2. **API REST com as credenciais da empresa**, quando a verificação falha ou o MCP falha no meio da execução: pelo cliente `jira.ps1 -Company <id>` (preferido) ou por `curl`.
3. **Conteúdo colado pelo usuário**, quando nenhum dos dois funcionar.

**Verificar a empresa e as credenciais, sem expor o token:**

| Comando | O que faz |
| --- | --- |
| `python3 <jarvis-root>/scripts/jarvis_company.py list` | Empresas, origem do token, sugestão |
| `python3 <jarvis-root>/scripts/jarvis_company.py resolve acme` | Confirma uma empresa (id, nome ou número) |
| `python3 <jarvis-root>/scripts/jarvis_company.py site acme` | Host do site Atlassian da empresa, para comparar com o site do MCP |
| `pwsh -NoProfile -File "<jarvis-root>/setups/jira/jira.ps1" config -Company acme` | O que o cliente usaria (token mascarado) |

`<skill-dir>` é o diretório da skill `jarvis-dev`. Empresa sem token → o usuário ainda não rodou o setup para ela ou não reiniciou o editor: diga isso e indique `python setups/setup.py --company <id>`. **Nunca imprima, registre ou grave o valor do token** (nem nos artefatos do Jarvis em `$JARVIS_ARTIFACTS_DIR`, nem em comandos exibidos ao usuário), e nunca use as credenciais de outra empresa.

## Cliente `jira.ps1`

Local: `<jarvis-root>/setups/jira/jira.ps1`, onde `<jarvis-root>` é a pasta que contém `agents/`, `documents/` e `setups/`:

- no repositório do Jarvis IA: a raiz do repositório;
- instalado no projeto: `<projeto>/.claude/` ou `<projeto>/.github/`;
- instalado no usuário: `~/.claude/` ou `~/.copilot/`.

Todo comando aceita `-Company <id>` (ou a variável `JARVIS_COMPANY`). Sem ele, o cliente usa a única empresa configurada; com várias, sai com código 2 pedindo `-Company`. A saída é JSON em UTF-8. Descrições e comentários (Atlassian Document Format no Cloud, wiki markup no Data Center) viram texto na leitura, e o texto enviado é convertido na escrita - em ADF na REST v3, em wiki markup na REST v2 (títulos `#`, listas `-`/`1.`, blocos de código). Use `pwsh` quando existir; senão, `powershell -ExecutionPolicy Bypass`.

| Comando | Uso | Tipo |
| ------- | --- | ---- |
| `config` | Empresa, URL, e-mail e origem do token que seriam usados (token mascarado); não acessa a rede | leitura |
| `caps [-Refresh]` | Implantação, versão REST, rota de busca e autenticação em uso ([Cloud e Data Center](#cloud-e-data-center)) | leitura |
| `myself` | Testa a conexão e mostra o usuário autenticado e a empresa | leitura |
| `get <CHAVE>` | Card normalizado: resumo, tipo, status, prioridade, responsável, pai, labels, descrição, critérios de aceite, subtarefas, vínculos, anexos, comentários e campos customizados preenchidos. Aceita URL do card no lugar da chave. `-Raw` devolve o JSON bruto da API | leitura |
| `comments <CHAVE>` | Todos os comentários (paginado) | leitura |
| `search -Jql "<jql>" [-Max 50]` | Busca issues | leitura |
| `transitions <CHAVE>` | Transições de status disponíveis | leitura |
| `comment <CHAVE> -Body "<texto>"` ou `-BodyFile <arquivo>` | Adiciona um comentário | **escrita** |
| `transition <CHAVE> -To "<transição, status ou id>"` | Muda o status | **escrita** |
| `create -Project <P> -Type Story -Summary "<título>" [-Description/-DescriptionFile] [-Labels a,b] [-Parent <CHAVE>] [-Epic <CHAVE>]` | Cria uma issue (`-Epic`: `parent` no Cloud, "Epic Link" no Data Center) | **escrita** |
| `update <CHAVE> [-Summary] [-Description/-DescriptionFile] [-Labels a,b] [-Parent] [-Epic] [-FieldsJson '{...}']` | Atualiza campos | **escrita** |

```bash
pwsh -NoProfile -File "<jarvis-root>/setups/jira/jira.ps1" get NN-1234 -Company acme
pwsh -NoProfile -File "<jarvis-root>/setups/jira/jira.ps1" comment NN-1234 -BodyFile /tmp/comentario.md -Company acme
```

Códigos de saída: `0` ok, `1` erro da API (a mensagem traz o status HTTP e o motivo: 401 credencial, 403 permissão, 404 card inexistente ou sem acesso), `2` erro de uso, empresa não informada/não encontrada ou Jira incompleto para a empresa.

**Textos longos** (descrição, comentário): grave num arquivo temporário e passe `-BodyFile` / `-DescriptionFile`, em vez de montar a string na linha de comando.

**Anexos e um comentário mantido atualizado:** o `jira.ps1` não envia arquivos. `python3 <jarvis-root>/scripts/jira_client.py --company <id> attach <CHAVE> --file <caminho> [--name <nome do arquivo>]` anexa um arquivo (um nome que o card já tem não é enviado de novo) e `... comment <CHAVE> --file <caminho> --marker <token>` reescreve o comentário que carrega o token em vez de criar outro. Mesmas credenciais, mesma regra: só as da empresa informada. Os testes de aceitação do `jarvis-dev` e do `jarvis-sdlc` publicam por eles (`scripts/publish_acceptance.py`).

**O quadro, as pessoas e o histórico de um card:** `jira_client.py --company <id> board <URL ou número do quadro>` imprime as colunas de um quadro com os status mapeados para cada uma; com `--column "<nome>"` (e `--assignee <e-mail | id de conta | me>`) lista os cards dessa coluna. `... user <e-mail | id de conta | me>` imprime o id de conta da Atlassian de uma pessoa, e `... changelog <CHAVE>` o histórico de um card (quem mudou o quê, e quando). São o que o intake do `jarvis-sdlc` usa para coletar os cards de uma empresa e para conferir quem aprovou ([sdlc.md](sdlc.md#onde-um-card-começa-e-onde-as-pessoas-respondem)); `--json` no `board` e no `changelog`.

**Criar e alterar cards, buscar e vincular** (um backlog de épicos, tarefas, labels e vínculos "Blocks"), na versão REST da empresa:

| Comando | O que faz |
| --- | --- |
| `jira_client.py --company <id> create --project NN --type Task --summary "..." [--description-file <md>] [--labels a,b] [--epic NN-10] [--parent NN-3] [--fields-json '{...}']` | Cria um card (`result=CREATED key=...`); a descrição é Markdown, enviada como ADF (v3) ou wiki markup (v2) |
| `... update <CHAVE> [--summary] [--description-file] [--labels a,b] [--add-label x] [--remove-label y] [--epic NN-10] [--fields-json]` | Altera um card; `--labels` substitui, `--add-label` / `--remove-label` mantêm as outras |
| `... search --jql "project = NN" [--max 50] [--fields a,b] [--count] [--json]` | Busca (`/search/jql` no Cloud, `/search` no Data Center, com o fallback); `--count` imprime só o número |
| `... link NN-1 NN-2 [--type Blocks]` | "NN-1 blocks NN-2" como o Jira mostra em NN-1. O vínculo é relido depois de criado: um que saiu invertido é removido e criado do outro jeito (`result=CORRECTED`); um que já existe não é criado de novo (`result=ALREADY`) |
| `... caps [--refresh] [--json]` | Implantação, versão REST, rota de busca e autenticação em uso |

## Sem PowerShell: `curl`

Carregue as variáveis da empresa na sessão do shell (o comando imprime o token: use-o só dentro do `eval`, nunca exiba a saída) e chame a API:

```bash
eval "$(python3 <jarvis-root>/scripts/jarvis_company.py env acme)"        # JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN da empresa

curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" -H "Accept: application/json" \
  "$JIRA_BASE_URL/rest/api/3/issue/NN-1234?expand=names&fields=*all"

curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" -H "Content-Type: application/json" -X POST \
  "$JIRA_BASE_URL/rest/api/3/issue/NN-1234/comment" \
  -d '{"body":{"type":"doc","version":1,"content":[{"type":"paragraph","content":[{"type":"text","text":"Comentário"}]}]}}'
```

No Server / Data Center as chamadas vão para `/rest/api/2`, sob o context path do site, com o personal access token como Bearer: `curl -sS -H "Authorization: Bearer $JIRA_API_TOKEN" "$JIRA_BASE_URL/rest/api/2/issue/NN-1234"`, e os textos são strings em wiki markup.

No PowerShell sem o cliente: `python3 <jarvis-root>/scripts/jarvis_company.py env acme --shell ps | Invoke-Expression`.

| Operação | Cloud (API v3) | Server / Data Center (API v2) |
| -------- | -------------- | ----------------------------- |
| Implantação e versão | `GET /rest/api/2/serverInfo` | `GET /rest/api/2/serverInfo` |
| Usuário autenticado | `GET /rest/api/3/myself` | `GET /rest/api/2/myself` |
| Card | `GET /rest/api/3/issue/{chave}?expand=names&fields=*all` | `GET /rest/api/2/issue/{chave}?expand=names&fields=*all` |
| Comentários | `GET /rest/api/3/issue/{chave}/comment` · `POST` com `{"body": <ADF>}` | `.../rest/api/2/...` · `POST` com `{"body": "<wiki markup>"}` |
| Busca | `POST /rest/api/3/search/jql` com `{"jql": "...", "maxResults": 50, "fields": [...]}` (404 → `/rest/api/3/search`) | `POST /rest/api/2/search` com `{"jql": "...", "startAt": 0, ...}` |
| Transições | `GET` / `POST /rest/api/3/issue/{chave}/transitions` com `{"transition": {"id": "21"}}` | o mesmo em `/rest/api/2` |
| Criar / atualizar | `POST /rest/api/3/issue` · `PUT /rest/api/3/issue/{chave}` com `{"fields": {...}}` | o mesmo em `/rest/api/2` |
| Vínculo | `POST /rest/api/3/issueLink` com `{"type": {"name": "Blocks"}, "inwardIssue": {...}, "outwardIssue": {...}}` | o mesmo em `/rest/api/2` |
| Campos (Epic Link) | `GET /rest/api/3/field` | `GET /rest/api/2/field` |

Na API v3, descrição e comentários usam Atlassian Document Format (JSON), e não texto puro; na API v2 são strings em wiki markup. Os critérios de aceite costumam ficar num campo customizado (`customfield_NNNNN`). Com `expand=names`, a resposta traz o nome legível de cada campo.

## Regras de escrita

- Escrever no Jira (comentar, criar, atualizar, mudar status) é uma ação visível para o time. Só faça com pedido explícito do usuário para aquela ação e mostre o conteúdo antes de enviar.
- `jira-history` nunca escreve no Jira.
- Escreva sempre no Jira da empresa escolhida; um card que não existe nela (404) não é motivo para tentar outra empresa - pergunte ao usuário.
