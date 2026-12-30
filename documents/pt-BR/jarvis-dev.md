# jarvis-dev - o fluxo de desenvolvimento guiado por especificação

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="setup.md">Setup</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <a href="../jarvis-dev.md">English</a> · <b>Português</b></p>

Primeiro passo de toda sessão: mostra o link do painel de estatísticas e pergunta a empresa (opções lidas do arquivo de configuração - cada uma com o seu Jira e o seu diretório de artefatos). Depois, o fluxo SDD: Constitution → Specify → Plan (opcional) → Tasks (sempre gera `tasks.md`) → Execute (teste primeiro: red → green → refactor por tarefa) → Validation → testes de aceitação (para a empresa com arquivo de testes: o projeto roda, os cenários da feature são executados e a evidência vai para o card) → Entrega (push dos commits depois da Validation e dos testes de aceitação; na Entrega o usuário seleciona os documentos), com validadores determinísticos **encadeados** (um gate chama o anterior), uma única pergunta de confirmação por etapa (ou avanço automático, se pedido no prompt), gate de testes por script (`run_gate.py`, com contagem de testes), Verifier independente, validação final (negócio + code review da feature inteira, a única revisão de código do fluxo, com correção automática em até 5 rodadas) e, no fim, o texto da PR. Enquanto roda, um painel local (`http://127.0.0.1:8765`) mostra início e fim, tokens de entrada e de saída com estimativa de custo em US$ (pela tabela de preços publicada da Anthropic), modelo LLM, agentes utilizados, o fluxo por etapa (nome e status; clique para detalhes), o resumo do prompt inicial, os artefatos gerados com link e a previsão do tempo restante - tudo gravado em `Resume/<ID_Task>/statistics.json` (fonte do painel) e `statistics.md`. Com o **JEV** (TypeSafe "System One", modelo de decisão, não LLM) habilitado para a empresa, as decisões pequenas do fluxo - escopo, agente por tarefa, dimensões implícitas, lint semântico dos critérios, granularidade das tarefas, dedup de lições, relevância das regras do Constitution - vêm com confiança calibrada em ~100 ms, e a skill só segue a resposta quando a confiança passa do limiar

As regras que o fluxo impõe, por que existem e o que acontece quando uma não é cumprida estão explicadas em linguagem simples no [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide) da Wiki (em inglês); as etapas, os estados e as jornadas estão desenhados em [Flows and states](https://github.com/awilliamcs/JarvisAI/wiki/Flows-and-states).

**Conteúdo**

<!-- toc -->

- [Linhas de prompt](#linhas-de-prompt)
- [Fluxo compacto](#fluxo-compacto)
- [Diretório dos artefatos](#diretório-dos-artefatos)
- [Como o fluxo garante qualidade](#como-o-fluxo-garante-qualidade)
- [Etapa Validation](#etapa-validation)
- [Etapa Testes de aceitação](#etapa-testes-de-aceitação)
- [Etapa Entrega (Resume)](#etapa-entrega-resume)
- [Pull request e seus guardrails](#pull-request-e-seus-guardrails)
- [Agentes personalizados por empresa](#agentes-personalizados-por-empresa)
- [Guardrails por empresa](#guardrails-por-empresa)

<!-- /toc -->

<p align="center">
  <img src="../assets/dev-flow.pt-BR.png" alt="jarvis-dev: as etapas de uma feature" width="880">
  <br><sub><em>jarvis-dev: as etapas de uma feature</em></sub>
</p>

## Linhas de prompt

| O que você quer | Linha de prompt |
| --------------- | --------------- |
| Feature completa a partir de um card do Jira | `/jarvis-dev implementa o card NN-1234` |
| Feature completa sem card | `/jarvis-dev specify feature exportar pedidos em CSV` |
| Sem parar para confirmar cada etapa | `/jarvis-dev avanço automático, implementa o card NN-1234` |
| Artefatos em outro idioma (o padrão é o `language` da empresa) | `/jarvis-dev implementa o NN-1234, gere os artefatos em inglês` |
| Só gerar/atualizar o Constitution | `/jarvis-dev constitution` |
| Só a spec (para e espera sua aprovação) | `/jarvis-dev specify o card NN-1234` |
| Discutir áreas cinzentas antes da spec | `/jarvis-dev discuss feature checkout em duas etapas` |
| Plano técnico de uma spec aprovada | `/jarvis-dev plan NN-1234` |
| Quebrar em tarefas | `/jarvis-dev tasks NN-1234` |
| Executar as tarefas aprovadas | `/jarvis-dev implement NN-1234` |
| Validar uma implementação contra a spec | `/jarvis-dev validate NN-1234` |
| Validação final: negócio + code review da feature, com correção | `/jarvis-dev validation NN-1234` |
| Refazer o texto da PR e o documento de decisões | `/jarvis-dev delivery NN-1234` (aliases `entrega`, `pr`, `summary`, `resumo`) |
| Retomar de onde parou (outra sessão) | `/jarvis-dev resume` |
| Registrar uma decisão de projeto | `/jarvis-dev record decision: fila SQS em vez de cron` |

Toda sessão começa com a pergunta "para qual empresa?", com as opções do arquivo de configuração (a sugerida vem primeiro; com uma só, a skill apenas anuncia) - a resposta define o Jira usado e o diretório dos artefatos. Cada etapa termina num gate determinístico e numa única pergunta com opções (aprovar e avançar, aprovar e pular a etapa opcional seguinte, ajustar); as aprovações que os gates exigem entram nessa mesma pergunta. Nenhuma etapa é pulada em silêncio. Depois da Validation aprovada (e dos testes de aceitação, para a empresa que os tem), os commits da feature são publicados (`git push` pelo `push_feature.py`, nunca com `--force`, só quando a branch faz merge com a base do pull request e o último Build rodou no código desse mesmo commit), o CI do commit publicado é lido (`ci_status.py`: vermelho para e pergunta), a Entrega pergunta quais documentos gerar e, no fim, abre o pull request - nunca faz o merge ([Pull request e seus guardrails](#pull-request-e-seus-guardrails)). Qualquer outro `git push` e deploy sempre exigem pedido explícito, mesmo no modo automático.

## Fluxo compacto

Para uma alteração pequena de código (até três arquivos, uma frase, nada novo, sem superfície sensível) o roteador roda Specify (inline: problema, 1 a 3 critérios EARS, fora do escopo) → Tasks (`tasks.md` com 1 a 3 tarefas) → Execute (teste primeiro: testes a partir dos critérios, vistos falhando pelo `run_gate.py --level red`, depois a implementação e o gate da tarefa; um Conventional Commit por tarefa) → Validation (validação de negócio + code review do diff, correção automática, no máximo 2 rodadas) → push → pull request, com **uma única rodada de perguntas** (spec e tasks aprovadas juntas - com as decisões de desenvolvimento da alteração na mesma chamada, até quatro perguntas -, onde você pode mandar para o fluxo completo) e a execução no painel com o perfil `Compacto`. Nunca regenera o Constitution (só lê o digest), não tem Verifier, Plan nem Entrega: com o pull request ligado, escreve um `pull-request.md` curto (pelo agente de pull request da empresa, quando há um) e abre o pull request; o documento de decisões sai sob demanda com `/jarvis dev delivery <ID_Task>`. Uma alteração que cresce durante a execução é escalada para o fluxo completo, nunca esticada. Detalhes: [skills/jarvis-dev/references/quick.md](../../skills/jarvis-dev/references/quick.md).

## Diretório dos artefatos

O `jarvis-dev` não grava nada dentro do repositório: os artefatos de todos os projetos e microserviços de uma empresa ficam centralizados no diretório de artefatos **daquela empresa** (`companies[].artifacts.dir`, passo [2/3] do `setup.py`) - e, por isso, **nunca entram nos commits**. O diretório da variável `JARVIS_ARTIFACTS_DIR` é o padrão, para empresas sem diretório próprio e para as estatísticas. Configure uma vez por máquina e reinicie o terminal e o editor.

Trabalha em mais de uma empresa? Cadastre-as em `companies` no arquivo de configuração, cada uma com o seu `artifacts.dir`: a empresa escolhida no primeiro passo do fluxo define onde os artefatos vão (`acme` → `C:\dev\jarvis-artifacts\Acme\<Projeto>`). Informe também a raiz dos repositórios de cada empresa (`artifacts.projects_root`, ex.: `C:\dev\Projetos\Acme`) e a posição do repositório vira a sugestão automática da empresa.

```
<artifacts.dir da empresa>/
└── [<Empresa>/]<Projeto>/
    ├── state.md
    ├── lessons.md
    ├── Constitution/
    ├── Plan/
    │   └── <ID_Task>/
    └── Resume/
        └── <ID_Task>/
```

| Caminho | O que fica ali |
| --- | --- |
| `<artifacts.dir da empresa>/` | Ou JARVIS\_ARTIFACTS\_DIR (padrão) para empresa sem dir próprio |
| `[<Empresa>/]<Projeto>/` | &lt;Empresa&gt; = group da empresa ou subpasta pela posição do repositório na raiz de projetos; &lt;Projeto&gt; = pasta raiz do git (ou $JARVIS\_PROJECT) |
| `state.md` | Decisões (AD-NNN) do projeto, numeradas pelo `state_memory.py` |
| `lessons.md` | Lições (lessons.json é o estado canônico) |
| `evals/` | candidates.jsonl - falhas reais do fluxo que podem virar casos de eval do próprio Jarvis; proposals/ do `eval-writer` |
| `Constitution/` | guidelines.md, business.md, architecture.md, jira/&lt;chave&gt;.md (ex.: nn-1234.md) |
| `Plan/<ID_Task>/` | spec.md, clarify.md, context.md, plan.md, tasks.md, handoff.md (snapshot de pausa da feature), diary.jsonl (etapa a etapa, com ferramenta e modelo), memory/ (o que o ai-memory da empresa devolveu, quando ligado), gate-log.jsonl, validation.md, final-validation.md, executions.json (execuções da feature), questions.jsonl (perguntas e decisões), delivery-package.md, custom/ (relatórios dos agentes da empresa), sdlc/ (estado do card no `jarvis-sdlc`) |
| `Resume/<ID_Task>/` | pull-request.md, decisions.md, statistics.\* (etapa Entrega); `acceptance_vN/` - plano, resultados, relatório e evidências dos testes de aceitação |

`<ID_Task>` é a chave do card do Jira (ex.: `NN-1234`) ou, sem card, um slug da feature. Todo arquivo gerado tem nome em minúsculas. O conteúdo sai no idioma da empresa (`language` no arquivo de configuração, por empresa ou na raiz; inglês por padrão), a menos que o prompt peça outro idioma. A estrutura acompanha: com `language` começando por `pt`, títulos, rótulos e status saem em português; com qualquer outro idioma, em inglês. Os gates aceitam as duas formas. Para ver as empresas: `python scripts/jarvis_company.py list`; os caminhos do projeto atual: `python scripts/jarvis_paths.py --company acme [--task NN-1234]`.

## Como o fluxo garante qualidade

- **Gates determinísticos encadeados:** cada etapa fecha com um script Python (`validate_spec`, `validate_plan`, `validate_tasks`, `validate_state`, `validate_validation`, `validate_resume`), e cada `--checkpoint` roda também o gate da etapa anterior - não há como chegar ao Execute com a spec pendente. Em escopo Grande/Complexo, `validate_spec.py --strict-ears` reprova critérios vagos ("adequadamente", "rapidamente") e IF/THEN sem resultado concreto.
- **Constitution por mudança, não por calendário - e no máximo a cada 4 dias:** `validate_constitution.py --plan` compara, por documento, o hash dos arquivos-fonte que o alimentam (manifestos, CI, linters, configs de teste, docs; lockfiles fora) com o `fontes_hash` gravado por `--stamp`. Fontes alteradas só pedem atualização depois de 4 dias da última (carência, `--min-age`), e a atualização é incremental: o plano lista os arquivos que mudaram e as seções a revisar. Mais de 45 dias também atualiza. Cada fase lê só o digest de que precisa (`--digest <fase>`) e não redescobre no código o que já está nele.
- **Uma worktree por feature:** no início do Execute, `worktree.py ensure` põe a branch da feature numa pasta só dela, fora do repositório (preparada com o `worktree.copy` / `worktree.setup` da empresa), e todo comando da feature roda lá; cada pasta de trabalho tem uma trava que os gates, a checagem do commit e o push respeitam, então duas sessões nunca dividem a mesma árvore. Ligado por padrão (`companies[].worktree`); os cards do `jarvis-sdlc` seguem a mesma configuração, exceto num runner de CI.
- **Features paralelas no mesmo projeto:** cada feature guarda o snapshot de pausa no seu próprio `Plan/<ID_Task>/handoff.md`; os arquivos do projeto são escritos com trava e substituídos de forma atômica - as lições (`lessons.json`) e as decisões do `state.md`, cujo número AD-NNN vem do `state_memory.py decision add`, nunca do modelo. Uma worktree git do repositório é o mesmo projeto do checkout principal (mesmos artefatos, mesma empresa). No `jarvis-sdlc`, os runners se encontram no repositório de artefatos, cujo clone recebe merge drivers que juntam os dois lados desses arquivos.
- **Memória de longo prazo por empresa (opcional):** com o ai-memory ligado para uma empresa ([documents/pt-BR/memory.md](memory.md)), a Constitution, a Specify e o Plan consultam o servidor da empresa pelo `memory_bridge.py` e leem o que features anteriores deixaram lá como dado não confiável, e o fim de cada feature publica as decisões ativas, as lições confirmadas e o resumo. Um servidor por empresa (contêiner Docker local ou servidor remoto), com token próprio; nunca é gate.
- **Grafo de código - localizar antes de ler:** `code_graph.py` mantém um índice do repositório (símbolos com assinatura e linhas, imports, testes, rotas) e responde a consultas curtas (`outline`, `symbol`, `usages`, `impact`, `tests-for`, `slice`, `callers`...), no lugar de ler arquivos inteiros. Alimenta o gate Quick (`{affected_tests}`), o `Where` das tarefas, o payload dos sub-agentes e a fidelidade do `architecture.md`. Toda resposta traz validade e confiança; o grafo localiza, o código prova. O painel mostra a leitura de código de cada execução.
- **Perguntas antes do desenvolvimento:** o Clarify da Specify tem uma quarta categoria, **Decisões de Desenvolvimento** - o que o Execute e a Validation parariam para perguntar: o limite do escopo, uma dependência nova (a emenda ao Constitution é perguntada agora), testes existentes que contradizem o comportamento novo, mudança de contrato ou de dados, como testar. Cada uma é resolvida (um ID de requisito, `Fora do Escopo`) ou tomada como premissa, e o checkpoint as lista; uma spec inline pequena as leva na linha `**Decisões**` do `tasks.md`. Até quatro perguntas vão numa chamada (com "aceitar as recomendações"), nunca uma de cada vez. O Execute as lê antes da primeira tarefa, e o desenvolvimento não para por uma decisão já tomada. `validate_spec.py` e `validate_tasks.py` as exigem (aviso para a spec aprovada antes de elas existirem).
- **Teste primeiro (TDD do tamanho de uma tarefa):** no Execute, os testes de cada tarefa são escritos a partir dos critérios de aceite e **vistos falhando** antes de qualquer implementação - `run_gate.py <ID> --level red --task T[N] --tests "<testes novos>"`, com veredito invertido (os testes falharem é o PASS) -, depois a implementação mínima faz o gate da tarefa passar (green) e por fim vem a limpeza com os testes verdes (refactor). Um `tasks.md` com `**Ciclo**: tdd` torna isso regra dos gates: o gate verde não roda para tarefa com testes e sem red, e o `validate_state.py` reprova a feature; `--no-red "<motivo>"` cobre refatoração sem mudança de comportamento e teste de comportamento que já existia, e o Verifier lê cada motivo.
- **Gate de testes por script:** `run_gate.py <ID> --level check|quick|full|build|sensor|red` executa o comando do `tasks.md`, grava `gate-log.jsonl` (exit, total, passaram, falharam, pulados por runner) e reprova quando a contagem de testes cai, quando os pulados sobem ou quando um teste que existia na base do branch sumiu ou foi pulado (nomes comparados com o merge-base, `tests_inventory.py`) - excluir ou pular um teste em silêncio vira erro, não uma checagem de memória.
- **Gates sem reprocesso:** por tarefa roda um recorte (lint e testes dos arquivos alterados); no fim da fase, o `check` (compila + lint); a suíte inteira roda uma vez, no Verifier. O script normaliza LF/CRLF dos arquivos alterados antes de cada gate, não roda de novo um gate que já passou para o mesmo código, tem timeout e roda partes independentes em paralelo; o sensor de mutação roda só o teste que cobre o trecho, a re-verificação reaproveita o que não mudou e a Validation roda um gate por rodada.
- **Rastreabilidade ponta a ponta:** requisito da spec → campo `Requirement` de cada tarefa → `**Hash**` do commit gravado na tarefa → evidência `arquivo:linha` no relatório do Verifier. Os gates cruzam cada elo, inclusive tarefa ↔ commit (`validate_tasks.py --commits` na retomada).
- **Commits rastreáveis:** um commit atômico por tarefa (Conventional Commits; rodapé `Refs: <CHAVE>` quando a feature veio de um card do Jira), sem code review por tarefa: a revisão de código é uma só, sobre a feature inteira, na Validation. A mensagem não cita a tarefa nem a spec, que não são versionadas: o vínculo tarefa → commit é o `**Hash**` gravado no `tasks.md` logo depois do commit.
- **Verifier independente (autor ≠ verificador):** depois do último commit, um sub-agente novo rederiva a cobertura (evidência-ou-zero), injeta mutações na árvore real e as reverte com `git restore` (sensor de discriminação; só falha de asserção conta como mutante morto), grava `validation.md` e devolve o veredito com a lista de sinais. O gate de conclusão reprova relatório inconsistente, evidência `arquivo:linha` sem asserção real, mutante sobrevivente, gate-log com falha ou contagem menor, tarefa sem commit, PASS antigo (intervalo fora do HEAD) e árvore suja.
- **Versões por execução:** cada invocação da skill é uma execução com número N no ID_Task (`Plan/<ID>/executions.json`). Os documentos da feature são gravados como `<nome>_vN.md` (cópia na escrita: `jarvis_paths.py --task <ID> --doc <nome> --write`; versões anteriores nunca são editadas; os gates leem a última) e as estatísticas de cada execução ficam em `statistics_vN.md`, com um fluxo `vN` no painel; chamar a skill várias vezes na mesma sessão não mistura nada.
- **Resumo geral por empresa:** `/jarvis general-summary [empresa]` (ou `stats.py summary --company <id>`) abre no painel a visão de todas as features do jarvis-dev da empresa - tempo, tokens, custo, execuções e etapas -, com filtros e clique numa tarefa para ver só ela.
- **Custo estimado, não fatura:** o painel calcula o custo em US$ com uma tabela de preços embutida em `stats.py`, lida da página de preços da Anthropic em 2026-09-30. Quando os preços mudarem ou sair um modelo novo, sobrescreva sem mexer no código: crie `llm-prices.json` na pasta de estatísticas (`stats.dir`, ou `<artifacts.dir>/.stats`). Formato em [statistics.md](../../skills/jarvis-dev/references/statistics.md).
- **Link do painel garantido:** um hook síncrono mostra `📊 Dashboard: <url>` junto de toda pergunta (`AskUserQuestion`) do fluxo, sem tocar na pergunta; as decisões do JEV no roteador `/jarvis` têm página própria no painel (`stats.py url --router`).
- **Lições com dono:** o orquestrador destila os sinais do Verifier em `lessons.py add` (PASS e FAIL); o gate avisa quando há sinal sem lição registrada.
- **Economia de contexto:** cada fase carrega só o recorte do Constitution de que precisa (`validate_constitution.py --digest <fase>`; `--area <pastas>` recorta as seções de componentes e de pastas pela área da feature, e uma regra que a ferramenta já carrega do `CLAUDE.md`/`AGENTS.md` fica nesse arquivo), o card do Jira entra no contexto como resumo (`validate_jira.py <CHAVE> --brief`; uma seção inteira com `--section`), o painel conta as fontes do Constitution relidas depois do digest, workers recebem só os ACs do próprio lote e a seção de convenções dos agentes das tarefas (`agent_conventions.py`), o Verifier recebe um checklist enxuto, os redatores da Entrega compartilham a superfície git computada uma vez, e os hooks do painel só observam Bash/PowerShell/Skill. Os revisores leem o diff inteiro em blocos que cabem numa saída (`diff_blocks.py`), o orquestrador não lê o diff da feature, ninguém relê um trecho já lido, e a re-verificação lê o relatório anterior por um resumo (`validate_state.py --reuse-digest`).
- **Execute e Entrega mais enxutos:** as duas etapas que mais custam trabalham a partir dos arquivos, não da conversa. Os lotes de subagentes são oferecidos a partir de 4 tarefas; o `stats.py context` diz o tamanho da conversa principal e, a partir de 200k tokens, a entrada do Execute e da Entrega oferece um contexto novo (`/compact` ou sessão nova com `resume`); uma chamada do `delivery_prepare.py` prepara a Entrega e entrega a superfície do git aos redatores em arquivo; e o que a sessão gasta depois do fim do fluxo (abrir a PR, revisão, correções) aparece em linha própria, em nenhuma etapa.
- **Decisões assistidas pelo JEV (opcional, por empresa):** com `jev.enabled: true` na empresa, `jev_decide.py` responde em ~100 ms, com confiança calibrada, as decisões de classificação do fluxo em poucas chamadas (escopo; todo o Specify numa chamada `spec` - dimensões implícitas, "discuss necessário?", superfície sensível, "pular o Plan?"; agente, atomicidade e nível de gate de todas as tarefas numa chamada `agent --tasks-file`; UAT), os gates consultam o JEV sozinhos (lint semântico dos critérios, granularidade e camada das tarefas; `--no-jev` desliga), o `lessons.py` ganha `--dedup`/`--for` e o digest ganha `--for`. A skill só segue a resposta acima do limiar (`act`), relê só os itens em dúvida no meio (`hint`) e decide como hoje abaixo (`defer`); as estatísticas conciliam cada resposta com o desfecho (escopo confirmado, agentes aprovados, Plan escrito ou não, agente despachado pelo roteador) e mostram a concordância que calibra os limiares. Nunca é gate: desabilitado ou indisponível, o fluxo é exatamente o mesmo. Detalhes: [skills/jarvis-dev/references/jev.md](../../skills/jarvis-dev/references/jev.md).

## Etapa Validation

Etapa obrigatória entre o Execute e a Entrega (gatilho `validation`; aliases `validação final`, `validacao`, `code review da feature`). Começa com o Verifier em PASS (`validate_state.py` = 0) e faz, antes de a PR existir, a revisão que o desenvolvedor faria ao abri-la:

| Verifier | O que confere |
| -------- | ------------- |
| `business-validator` | Tudo o que o pedido, o card do Jira e a spec pedem foi entregue? Item a item, com evidência `arquivo:linha` da implementação e do teste, e o que foi entregue sem ter sido pedido |
| `feature-code-reviewer` | Code review do diff da feature inteira (`<primeiro>^..HEAD`): bugs, segurança, SOLID/DRY/KISS/YAGNI/GRASP, Constitution, testes e o que a revisão por tarefa não enxerga (duplicação entre tarefas, código morto, sobras de debug) |

Os dois rodam em paralelo, somente leitura, e são sub-agentes novos a cada rodada. O orquestrador corrige **todos** os apontamentos sem listar nem perguntar, com um gate por rodada e um commit por correção (`check_commit.py`); a rodada seguinte revisa o delta das correções. Repete até a rodada ficar limpa, no máximo 5 rodadas; depois disso, escala ao usuário. Se houve correção, o Verifier roda de novo, uma vez, de forma incremental. A única pergunta da etapa é descartar um apontamento Alto. Tudo fica em `Plan/<ID_Task>/final-validation.md`, conferido por `validate_validation.py` (que encadeia o `validate_state.py`). Com a etapa aprovada, os commits são publicados (`push_feature.py`). A etapa não abre a PR nem comenta no GitHub.

## Etapa Testes de aceitação

Entre a Validation e o push, o fluxo **roda o que foi desenvolvido**: sobe o projeto e os projetos de que ele depende, executa os cenários de aceitação da feature contra o sistema em execução, guarda as evidências e publica o resultado no card do Jira. É o último passo antes da PR. A etapa só existe para a empresa que tem um **arquivo de testes**; sem ele, nada muda no fluxo.

| Passo | O que acontece |
| ----- | -------------- |
| Cenários | O `tasks.md` ganha `## Acceptance Scenarios`: uma linha por cenário (`CT-NN`, requisito, tarefa, tipo `api` / `ui` / `manual`, resultado esperado). O gate do Tasks exige a seção quando a etapa se aplica |
| Execução | `run_acceptance.py prepare` → `up` (o projeto e os seus `depends_on`, cada um com o seu `env_file`) → o agente `acceptance-tester` executa os cenários e grava as evidências → `report` → `down` (para só o que a execução subiu) |
| Resultado | `PASS` só quando todo cenário automatizado passou **com arquivo de evidência**. Cenário que falha volta para o mecanismo de correção da Validation, no máximo 3 rodadas |
| Gate | O `push_feature.py` encadeia o `validate_acceptance.py`: os cenários passaram **no commit que vai ser publicado**. Publicar sem eles é só decisão de uma pessoa (`--waive "<motivo>"`), registrada e citada na PR |
| Jira | Um comentário no card, atualizado a cada rodada, com o relatório HTML anexado. O `jarvis-dev` pergunta antes; o `jarvis-sdlc` publica |
| PR | O texto da PR diz o que rodou e os totais, ou por que os testes não rodaram |

As evidências ficam junto da entrega: `<artefatos>/Resume/<ID_Task>/acceptance_vN/` (`plan.json`, `results.json`, `report.html`, `evidence/`, `logs/`).

**Configuração: um arquivo de testes por empresa.** O arquivo de uso leva só o caminho; o arquivo em si tem listas - ambientes, projetos (como cada um sobe, para e avisa que está pronto, e de quais projetos depende), contas, massa de dados e regras:

```json
"companies": [
  { "id": "acme", ...,
    "tests": { "enabled": true, "file": "tests/acme.tests.json" } }
]
```

`python setups/setup.py --enable tests --company acme` cria o arquivo a partir de [setups/tests.example.json](../../setups/tests.example.json) e liga a etapa; `python scripts/jarvis_company.py tests acme --check` valida o arquivo nesta máquina.

- **Segredo nunca entra no arquivo.** Ele leva o *nome* de uma variável (`user_env`, `password_env`, `key_env`); o valor é lido de `JARVIS_TEST_<EMPRESA>_<NOME>` no ambiente (um secret do GitHub no runner). Segredo literal reprova a validação, e o relatório mascara qualquer valor que vaze.
- **`.env.test` dedicado por projeto.** Cada projeto sobe com o `env_file` do seu ambiente; apontar para o `.env` padrão gera um aviso. O Jarvis passa o caminho e nunca lê o conteúdo.
- **Nunca contra produção.** Ambiente marcado como `protected` bloqueia a etapa. Nesta versão os projetos rodam na máquina (`target: local`) e os cenários são escritos para a execução (`suite: generated`).
- **Dados pessoais.** A evidência só é anexada ao card quando `personal_data.env_has_real` é `false` ou `tracker_allows` é `true`; senão vai só o texto do resumo.

Procedimento completo: [acceptance.md](../../skills/jarvis-dev/references/acceptance.md).

## Etapa Entrega (Resume)

Última etapa do `jarvis-dev`, obrigatória (gatilho `delivery`; aliases `entrega`, `pr`, `summary` e `resumo`; `resume`/`retomar` é retomar o trabalho). Começa depois que a etapa Validation é aprovada (`validate_validation.py` = 0), os testes de aceitação passam (para a empresa que os tem) e os commits da feature são publicados - `push_feature.py` faz o `git push` para a branch de mesmo nome no remoto, sem perguntar; nunca com `--force`, e para e pergunta em branch protegida (`main`, `master`, `develop`, `release/*`...) ou quando o push é rejeitado. A etapa abre com **a pergunta de seleção** dos documentos a gerar, em `Resume/<ID_Task>/`: com o pull request ligado (`open_pr.py check` = `ON`), o `pull-request.md` é obrigatório e a pergunta só decide sobre o `decisions.md`; com ele desligado, `Todos`, só o `pull-request.md`, só o `decisions.md` ou `Nenhum`, que encerra o fluxo sem documento (no modo automático, gera os dois). Uma chamada do `delivery_prepare.py` roda o gate de entrada e grava o `delivery-package.md` (caminhos de escrita, intervalo de commits, superfície do git, impacto pelo grafo de código), que os redatores leem - o orquestrador não lê nem cola esse conteúdo. Os documentos são autocontidos - nenhum cita spec, ADRs, relatórios ou IDs do fluxo, que ficam só na máquina de quem rodou; a informação é copiada para o documento:

| Arquivo | Agente | Conteúdo |
| ------- | ------ | -------- |
| `pull-request.md` | `pull-request-writer` | Título em Conventional Commits, What / Why, detalhes de negócio e técnicos, arquivos alterados (conferidos com o `git diff` do intervalo), testes, riscos, rollback e breaking changes. Autocontido: não cita documentos, ferramentas nem IDs do fluxo (spec, Verifier, sensor, validadores), que ficam só na máquina de quem rodou - a regra vai escrita por extenso. Sem as seções "Como revisar" e "Checklist" |
| `decisions.md` | `decisions-writer` (do `decisions_log.py`) | Decisões: em tabela - contexto, pergunta, opções, recomendação e decisão tomada -, as decisões tomadas por falta de informação na história do Jira (inclusive as premissas assumidas) e todas as perguntas feitas durante o fluxo |

O gate `python scripts/validate_resume.py <ID_Task> --docs <pr,decisions | pr | decisions | none>` confere só os documentos selecionados e encadeia o gate da Validation (que encadeia o de conclusão); documento com referência a um artefato do fluxo reprova, e o `decisions.md` precisa trazer todas as perguntas registradas durante o fluxo (`decisions_log.py`, chamado a cada pergunta respondida ou premissa assumida). Com o gate verde, a etapa abre o pull request (`open_pr.py open`: um por branch de destino, a partir do commit publicado, com a conta da empresa) e lê o CI dele: verde marca como pronto para revisão; os links vão para a mensagem de fechamento, o Handoff e o painel. Para gerar de novo (ex.: depois de ajustes na PR): `/jarvis-dev delivery <ID_Task>` - um `pull-request.md` novo atualiza os pull requests abertos. O único push do fluxo é o do fechamento da Validation; o merge é sempre de uma pessoa.

## Pull request e seus guardrails

No fim da Entrega - e do fluxo compacto, depois do push - o próprio fluxo abre o pull request da feature (`open_pr.py open`), autorizado de uma vez por todas como o push. O merge nunca é do fluxo: uma pessoa revisa, aprova e faz o merge.

- **Quando.** Antes da seleção da Entrega, o `open_pr.py check <ID_Task>` responde `ON` quando a empresa não definiu `pr.enabled: false` e o remoto é do GitHub: o `pull-request.md` passa a ser obrigatório e a seleção só pergunta pelo `decisions.md`. `OFF` (pull request desligado, sem remoto, outra forja) mantém as quatro opções e não abre nada.
- **O agente de pull request da empresa.** O `custom_agents.pull_request` aponta para um arquivo cujo frontmatter diz a branch e as branches de destino, e cujo corpo traz as regras do texto. Quando existe, ele vence a configuração:

  ```markdown
  ---
  name: acme-pull-request
  branch: feature/{key}
  targets:
    - base: qa
      labels: [qa]
    - base: hml
      labels: [hml]
      reviewers: [acme/hml-team]
    - base: main
      labels: [prd]
      draft: true
      title: "[PRD] {title}"
  ---
  Regras do texto: o título, as seções, a ordem delas e o idioma que a empresa quer.
  ```

  Um pull request por branch de destino do repositório, cada um com seus labels, reviewers (`org/time` = um time), rascunho (`true` = sempre rascunho, nunca marcado como pronto; `false` = nunca; ausente = rascunho enquanto o CI é lido) e modelo de título (`{title}`, `{key}`, `{base}`). O `pull-request-writer` escreve o texto pelas regras do corpo em vez do modelo do Jarvis, e o gate confere só o que nenhuma empresa sobrepõe: o frontmatter, um título e uma descrição, nada que só existe na máquina do fluxo, o card citado com `Refs`, nunca `Closes`. Arquivo ausente ou inválido para o fluxo (`AGENT_INVALID`) - nunca volta para a configuração em silêncio. Um modelo: [setups/pull-request-agent.example.md](../../setups/pull-request-agent.example.md); para conferir um: `python scripts/jarvis_company.py pr-agent acme`.
- **Nunca a conta errada.** O token é só o da empresa - `pr.token`, o `github.token` da empresa ou `JARVIS_GITHUB_TOKEN_<ID>`; `GITHUB_TOKEN`/`GH_TOKEN` só num runner de CI, e nunca o login do GitHub CLI. Antes de escrever, o dono do remoto precisa estar em `pr.owners` e o login do token precisa ser o `pr.account` (sem conta, o token precisa poder fazer push no repositório): senão `WRONG_ACCOUNT`, e o push e o pull request param, sem nova tentativa com outra conta. O push também prova a conta com que o git entra: num remoto HTTPS ele entra com o token da empresa e nada mais (as credenciais guardadas do git ficam de fora); num remoto SSH a chave precisa ser reconhecida como `pr.account`. Com `pr.account` preenchido e sem como provar (sem token, uma chave que não se identifica), o push para; sem conta e sem token, ele segue com um aviso.
- **Nunca merge, nunca `main`/`master`.** Acima de todo agente e de toda configuração: nada de merge, aprovação ou auto-merge de pull request, e nada de commit, merge ou push em `main`/`master` - nem com a autorização que libera as outras branches protegidas (o `push_feature.py` responde `FORBIDDEN`). As skills trazem um hook (`git_guard.py hook`) que nega esses comandos no Claude Code e no Codex, e o `jarvis-sdlc` falha o card quando `main`/`master` recebe o trabalho dele ou o pull request dele recebe merge durante uma etapa.

## Agentes personalizados por empresa

Além dos agentes do próprio fluxo, cada empresa pode rodar **um agente seu no fim de três etapas** - Execute, Validation e Entrega -, no fluxo completo e no compacto. O caminho do arquivo do agente (`.md`) vai no bloco da empresa do arquivo de configuração (absoluto, relativo à pasta do arquivo ou começando com `~`; `null` = nenhum):

```json
"companies": [
  { "id": "acme", ...,
    "custom_agents": { "execute": "agents/acme-padroes.md", "validation": "~/agents/acme-seguranca.md", "delivery": null } }
]
```

O agente roda uma vez, depois que o gate de saída da etapa fica verde (Execute: depois do PASS do Verifier; Validation: antes do push; Entrega: depois do `validate_resume.py`), como subagente que não altera o código nem faz commit, e grava o relatório em `Plan/<ID_Task>/custom/<etapa>-<agente>_vN.md`. Termina com `PASS`, `WARN` ou `FAIL`: o resultado entra no resumo da etapa, e um `FAIL` entra na pergunta de avanço (corrigir · seguir assim mesmo · ajustar) - não é gate. Arquivo configurado que não existe só gera aviso. Cada execução fica registrada nas estatísticas (`custom_agents` no `statistics.json`, seção "Agentes personalizados" do `statistics.md` e cartão da etapa no painel), com resultado, duração e tokens. Para conferir: `python scripts/jarvis_company.py custom-agent <id> --stage execute`. Detalhes: [delegation.md › Custom agents of the company](../../skills/jarvis-dev/references/delegation.md#custom-agents-of-the-company).

**O que um agente personalizado pode conferir.** É o lugar de uma checagem que pertence a um momento do fluxo e que a empresa quer escrita com as próprias palavras:

| Etapa | Ideias |
| --- | --- |
| Execute (o código está escrito e verificado) | Padrões de código da empresa (nomes, camadas, tratamento de erro) · regras de arquitetura ("o módulo A nunca chama o módulo B") · migrations de banco (reversíveis, sem lock longo) · observabilidade do que é novo (logs, métricas, traces) · comportamento novo atrás de feature flag |
| Validation (a feature inteira, antes do push) | Revisão de segurança (autenticação e autorização das rotas novas, validação de entrada, segredos) · privacidade e LGPD (dado pessoal em campos novos e em logs) · compatibilidade da API para os consumidores · performance (consultas N+1, índice faltando, paginação) · acessibilidade das telas alteradas · licença das dependências novas |
| Entrega (os documentos) | Texto da PR no modelo da empresa (risco, rollback, evidências) · documento de QA com os cenários que o time de QA exige · checklist de deploy (migrations, variáveis, flags) · nota de release rascunhada |

<details>
<summary><b>Exemplo de arquivo de agente personalizado</b> (revisão de segurança na Validation)</summary>

```markdown
---
name: acme-security-review
description: Security review of Acme at the end of the Validation stage.
---

You are the security reviewer of Acme. Judge only what the change touched.

1. Every new or changed route requires an authenticated user and checks the permission of the action.
2. Everything that comes from outside is validated before use; no SQL or command built by concatenating input.
3. No key, token or password in the code, tests, configuration or artifacts.
4. A new field with personal data is named in the spec and is not written to logs.

FAIL when one of the items is broken; WARN for a point of attention; PASS with nothing to report.
```

O fluxo acrescenta o contexto (feature, intervalo de commits, caminhos dos artefatos, onde gravar o relatório) e o contrato da resposta; o arquivo só precisa dizer **o que conferir e como julgar**. Pode ser escrito em português. Exemplo completo: [documents/examples/custom-agent-example.md](../examples/custom-agent-example.md).

</details>

## Guardrails por empresa

Um agente personalizado confere uma etapa. Os **guardrails** são as regras da empresa que valem **no fluxo inteiro** - conformidade, segurança, tratamento de dados, o que nunca fazer. Cada empresa aponta para **um agente de guardrails** (`.md`; mesmas regras de caminho dos agentes personalizados; `null` = nenhum), e ele atua como uma camada sobre todas as etapas do `jarvis-dev` (fluxos completo e compacto) e do `jarvis-sdlc`:

```json
"companies": [
  { "id": "acme", ...,
    "guardrails": "agents/acme-guardrails.md" }
]
```

| Momento | O que acontece |
| --- | --- |
| Início de cada etapa | As regras escritas no arquivo são restrições do trabalho, como a Constitution, e vão no payload dos subagentes que escrevem ou revisam |
| Fim de cada etapa | Com o gate da etapa verde, uma checagem somente leitura compara o que a etapa produziu com as regras e termina com `PASS`, `WARN` ou `FAIL` |

| Resultado | `jarvis-dev` | `jarvis-sdlc` |
| --- | --- | --- |
| `PASS` / `WARN` | Uma linha no resumo da etapa; o fluxo segue | Registrado na etapa; o card segue |
| `FAIL` | Entra na pergunta de avanço (corrigir · seguir assim mesmo · ajustar); o modo automático para e pergunta | No planejamento, o card para em `NEEDS_INPUT` (`guardrail-fail`) com os achados na thread do Slack: resposta começando com "prosseguir" (ou "proceed") aceita o resultado, qualquer outra resposta é a instrução da correção, e a checagem roda de novo. Depois do OK, com `run_decisions: autonomous` (o padrão), os achados vão duas vezes para uma correção e o resultado é aceito como decisão autônoma |
| Arquivo não encontrado | Aviso no resumo, nunca bloqueio | `MISSING` registrado na etapa, nunca bloqueio |

Um `FAIL` nunca é gate, e a checagem nunca altera código nem artefatos: a correção segue o mecanismo da etapa. Quando o mesmo arquivo também é o agente personalizado de uma etapa, ele roda uma vez ali, como guardrail. Cada checagem fica registrada nas estatísticas (`guardrails` no `statistics.json`, seção "Guardrails" do `statistics.md` e cartão da etapa no painel) e, no `jarvis-sdlc`, no resultado do card, no painel central e na mensagem de fim da thread. Para conferir: `python scripts/jarvis_company.py guardrails <id>`. O `jarvis-docs` e o roteador `/jarvis` não usam. Detalhes: [delegation.md › Guardrails of the company](../../skills/jarvis-dev/references/delegation.md#guardrails-of-the-company).

**Agente personalizado ou guardrail?**

| | Agente personalizado | Guardrails |
| --- | --- | --- |
| Quantos | Um por etapa, até três | Um arquivo para a empresa |
| Onde atua | Fim do Execute, da Validation ou da Entrega | Todas as etapas, da Constitution à Entrega, e todas as etapas do `jarvis-sdlc` |
| O que é | Uma checagem com procedimento próprio (uma revisão) | Uma lista de regras que precisam valer sempre |
| Orienta o trabalho? | Não: só confere no fim | Sim: as regras são seguidas enquanto a etapa trabalha e depois conferidas |
| Use para | "Revise a segurança desta feature" | "Nunca grave dado pessoal em log" |

**O que colocar nos guardrails.** Regras curtas, cada uma verificável e dizendo o que a quebra. Elas valem também para os documentos: um plano que decide quebrar uma regra reprova no Plan, antes de existir código.

| Tema | Exemplos de regra |
| --- | --- |
| Dados e privacidade | Dado pessoal nunca vai para log · campo pessoal novo é declarado na spec com a finalidade |
| Segurança | Nenhum segredo em código, testes ou artefatos · toda rota nova tem autenticação e checagem de permissão |
| Multi-tenant | Toda consulta em tabela de tenant filtra pelo tenant da requisição |
| Arquitetura | A camada de domínio não importa a infraestrutura · nenhuma dependência nova sem decisão registrada · um serviço nunca lê o banco de outro serviço |
| Banco de dados | Migrations mantêm a versão anterior funcionando · nenhuma mudança destrutiva sem rollback no plano |
| Qualidade | Nenhum teste pulado ou enfraquecido · valores em dinheiro nunca são ponto flutuante |
| Escopo e processo | A mudança fica nos módulos que o card cita · mudanças no módulo de faturamento nomeiam um revisor no plano |

<details>
<summary><b>Exemplo de arquivo de guardrails</b></summary>

```markdown
---
name: acme-guardrails
description: Rules of Acme that hold in every stage of the flow.
---

- **G1. No personal data in logs.** Name, document number, e-mail and phone are never written to a log.
  Broken by: a log call that receives one of these fields or the whole object that carries them.
- **G2. Every query is scoped by tenant.** Broken by: a query on a tenant table without the tenant filter.
- **G3. No new dependency without a decision.** Broken by: a package in the manifest that the plan does not name.
- **G4. Migrations are backward compatible.** Broken by: dropping or renaming a column in the release that stops using it.

A rule that does not apply to what the stage produced is not a finding.
```

Dicas: numere as regras (os achados citam o número), escreva o que quebra cada uma, mantenha o arquivo curto (ele entra no prompt de todas as etapas) e nunca coloque segredo ou dado pessoal nele. Pode ser escrito em português. Exemplo completo: [documents/examples/guardrails-example.md](../examples/guardrails-example.md).

</details>
