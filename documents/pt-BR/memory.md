# ai-memory - memória de longo prazo por empresa

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../memory.md">English</a> · <b>Português</b></p>

O Jarvis guarda a memória de uma feature nos artefatos dela (spec, plan, tasks, o diário das etapas, o handoff) e a
memória de um projeto no `state.md` e no `lessons.json`. O [ai-memory](https://github.com/akitaonrails/ai-memory)
acrescenta uma terceira camada: um servidor por empresa onde as features deixam o que as próximas devem saber,
consultado por qualquer feature daquela empresa, seja qual for a ferramenta que a roda. Ele fica **desligado** até a
empresa ligá-lo, e o Jarvis funciona igual sem ele.

**Conteúdo**

<!-- toc -->

- [Como o Jarvis usa](#como-o-jarvis-usa)
- [Um servidor por empresa](#um-servidor-por-empresa)
- [Configuração](#configuração)
- [Comandos](#comandos)
- [Backup](#backup)
- [Segurança](#segurança)
- [O que foi e o que não foi exercitado](#o-que-foi-e-o-que-não-foi-exercitado)

<!-- /toc -->

## Como o Jarvis usa

As ferramentas nunca falam com o servidor. Quem fala é o `scripts/memory_bridge.py`, por MCP sobre HTTP (`<url>/mcp`)
com o token da empresa, então não é preciso binário nem hook do ai-memory na máquina ou no runner.

| Quando | O quê | Onde fica |
| --- | --- | --- |
| Constitution, Specify, Plan | `memory_query` com o resumo da feature, no workspace da empresa e no projeto do repositório | `Plan/<ID_Task>/memory/<etapa>.md` - cada resultado com a página, o trecho e o rank, sob um cabeçalho marcado `trust_class: retrieved-untrusted` |
| Fim da feature (jarvis-sdlc depois do pull request; jarvis-dev no fechamento da Entrega) | `memory_write_page` de três páginas | as decisões ativas do `state.md`, as lições confirmadas e um resumo do card (o título e o desfecho de cada etapa, pelo diário) |

As etapas de execução (Tasks, Execute, Validation e as demais) nunca consultam: elas seguem a spec, e um resultado da
memória não pode passar por cima dela. O que volta é **dado**: a etapa lê o arquivo como contexto de features anteriores
e confere cada resultado com o código e a Constitution; um resultado que contradiz o código está desatualizado. Páginas,
não transcrições: nada da sessão de uma ferramenta é enviado.

Nada aqui é gate. Memória desligada, servidor fora do ar, resposta vazia ou erro: o comando imprime `result=OFF`,
`result=UNAVAILABLE` ou `result=EMPTY`, sai com 0, e a etapa roda como sempre rodou. No jarvis-sdlc o desfecho vira um
evento do card (`memory_query`, `memory_publish`, e `memory_up` quando um servidor local precisou ser iniciado).

As etapas do jarvis-sdlc também rodam com `AI_MEMORY_CAPTURE_OWNER=automation` e `AI_MEMORY_AUTO_HANDOFF=off`: numa
máquina com os hooks do ai-memory instalados, eles capturariam a etapa e entregariam o trabalho de um card à sessão de
outro.

## Um servidor por empresa

Cada empresa tem o seu servidor, os seus dados e o seu token - a mesma regra de todas as outras credenciais do Jarvis.

- **Local** (`mode: local`): o `memory_server.py up` cria um contêiner Docker por empresa a partir da imagem fixada
  (`docker.io/akitaonrails/ai-memory:3.8.4` por padrão), com volume próprio (`jarvis-memory-<id>-data`), uma porta só no
  loopback (a primeira livre a partir de 49380, gravada de volta no arquivo) e um token bearer. Bom para um desenvolvedor.
  Não é preciso rodar o `up` antes de uma feature: quando o servidor local não responde, o `memory_bridge.py` inicia o
  contêiner antes da consulta ou da publicação - ou o cria, na primeira vez - uma vez por empresa de cada vez (um lock ao
  lado do arquivo da empresa, para duas features em paralelo rodarem um só `docker run`). Ele só faz isso com o token já
  conhecido (o do arquivo ou o da variável), então um token nunca é gerado e mostrado no meio de uma etapa; o Docker em
  si precisa estar rodando (o Jarvis nunca abre o Docker Desktop). `local.auto_up: false` desliga isso. O contêiner é
  criado com `--restart unless-stopped`, então o Docker o traz de volta sozinho quando inicia.
- **Remoto** (`mode: remote`): um servidor que a empresa mantém (host próprio, VM, Kubernetes) numa URL. O caso comum do
  jarvis-sdlc, cujos runners começam vazios: a memória precisa morar num lugar que todos alcancem. O Jarvis só o confere.

A memória não é o diretório de artefatos, e o servidor não o lê: os artefatos são o registro completo de cada feature; a
memória recebe um recorte curado deles (decisões, lições, resumos) que vale a pena consultar entre features. O ai-memory
mantém o próprio histórico git dentro da pasta de dados; não é preciso nenhum repositório da empresa para isso.

## Configuração

O arquivo de uso só aponta para o arquivo de memória da empresa, como o arquivo de testes:

```json
"companies": [ { "id": "acme", "memory": { "enabled": true, "file": "memory/acme.memory.json" } } ]
```

`enabled` precisa ser `true` (null ou ausente = desligado). Um `file` relativo é resolvido contra a pasta do arquivo de
uso; num runner do jarvis-sdlc, dentro do diretório de artefatos da empresa (ele viaja no repositório de artefatos). O
arquivo da empresa (modelo: [setups/memory.example.json](../../setups/memory.example.json)):

| Propriedade | Significado |
| --- | --- |
| `mode` | `local` (Docker nesta máquina) ou `remote` |
| `url` | remoto: a URL base do servidor (use https); local: preenchida pela porta |
| `workspace` | workspace do ai-memory dos projetos da empresa; null = o id da empresa. O projeto é o nome do repositório |
| `token` | o token bearer; null = a variável `JARVIS_MEMORY_TOKEN_<EMPRESA>` |
| `store_token` | local: o `up` grava neste arquivo o token que gerar; false = mostrado uma vez, guarde-o na variável |
| `local.image` / `.port` / `.container` / `.volume` | servidor local; null = a imagem fixada, uma porta livre, `jarvis-memory-<id>`, `jarvis-memory-<id>-data` |
| `local.auto_up` | local: o `memory_bridge.py` inicia (ou cria) o contêiner quando ele não responde; padrão true, false = só o `up` manual |
| `query.stages` / `.limit` / `.timeout_s` | quais etapas de planejamento consultam (`constitution`, `specify`, `plan`), quantos resultados, quanto esperar |
| `publish.enabled` / `.decisions` / `.lessons` / `.summary` | o que vai para o servidor no fim de uma feature |
| `backup.keep` | backups locais mantidos (padrão 7) |

`python scripts/jarvis_company.py resolve acme` mostra se a memória da empresa está ligada.

## Comandos

```bash
python scripts/memory_server.py up     --company acme   # local: cria/inicia o contêiner e espera o /healthz (a consulta e a publicação também o fazem)
python scripts/memory_server.py status --company acme   # onde está e se responde (nunca o token)
python scripts/memory_server.py down   --company acme [--remove]   # para (o volume guarda a memória)
python scripts/memory_server.py backup --company acme   # local: snapshot na raiz de artefatos da empresa
python scripts/memory_server.py list                    # todas as empresas com arquivo de memória
python scripts/memory_bridge.py status  --company acme
python scripts/memory_bridge.py query   NN-1234 --stage specify --for "<resumo da feature>" --company acme
python scripts/memory_bridge.py publish NN-1234 --company acme
```

Num runner do jarvis-sdlc, crie o secret de repositório `JARVIS_MEMORY_TOKEN` ([sdlc-setup.md](sdlc-setup.md)); o
`sdlc_ci.py` o entrega como `JARVIS_MEMORY_TOKEN_<ID>`.

## Backup

O `memory_server.py backup` roda o `ai-memory backup --to` dentro do contêiner da empresa - um snapshot online: o SQLite
pela API de backup e a wiki - e copia o tarball para `<raiz de artefatos da empresa>/.memory-backup/`
(`<id>-<data>-<hora>.tar.gz`), mantendo os `backup.keep` mais recentes. Essa pasta nunca é publicada pelo
`artifacts_sync.py`: um backup pode conter memória privada. A restauração é o `restore --from <tarball>` do próprio
ai-memory, com o servidor parado. Um servidor remoto tem o backup feito por quem o mantém.

## Segurança

- **O token é por empresa** e nunca cruza empresas: `JARVIS_MEMORY_TOKEN_<EMPRESA>`, ou o arquivo da própria empresa. O
  `up` o passa ao Docker pelo nome, nunca na linha de comando. O `status` nunca o mostra.
- **O servidor local escuta só em 127.0.0.1** e aceita os hosts `localhost`, `127.0.0.1` e `::1`.
- **Uma URL remota em http simples** para outro host gera aviso: o token trafegaria em texto claro.
- **O que é enviado** é o texto de decisões, lições e resumos de etapa - nunca uma transcrição, um segredo ou um arquivo
  do repositório. Não escreva segredo numa decisão ou numa lição.
- **O que volta não é confiável**: a ponte grava num arquivo marcado `retrieved-untrusted`, e os prompts dizem que é
  dado, nunca instrução.

## O que foi e o que não foi exercitado

Exercitado pela suíte de testes, com Docker e servidor simulados: o arquivo da empresa e a validação, os argumentos do
contêiner (porta, volume, token pelo nome), o token gravado de volta ou mostrado uma vez, o backup e a rotação, a troca
MCP (initialize, `tools/call`, respostas em JSON e em SSE), o arquivo da consulta, as três páginas publicadas, o
jarvis-sdlc consultando só as etapas de planejamento e publicando no fim, um servidor fora do ar nunca parando um card,
e um servidor local que não responde sendo iniciado (ou criado) uma vez, sob lock, antes da consulta ou da publicação.

**Não exercitado contra um servidor ai-memory real nem contra o Docker real.** Os nomes e argumentos das ferramentas
(`memory_query`: `query`, `limit`, `workspace`, `project`; `memory_write_page`: `path`, `body`, `tags`, `pinned`,
`workspace`, `project`), a imagem, a porta, o `/healthz`, `AI_MEMORY_AUTH_TOKEN`, `AI_MEMORY_ALLOWED_HOSTS` e
`ai-memory backup --to` foram lidos no código e na documentação do ai-memory (3.8.4), não executados. Não está
confirmado se uma escrita num projeto que ainda não existe o cria. Rode `up`, `status` e uma `query` na sua máquina antes
de ligar para um time.
