# Publicação no Confluence (MCP da ferramenta, ou API REST com e-mail + token por empresa)

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../confluence-api.md">English</a> · <b>Português</b></p>

Referência da publicação no Confluence da skill `jarvis-docs` (`scripts/publish_docs.py`). As páginas vão pelo MCP da Atlassian da ferramenta quando a sessão tem um no site da empresa, e pela API REST caso contrário (a verificação está em [atlassian-access.md](atlassian-access.md)); os dois caminhos gravam as mesmas páginas e o mesmo registro. A publicação é só um repositório para a documentação: os documentos canônicos ficam no diretório de documentação (`docs.dir`) e são convertidos e enviados daqui; nada neles depende do Confluence.

**Índice**

<!-- toc -->

- [Credenciais](#credenciais)
- [Caminho base (`--parent`)](#caminho-base---parent)
- [Páginas](#páginas)
- [Comandos](#comandos)
- [Chamadas da API (v2 no Cloud, v1 no Server / Data Center)](#chamadas-da-api-v2-no-cloud-v1-no-server--data-center)
- [Conversão (Markdown → formato storage)](#conversão-markdown--formato-storage)

<!-- /toc -->

## Credenciais

Confluence Cloud e Jira Cloud compartilham o site e a conta Atlassian, por isso a publicação usa o **bloco `jira` da empresa escolhida no primeiro passo** (`base_url`, `email` e o token de API - no arquivo ou na variável de ambiente `JIRA_API_TOKEN_<ID>`). No **Confluence Server / Data Center** o token é um personal access token (Bearer; o `email` pode ficar vazio), e um Confluence em outro host ou context path que não o do Jira vai em `confluence_base_url` do mesmo bloco ([jira-api.md](jira-api.md#empresa-com-jira-ou-confluence-data-center)). Nunca as credenciais de outra empresa; o token nunca é pedido no chat nem gravado em documento. Configure ou teste com `python setups/setup.py --company <id>`; confira com `python scripts/jarvis_company.py resolve <id>`.

Essas credenciais são a **alternativa**. Quando a ferramenta da sessão oferece um MCP da Atlassian autenticado e que alcança o site da empresa, a skill publica por ele, com a conta Atlassian do próprio usuário, e nenhum token é necessário: `publish_docs.py confluence-plan` diz o que publicar, as ferramentas do MCP criam e atualizam as páginas, `publish_docs.py confluence-record` grava os ids das páginas no `publish.json`. Os diagramas vão pela ferramenta de upload do MCP ou, quando ele não tem uma, por `publish_docs.py attach` (API REST). Sem MCP no site da empresa e sem token, a skill oferece Local.

## Caminho base (`--parent`)

| Forma | Exemplo | A página do tópico fica sob |
| ----- | ------- | --------------------------- |
| URL de página | `https://acme.atlassian.net/wiki/spaces/ENG/pages/123456/Arquitetura` | a página 123456 |
| URL do espaço | `https://acme.atlassian.net/wiki/spaces/ENG/overview` | a página inicial do espaço (a chave da URL pode ser um alias: a API resolve) |
| URL de página do Server / Data Center | `https://wiki.acme.com/confluence/display/ENG/Arquitetura`, `.../pages/viewpage.action?pageId=123456`, `.../spaces/ENG/pages/123456/Arquitetura` | essa página (qualquer context path) |
| URL de espaço do Server / Data Center | `https://wiki.acme.com/confluence/display/ENG`, `.../spaces/viewspace.action?key=ENG` | a página inicial do espaço |
| Chave do espaço | `ENG` | a página inicial do espaço |
| Caminho de títulos | `ENG/Arquitetura/Legado` | a página `Legado`, filha de `Arquitetura`, sob a página inicial; títulos que faltam só são criados com `--create-path` |

## Páginas

```
<caminho base>
└── <Projeto> - Documentação As-Is
    ├── <Projeto> - As-Is - Arquitetura As-Is
    ├── <Projeto> - As-Is - Catálogo de regras de negócio
    └── ...
```

| Página | O que é |
| --- | --- |
| `<Projeto> - Documentação As-Is` | Tópico: tabela-índice dos pacotes |
| `<Projeto> - As-Is - Arquitetura As-Is` | Uma subpágina por pacote; diagramas PNG e anexos da página |

To-Be: o mesmo, mais uma página por serviço (`<Projeto> - To-Be - <serviço>`) com a especificação e o runbook como filhas. Os títulos seguem o idioma configurado (`As-Is Documentation`, `Business rules catalog` em inglês).

O `publish.json` (na pasta do modo) guarda, por site e espaço, o id da página e o hash do conteúdo de cada pacote: republicar atualiza as mesmas páginas (nova versão no Confluence) e pula as que não mudaram; uma página renomeada ou movida à mão continua sendo encontrada pelo id.

## Comandos

```bash
python scripts/publish_docs.py confluence as-is --parent "ENG/Arquitetura" --create-path --dry-run --company acme --root <repo>
python scripts/publish_docs.py confluence as-is --parent "https://acme.atlassian.net/wiki/spaces/ENG/pages/123456" --company acme --root <repo>
python scripts/publish_docs.py confluence to-be --parent ENG --title "Pedidos - Arquitetura alvo" --company acme --root <repo>
python scripts/publish_docs.py convert <documento.md>      # formato storage de um documento (inspeção)

# pelo MCP da ferramenta: plano -> ferramentas do MCP -> registro
python scripts/publish_docs.py confluence-plan as-is --space ENG --parent-id 123456 --parent "ENG/Arquitetura" --company acme --root .
python scripts/publish_docs.py confluence-record as-is --results results.json --company acme --root .
python scripts/publish_docs.py attach --page-id 123457 --company acme flows.png    # anexos, quando o MCP não envia arquivo
```

Só documentos aprovados são publicados (`jarvis_docs.py approve`); `--allow-draft` apenas quando rascunhos forem pedidos explicitamente.

## Chamadas da API (v2 no Cloud, v1 no Server / Data Center)

A versão vem do `scripts/atlassian_compat.py` ([jira-api.md](jira-api.md#cloud-e-data-center)): o **Confluence Cloud** usa a v2 (`<site>/wiki/api/v2`) - os endpoints de conteúdo da v1 foram removidos (HTTP 410) - e a v1 só para subir anexos; um site Cloud que ainda não tem a v2 cai para a v1 (uma rota da v2 que responde 404 ou 410 faz o cliente detectar de novo e refazer uma vez). O **Confluence Server / Data Center** só tem a v1, sob o context path próprio do site (nenhum, `/confluence`, ...), nunca um `/wiki` fixo. As respostas da v2 são convertidas para o formato da v1, então o `publish_confluence` é o mesmo nos dois.

| Para quê | Cloud (v2) | Server / Data Center (v1, `<base>` com o context path) |
| -------- | ---------- | ------------------------------------------------------ |
| Página pelo id | `GET /wiki/api/v2/pages/{id}` | `GET <base>/rest/api/content/{id}?expand=version,space,ancestors` |
| Página pelo título | `GET /wiki/api/v2/pages?space-id={id}&title={título}&status=current` | `GET <base>/rest/api/content?spaceKey={KEY}&title={título}&type=page` |
| Filhas | `GET /wiki/api/v2/pages/{id}/children?limit=250` | `GET <base>/rest/api/content/{id}/child/page?limit=250` |
| Espaço (id, chave, página inicial) | `GET /wiki/api/v2/spaces?keys={KEY}` - a chave da URL pode ser um alias (`ENG` → `ENGINEERING`): a API resolve | `GET <base>/rest/api/space/{KEY}?expand=homepage` |
| Criar página | `POST /wiki/api/v2/pages` (`spaceId`, `parentId`, `body.representation: storage`) | `POST <base>/rest/api/content` (`type: page`, `space.key`, `ancestors[{id}]`, `body.storage`) |
| Atualizar página | `PUT /wiki/api/v2/pages/{id}` (`version.number` + 1) | `PUT <base>/rest/api/content/{id}` (`version.number` + 1) |
| Anexo existente | `GET /wiki/api/v2/pages/{id}/attachments?filename={nome}` | - |
| Anexo: criar | `POST /wiki/rest/api/content/{id}/child/attachment` | `PUT <base>/rest/api/content/{id}/child/attachment` (cria ou versiona; `POST` quando o site recusa o `PUT`) |
| Anexo: nova versão | `POST /wiki/rest/api/content/{id}/child/attachment/{idDoAnexo}/data` (o `PUT` foi removido) | o mesmo `PUT` |
| Detecção | `GET /wiki/api/v2/spaces?limit=1` | `GET <base>/rest/api/space?limit=1`, testando os context paths nenhum, `/confluence` e `/wiki` quando `confluence_base_url` não está definido |

Os anexos vão como multipart `file` com o cabeçalho `X-Atlassian-Token: nocheck`. Autenticação: HTTP Basic com `email:token` no Cloud; personal access token (`Authorization: Bearer`) no Server / Data Center (`auth: basic` para usuário + senha). Erros: `401` → as credenciais da empresa foram recusadas; `403` → sem permissão no espaço ou na página; `404` no caminho base → página ou espaço não encontrado (confira o caminho ou use `--create-path`).

## Conversão (Markdown → formato storage)

Títulos, parágrafos, negrito/itálico/tachado, código inline, links, listas (aninhadas, numeradas), citações, linhas horizontais, tabelas (linha de cabeçalho) e blocos de código (macro `code`, com a linguagem). Imagens locais (`![..](assets/x.png)`) viram `<ac:image><ri:attachment/></ac:image>` e o arquivo sobe como anexo da página; links para arquivos locais (`assets/openapi.yaml`) viram links de anexo; links para o arquivo de outro pacote viram texto simples (as páginas têm outros títulos). Comentários HTML e o front matter são removidos.
