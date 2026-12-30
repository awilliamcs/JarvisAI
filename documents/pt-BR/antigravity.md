# Jarvis IA no Google Antigravity

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../antigravity.md">English</a> · <b>Português</b></p>

As quatro skills (`jarvis`, `jarvis-dev`, `jarvis-docs`, `jarvis-sdlc`) e os 60 agentes rodam no Google Antigravity (o
app, a IDE e a CLI `agy`) a partir da mesma fonte que atende o Claude Code, o GitHub Copilot e o OpenAI Codex. O Claude
Code continua sendo a ferramenta de referência. Esta página trata de:

- o que é instalado para o Antigravity;
- o que funciona diferente lá;
- o que não foi conferido contra a ferramenta real.

**Conteúdo**

<!-- toc -->

- [Instalar](#instalar)
- [O que é gravado onde](#o-que-é-gravado-onde)
- [O que muda em relação ao Claude Code](#o-que-muda-em-relação-ao-claude-code)
- [Permissões](#permissões)
- [Estatísticas e a sessão](#estatísticas-e-a-sessão)
- [jarvis-sdlc com o Antigravity](#jarvis-sdlc-com-o-antigravity)
- [Como plugin do Antigravity](#como-plugin-do-antigravity)
- [O que não foi verificado](#o-que-não-foi-verificado)

<!-- /toc -->

## Instalar

```bash
python setups/setup.py --target antigravity --scope user          # recomendado: pergunta o resto
python setups/install.py --target antigravity --scope user        # cópia em ~/.gemini/config
python setups/install.py --target antigravity --scope project --project /caminho/do/projeto
```

Com `install.project_dir` definido no arquivo de configuração, o setup funciona como para as outras ferramentas. Ele
monta a instalação em `<project_dir>/jarvis-antigravity` e a liga a partir de `~/.gemini/config` (junções). O
`--target all` também instala para o Antigravity.

Depois de instalar:

1. Abra uma conversa nova. O Antigravity lê as skills e os subagentes quando a conversa começa.
2. No app, confie no workspace quando instalou no escopo de projeto. Os hooks de um workspace só rodam numa pasta
   confiável.
3. Libere o que o fluxo precisa ([Permissões](#permissões)).
4. Chame uma skill: `/jarvis <pedido>`, `/jarvis-dev <card ou feature>`, `/jarvis-docs as-is`.

Se um agente da fonte usa uma ferramenta sem equivalente no Antigravity, a instalação falha e cita o agente e a
ferramenta. Um nome de ferramenta desconhecido num subagente do Antigravity pode fazê-lo parar de responder. O mapeamento
fica em `ANTIGRAVITY_TOOLS`, no `setups/install.py`.

## O que é gravado onde

| O quê | Onde (escopo de usuário) | Observações |
| ----- | ------------------------ | ----------- |
| Skills | `~/.gemini/config/skills/<skill>/` | Frontmatter só com `name` e `description` (sem `hooks:`); um bloco de equivalências do Antigravity logo depois do título. O `SKILL.md` da fonte nunca é alterado |
| Subagentes | `~/.gemini/config/agents/<nome>.md` | Um arquivo plano por agente: `name`, `description`, `tools` (mapeadas), `model` (`inherit` / `flash` / `pro`), `subagent: true`, `mainAgent: false` |
| Arquivos de agente por categoria | `~/.gemini/config/agents/<categoria>/<nome>.md` | Os caminhos que as skills citam. O Antigravity lê `agents/` com um nível de profundidade e não encontra `agent.md` nessas pastas, então elas não viram subagentes |
| Scripts, documentos, setups de execução | `~/.gemini/config/scripts`, `documents`, `setups/` | Ao lado das skills, para `<skill-dir>/../..` resolver como no repositório |
| Hooks | `~/.gemini/config/hooks.json` | Uma entrada nomeada, `jarvis-ia`, mesclada com os hooks que você já tem. O arquivo anterior fica como `hooks.json.bak-<data-hora>`; um arquivo que não é JSON válido fica intacto e a entrada vai para `hooks.jarvis.json` |

O escopo de projeto usa `<projeto>/.agents`: `skills/`, `agents/`, `hooks.json` e a raiz do Jarvis.

**Junto com o Codex.** No escopo de projeto o Codex também lê `<projeto>/.agents/skills`. Instalar os dois alvos no
mesmo projeto dá a cada `SKILL.md` as notas das duas ferramentas, cada bloco dizendo para qual ferramenta é. Os alvos da
pasta ficam registrados em `<projeto>/.agents/.jarvis-targets.json`, então reinstalar uma ferramenta mantém as notas da
outra. No escopo de usuário não há sobreposição: o Codex usa `~/.agents`, o Antigravity `~/.gemini/config`.

## O que muda em relação ao Claude Code

| Assunto | Claude Code | Antigravity |
| ------- | ----------- | ----------- |
| Chamar uma skill | `/jarvis-dev NN-123` | `/jarvis-dev NN-123`; `$ARGUMENTS` não é substituído, o pedido é a própria mensagem |
| Perguntas | `AskUserQuestion`, com o link do painel mostrado por um hook | Uma lista numerada no chat; a skill escreve o link do painel ela mesma |
| Hooks | No frontmatter da skill, ativos só enquanto ela está em uso | No `hooks.json`, ativos em toda conversa daquele escopo |
| Subagentes | Agentes em Markdown com `model` e `tools` | Subagentes do Antigravity, chamados com `invoke_subagent`. `opus` → `pro`, `haiku` → `flash`, o resto `inherit` |
| Nomes das ferramentas | Read, Glob, Grep, Edit, Write, Bash, WebSearch | `read_file`, `edit_file`, `write_file`, `run_command` (+ `manage_task`), `search_web` |
| Agentes só de leitura | Garantido pela lista `tools` | A lista de ferramentas não tem `edit_file` / `write_file`, mais uma linha dizendo ao agente para também não alterar arquivos por comandos |
| Comandos de um agente | O modo de permissão da sessão | Os agentes que rodam os scripts do Jarvis recebem `commandExecutionPolicy: auto`, porque o padrão `sandbox` barraria as gravações na pasta de artefatos. Os outros mantêm o padrão |
| Arquivos de instrução | `CLAUDE.md` | `AGENTS.md` e `GEMINI.md` |
| Tokens e custo | Lidos do transcript da sessão | Indisponíveis no uso interativo; o `jarvis-sdlc` lê os tokens do envelope do `agy` (sem custo) |
| RTK | `rtk hook claude` | Não instalado: o RTK não tem modo Antigravity (`rtk_bridge.py hook antigravity` não faz nada) |

O hook de estatísticas roda a cada início de conversa, chamada de modelo, comando de shell (`run_command`) e fim de turno
de toda conversa do Antigravity daquele escopo. Ele não registra nada quando não há execução do Jarvis aberta. Para
deixá-lo de fora:

```bash
python setups/install.py --target antigravity --scope user --antigravity-hooks none
```

O `install.antigravity_hooks` no arquivo de configuração guarda a escolha para o setup. Sem o hook, o fluxo e os gates
funcionam igual; o painel mostra só o que a skill registra ela mesma (`stats.py start`, `mark`, `bind`). O Antigravity
ignora um hook que falha, então um hook quebrado nunca barra uma chamada de ferramenta.

## Permissões

O fluxo grava os artefatos fora do repositório e fala com Jira, JEV, Confluence e o remoto do Git. Nas regras de
permissão do Antigravity (`~/.gemini/antigravity-cli/settings.json` para a CLI, as configurações do app para o app),
libere:

- a gravação na pasta de artefatos (`artifacts.dir`, os artefatos de cada empresa e o `docs.dir`);
- os comandos que o fluxo roda: `python3` / `python` e `git`;
- a rede do site Atlassian, do JEV e do remoto do Git.

As regras usam a forma `ação(alvo)`, por exemplo `command(git)` ou `write_file(C:/caminho/dos/artefatos/**)`. Confira a
sintaxe exata na documentação do Antigravity da sua versão. Um comando negado falha com erro de permissão, não com um
veredito de gate. As notas do Antigravity em cada skill mandam o modelo relatar isso em vez de contornar.

## Estatísticas e a sessão

O Antigravity não exporta variável de sessão para os comandos que roda. Os scripts olham, nesta ordem:

1. `CLAUDE_CODE_SESSION_ID`;
2. `JARVIS_SESSION_ID`, uma sobreposição neutra;
3. `CODEX_THREAD_ID`;
4. a sessão mais recente que os hooks do Codex ou do Antigravity registraram para a pasta atual nas últimas 12 horas.

O hook nomeia a sessão pela conversa raiz (`rootConversationId`, ou `conversationId`). A conversa de um subagente fica
como o `agent_id` dele. Duas conversas do Antigravity abertas no mesmo repositório ao mesmo tempo podem ser confundidas:
exporte `JARVIS_SESSION_ID` em uma delas para separá-las.

**Arquivos de instrução no digest.** As regras que vêm do `AGENTS.md` e do `GEMINI.md` já estão no contexto de uma
sessão do Antigravity. O `validate_constitution.py --digest` só as deixa de fora quando sabe que a sessão é do
Antigravity, pela variável `JARVIS_TOOL=antigravity`. O `jarvis-sdlc` a define. No uso interativo, defina você mesmo se
quiser o digest mais curto; sem ela, o digest imprime todas as regras.

## jarvis-sdlc com o Antigravity

`agents.default` = `antigravity` (ou `--tool antigravity`) roda cada etapa com a CLI do Antigravity:

```text
agy --output-format json --mode accept-edits [--model <m>] [--add-dir <artefatos>] -p "<leia o arquivo do prompt>"
```

- **O prompt vai num arquivo.** Texto puro no stdin não é documentado para o `agy`. O prompt é gravado numa pasta
  temporária (adicionada com `--add-dir`) e o `-p` leva uma linha curta pedindo para a ferramenta lê-lo. Um prompt longo
  nunca esbarra no limite da linha de comando. A pasta é apagada depois da execução.
- **A resposta** é lida do envelope JSON: `status` (só `SUCCESS` é sucesso), `response`, `error`, `num_turns` e `usage`
  (tokens de entrada, saída, raciocínio e cache). O envelope não tem custo.
- **Ações negadas.** Numa execução sem terminal, uma ação sobre a qual as regras perguntariam é negada e a execução
  segue, com saída 0 e um aviso no stderr. O driver conta esses avisos: uma execução com um deles não é sucesso, mesmo
  com saída 0.
- **Permissões.** O driver nunca acrescenta `--dangerously-skip-permissions`. Libere o que as etapas precisam em
  `permissions` do arquivo de configuração, ou troque os argumentos em `agents.tools.antigravity.args`. Pule as
  verificações de permissão só dentro de um contêiner descartável.
- **Login.** No runner, a chave de API do provedor `gemini` (driver `antigravity`): `{"gemini": {"api_key": "..."}}` no
  `JARVIS_AGENT_KEYS` vira `GEMINI_API_KEY`, que o `agy` só lê com `"modelProvider": "gemini"` no `settings.json`. O
  workflow grava esse arquivo quando o runner não tem um. O login de assinatura fica no cofre de credenciais do sistema,
  então só conta como login da própria máquina; num runner o Gemini entra na segunda rodada da
  [ordem de uso](sdlc.md#ferramentas-e-provedores-de-llm), com as chaves de API.
- **Capacidades.** Só `usage` é nativa. Saída estruturada, subagentes, retomada e skills seguem pelo caminho neutro até
  o driver ser validado contra a ferramenta real (`validated: false`).

Configuração do workflow: [setups/github/README.pt-BR.md](../../setups/github/README.pt-BR.md#com-o-antigravity).

## Como plugin do Antigravity

O Antigravity tem plugins (`plugin.json`, skills com nome `<plugin>:<skill>`), e o `agy plugin import` converte os
plugins do Claude Code do escopo de usuário. Nenhum dos dois é gerado ou usado aqui, por três motivos:

- os nomes com prefixo seriam diferentes de `/jarvis-dev`;
- os agentes convertidos manteriam os nomes de ferramenta do Claude Code;
- a importação não foi exercitada.

A instalação por links acima é a forma suportada.

## O que não foi verificado

Tudo aqui foi escrito a partir da documentação do Antigravity; o Antigravity não estava instalado na máquina onde isto
foi desenvolvido. Os testes automatizados cobrem:

- os arquivos gerados (frontmatter, o mapeamento de ferramentas, o `hooks.json` e a mesclagem dele);
- os comandos do hook;
- os scripts, com payloads no formato do Antigravity;
- o driver do `agy`, contra um envelope simulado.

Falta confirmar com a ferramenta real:

- o nome do argumento do comando de shell em `toolCall.args` do `run_command` (o hook aceita `CommandLine`,
  `commandLine`, `command` e `cmd`);
- se `result` / `error` do `PostToolUse` trazem o código de saída (sem `error`, o código é lido da saída, como no
  Codex);
- quantas vezes o `PreInvocation` roda num turno (o hook só abre uma execução para uma nova entrada do usuário);
- o texto exato do aviso de ação negada no stderr (o driver reconhece `denied`, `not permitted`, `not allowed`,
  `blocked by policy` / `permissions` / `sandbox` e `requires approval` / `permission`);
- que uma lista `tools` com `run_command` e `manage_task` é aceita como está, e que `commandExecutionPolicy: auto` deixa
  os scripts do Jarvis gravarem na pasta de artefatos;
- o adaptador `agy` do `jarvis-sdlc` como um todo.

Se algo não bater, `--antigravity-hooks none` remove a única parte que roda sozinha. As skills e os gates não dependem
dela.
