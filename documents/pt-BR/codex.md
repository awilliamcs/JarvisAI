# Jarvis IA no OpenAI Codex

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../codex.md">English</a> · <b>Português</b></p>

As quatro skills (`jarvis`, `jarvis-dev`, `jarvis-docs`, `jarvis-sdlc`) e os 57 agentes rodam no OpenAI Codex (CLI,
extensão de IDE e app desktop) a partir da mesma fonte que atende o Claude Code e o GitHub Copilot. O Claude Code
continua sendo a ferramenta de referência: esta página diz o que é instalado para o Codex, o que funciona diferente
lá e o que não foi conferido contra a ferramenta real.

**Índice**

<!-- toc -->

- [Instalar](#instalar)
- [O que é gravado e onde](#o-que-é-gravado-e-onde)
- [O que muda em relação ao Claude Code](#o-que-muda-em-relação-ao-claude-code)
- [Sandbox](#sandbox)
- [Estatísticas e a sessão](#estatísticas-e-a-sessão)
- [Como plugin do Codex](#como-plugin-do-codex)
- [O que não foi verificado](#o-que-não-foi-verificado)

<!-- /toc -->

## Instalar

```bash
python setups/setup.py --target codex --scope user          # recomendado: pergunta o resto
python setups/install.py --target codex --scope user        # cópia em ~/.agents e ~/.codex
python setups/install.py --target codex --scope project --project /caminho/do/projeto
```

Com `install.project_dir` preenchido no arquivo de configuração, o setup monta a instalação em
`<project_dir>/jarvis-codex` e a liga a partir da sua pasta de usuário (`install.mode` = `links`, o padrão), como já
faz para o Claude Code. `--target all` passa a instalar também para o Codex.

Depois de instalar:

1. Abra o Codex e rode `/hooks`: o Codex só executa um hook depois que você o revisa e confia nele. Repita depois de
   uma reinstalação que mude os hooks (outra pasta de instalação, outra versão dos comandos).
2. Libere a pasta de artefatos e a rede no sandbox ([Sandbox](#sandbox)).
3. Abra uma sessão nova e chame uma skill: `$jarvis <pedido>`, `$jarvis-dev <card ou feature>`, `$jarvis-docs as-is`.

## O que é gravado e onde

| O quê | Onde (escopo de usuário) | Observações |
| ----- | ------------------------ | ----------- |
| Skills | `~/.agents/skills/<skill>/` | Frontmatter só com `name` e `description`; um bloco de equivalências do Codex logo depois do título. O `SKILL.md` da fonte nunca é alterado |
| Scripts, documentos, arquivos dos agentes, setups de execução | `~/.agents/scripts`, `documents`, `agents/<categoria>/`, `setups/` | Ao lado das skills, para `<skill-dir>/../..` resolver como no repositório |
| Agentes personalizados | `~/.codex/agents/<nome>.toml` | `name`, `description` e `developer_instructions` (o corpo do arquivo do agente) |
| Hooks | `~/.codex/hooks.json` | Mesclados com os hooks que você já tem; o arquivo anterior fica como `hooks.json.bak-<data-hora>` |

O escopo de projeto usa `<projeto>/.agents` e `<projeto>/.codex` (o Codex só carrega hooks de projeto em projeto
confiável). `~/.codex` é `$CODEX_HOME` quando essa variável existe.

## O que muda em relação ao Claude Code

| Assunto | Claude Code | Codex |
| ------- | ----------- | ----- |
| Chamar uma skill | `/jarvis-dev NN-123` | `$jarvis-dev NN-123` (ou `/skills`); o pedido é a própria mensagem |
| Perguntas | `AskUserQuestion`, com o link do painel mostrado por um hook | Lista numerada no chat; a própria skill escreve o link do painel |
| Hooks | No frontmatter da skill, ativos só enquanto ela está em uso | No `hooks.json`, ativos em toda sessão do Codex daquele escopo |
| Subagentes | Agentes em Markdown com `model` e `tools` | Agentes personalizados em TOML; sem lista de ferramentas nem sandbox por agente, e o `model` é o que o Codex estiver usando (`agents.default_subagent_model` no `config.toml` muda isso) |
| Agentes somente leitura | Garantido pela lista `tools` | Uma instrução: agentes sem Edit/Write recebem uma linha dizendo para não criar nem alterar arquivos |
| Tokens e custo | Lidos do transcript da sessão | Do hook `PostModelRequest`; custo só para modelos com preço em `.stats/llm-prices.json` |
| RTK | `rtk hook claude` | `rtk hook codex`; o comando reescrito já volta liberado (é a resposta do próprio RTK para o Codex) |

Os hooks são globais: o de estatísticas dispara em todo comando de shell, pedido de permissão, prompt, fim de turno e
requisição ao modelo de toda sessão do Codex, e não grava nada quando não há execução do Jarvis aberta. O do RTK roda
antes de todo comando de shell e só reescreve com `rtk.enabled` igual a `true`. Para instalar menos hooks:

```bash
python setups/install.py --target codex --scope user --codex-hooks stats   # só estatísticas, sem o hook do RTK
python setups/install.py --target codex --scope user --codex-hooks none    # nenhum hook
```

(`install.codex_hooks` no arquivo de configuração guarda a escolha para o setup.) Sem hooks o fluxo e os gates
funcionam igual; o painel mostra só o que a própria skill registra (`stats.py start`, `mark`, `bind`).

## Sandbox

O fluxo grava os artefatos fora do repositório e conversa com Jira, JEV, Confluence e o remoto do Git. O sandbox
`workspace-write` padrão do Codex bloqueia as duas coisas. Em `~/.codex/config.toml`:

```toml
sandbox_mode = "workspace-write"

[sandbox_workspace_write]
writable_roots = ["C:/caminho/dos/artefatos"]   # artifacts.dir e os artefatos / docs.dir de cada empresa
network_access = true
```

Um script barrado pelo sandbox falha com erro de permissão ou de rede, não com veredito de gate; as notas do Codex em
cada skill mandam o modelo avisar em vez de contornar.

No `jarvis-sdlc` em runner, o `scripts/agent_driver.py` passa as pastas de artefatos ao `codex exec` como
`-c sandbox_workspace_write.writable_roots=[...]`. A rede precisa ser liberada em `agents.tools.codex.args`:

```json
"args": ["--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true"]
```

## Estatísticas e a sessão

No Claude Code todo comando conhece a sua sessão por `CLAUDE_CODE_SESSION_ID`. O Codex não documenta variável
equivalente, então os scripts olham, nesta ordem, `CLAUDE_CODE_SESSION_ID`, `JARVIS_SESSION_ID` (substituto neutro),
`CODEX_THREAD_ID` (usada quando o Codex a exporta) e, por último, a sessão mais recente que os hooks do Codex
registraram para a pasta atual nas últimas 12 horas. Duas sessões do Codex abertas ao mesmo tempo no mesmo repositório
podem, portanto, ser confundidas; exporte `JARVIS_SESSION_ID` em uma delas para separá-las.

Custos: a tabela de preços embutida só tem os modelos Claude. Acrescente os modelos que você usa em
`<artefatos>/.stats/llm-prices.json`:

```json
{ "gpt-x": { "input": 1.25, "output": 10, "cache_read": 0.125 } }
```

(US$ por milhão de tokens, da página de preços do provedor; os valores acima são só exemplo.) Sem preço, o painel
mostra os tokens e nenhum custo.

## Como plugin do Codex

`python setups/plugin_install.py --project-dir <dir> --target codex --mode plugin` monta `<dir>/jarvis-codex` como
plugin (`plugin.json`, `.codex-plugin/plugin.json`, `hooks/hooks.json`, as skills) e um marketplace local em
`<dir>/.agents/plugins/marketplace.json`, e roda `codex plugin marketplace add <dir>`. Plugins do Codex não levam
agentes, então os agentes em TOML vão para `~/.codex/agents` do mesmo jeito. Essa forma foi escrita pela documentação
e não rodou contra o Codex: prefira o padrão (`links`) até que tenha rodado.

## O que não foi verificado

Tudo aqui foi escrito pela documentação do Codex; ele não estava instalado na máquina onde isto foi desenvolvido. Os
testes automatizados cobrem os arquivos gerados (TOML válido, mescla do `hooks.json`, comandos dos hooks) e os scripts
com payloads no formato do Codex. Falta confirmar com a ferramenta real:

- que uma skill com descrição de até 1024 caracteres carrega (a documentação não informa limite; 1024 é o teto que o
  instalador aplica);
- qual shell executa o comando de um hook no Windows (os comandos foram escritos para funcionar em `sh`, `cmd` e
  PowerShell);
- os nomes dos campos dentro de `token_usage` do `PostModelRequest` (o hook aceita as grafias usuais) e o formato de
  `tool_response` (o código de saída é lido dos lugares comuns, com a saída dos próprios validadores como reserva);
- se o Codex exporta uma variável de sessão para os comandos que executa;
- a forma de plugin e o adaptador `codex exec` do `jarvis-sdlc`;
- que um servidor MCP da Atlassian adicionado ao Codex (`mcp_servers` no `config.toml`) fica visível para as skills e para os agentes personalizados: a verificação de [atlassian-access.md](atlassian-access.md) procura a capacidade, não um nome de ferramenta, e cai para a API REST quando não encontra.

Se algo não bater, `--codex-hooks none` tira a única parte que roda sozinha; as skills e os gates não dependem dela.
