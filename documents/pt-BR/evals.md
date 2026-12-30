# Evals - medindo os prompts do próprio Jarvis

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../../evals/README.md">Formato dos casos</a> · <a href="../evals.md">English</a> · <b>Português</b></p>

Os testes unitários de `scripts/tests/` provam os scripts: os gates, o orquestrador, o painel. Nada provava os
prompts. Uma mudança no `specify.md`, no contrato de etapa do `jarvis-sdlc` ou no agente `feature-code-reviewer` ia
para a versão sem ninguém saber se o fluxo tinha melhorado ou piorado. Um **eval** roda o prompt real contra um
repositório pequeno e fixo, várias vezes, e dá nota ao que saiu.

Os evals fazem parte do desenvolvimento do Jarvis, não das features que ele desenvolve: nenhuma etapa do `jarvis-dev`
ou do `jarvis-sdlc` roda um eval, e eles nunca são instalados. Ficam em [`evals/`](../../evals/README.md) deste
repositório e rodam na máquina de quem mantém o Jarvis.

**Índice**

<!-- toc -->

- [O que é medido](#o-que-é-medido)
- [Avaliadores: código primeiro](#avaliadores-código-primeiro)
- [Dois conjuntos, um ledger](#dois-conjuntos-um-ledger)
- [Quando rodam](#quando-rodam)
- [Ferramentas de LLM](#ferramentas-de-llm)
- [Comparando modelos nos mesmos casos](#comparando-modelos-nos-mesmos-casos)
- [De uma falha real a um caso](#de-uma-falha-real-a-um-caso)
- [Casos de etapa precisam de um estado congelado](#casos-de-etapa-precisam-de-um-estado-congelado)
- [O que foi e o que não foi exercitado](#o-que-foi-e-o-que-não-foi-exercitado)

<!-- /toc -->

## O que é medido

| Suíte | Tipo | O que um caso faz | O que responde |
| ----- | ---- | ----------------- | -------------- |
| `evals/agents/` | agent | Roda um agente sobre um repositório de fixture mais um commit com um defeito plantado - ou sem nenhum | O revisor encontra o que existe? Inventa o que não existe? |
| `evals/stages/` | stage | Roda uma etapa do fluxo sem terminal, a partir de um estado congelado, pelo mesmo caminho de código de um card: mesmo prompt, mesmos scripts de gate, mesmas novas tentativas | A etapa ainda passa no gate na primeira tentativa? Ainda pergunta a uma pessoa o que só uma pessoa decide? |
| `evals/trigger/` | trigger | Envia um pedido e confere qual skill dispara | Uma feature vai para o `jarvis-dev`, um card para o `jarvis-sdlc`, um sistema para o `jarvis-docs` - e uma pergunta geral para nenhuma? |

Um agente que lê os artefatos de uma feature - o `verifier`, os redatores da Entrega, o `jira-history` - os recebe de
uma **semente** (`evals/seeds/<nome>/`): spec, clarify, `tasks.md`, os relatórios de validação e o registro de
perguntas de uma pequena feature já feita na fixture, plantados na pasta de artefatos do sandbox com os hashes dos
commits do sandbox preenchidos. A semente é escrita à mão e conferida pelos scripts de gate reais; ela substitui um
`bake` quando se mede um agente, e não uma etapa inteira.

Os verificadores (`feature-code-reviewer`, `business-validator`) vêm primeiro porque são os juízes do fluxo: toda
feature confia no que eles encontram, e nada os media. Cada caso com defeito plantado tem um par sem o defeito, para
que um revisor que aponta tudo não tire nota boa.

O vocabulário é o de uso geral em evals de agentes: um **caso** é uma tarefa com suas entradas e seus critérios de
sucesso; uma **tentativa** é uma execução; um **avaliador** dá nota a uma tentativa; uma **suíte** agrupa casos. Um
caso passa quando todas as tentativas passam - num fluxo sem ninguém olhando, a consistência importa mais do que a
melhor tentativa.

## Avaliadores: código primeiro

Um avaliador lê **o que foi produzido**, nunca o caminho que o modelo seguiu: a linha de status de um relatório, um
achado num arquivo e faixa de linhas com o seu nível, a contagem de achados inventados, um padrão num documento
gerado, o desfecho de uma etapa, o código de saída de um script de gate. Os scripts de gate do fluxo
(`validate_spec.py`, `validate_tasks.py`, `validate_state.py`...) são os avaliadores de um caso de etapa: eles já
dizem se a etapa fez o trabalho.

Um modelo avalia (`llm`, com rubrica) só o que código não consegue dizer, e a rubrica nomeia a evidência que um PASS
exige.

## Dois conjuntos, um ledger

| Conjunto | Significado | Efeito |
| -------- | ----------- | ------ |
| `capability` | Novo. Pode falhar: é o morro a subir | Reportado; nunca bloqueia |
| `regression` | Passa em todas as tentativas e tem de continuar passando | Segura o gate de versão |

Um caso nasce `capability` e vira `regression` por decisão de uma pessoa, depois de passar em todas as tentativas.

O **ledger** (`.stats/evals/ledger.json`, não versionado) guarda o último resultado de cada caso junto com um hash de
tudo de que o caso depende: o próprio caso, a sua fixture e os arquivos de prompt que ele observa (o seu agente; os
prompts da sua etapa; as descrições das skills). Um resultado só vale enquanto esse hash for o mesmo. Então:

- `python scripts/evals_run.py list` mostra, depois de uma mudança, quais casos ficaram `STALE`;
- `python scripts/evals_run.py run --stale` roda só esses;
- subir a versão não deixa nada desatualizado: as linhas de versão de uma `SKILL.md` ficam fora do hash.

Uma rodada com menos tentativas do que o caso pede (`--trials 1`) é uma rodada de fumaça: uma reprovação é gravada,
um passe não.

## Quando rodam

| Momento | Comando | Chama um modelo |
| ------- | ------- | --------------- |
| Pull request e push na `main` (CI) | `python scripts/evals_run.py check` - a estrutura de cada caso | Não |
| Depois de mudar um prompt | `python scripts/evals_run.py run --stale` (ou `--changed main`) | Sim |
| Antes de uma versão | `python setups/bump_version.py <nova>` chama o gate: recusa a versão enquanto um caso de regressão não tiver um passe válido | Não (lê o ledger) |
| Enquanto melhora um prompt | `python scripts/evals_run.py run --case "<glob>" --trials 1` | Sim |

Nada que chama um modelo roda no CI: uma rodada custa o que a ferramenta custa e usa o login de quem a roda.
`--max-cost-usd` interrompe a rodada quando o custo informado pela ferramenta chega ao teto (saída 2, parcial). O gate
de versão pode ser pulado com um motivo - `python setups/bump_version.py <nova> --skip-evals "<motivo>"` -, que é
impresso e deve ir para o CHANGELOG.

O `run` imprime uma linha por caso (tentativas, taxa de passe, a taxa anterior, custo) e, para uma tentativa
reprovada, o avaliador que reprovou e a pasta onde o sandbox foi mantido, com a saída do modelo em `output.txt`. Leia-a
antes de mudar o prompt: um avaliador que recusa uma resposta correta é o defeito mais comum. Códigos de saída: `0`
todos os casos de regressão selecionados passaram, `1` um reprovou, `2` parcial (uma tentativa não pôde rodar), `3`
uso.

## Ferramentas de LLM

Casos de agente e de etapa rodam pelo `scripts/agent_driver.py`, o mesmo adaptador do `jarvis-sdlc`: `--tool claude`,
`--tool codex` ou `--tool copilot` (padrão: `agents.default` do arquivo de configuração, senão Claude Code). As
ferramentas e os modelos são os do bloco `agents` do arquivo de uso; com Claude Code e sem modelo configurado para um
papel, um caso de agente usa o `model` do frontmatter do próprio agente. O ledger registra qual ferramenta produziu
cada resultado.

A suíte de gatilho é a exceção: é escrita no formato do runner da própria ferramenta, `claude plugin eval`, que o
`evals_run.py` inicia (sempre com `--no-publish`: o relatório fica na máquina) e lê. Com outra ferramenta, a suíte é
reportada como não executada.

## Comparando modelos nos mesmos casos

Os mesmos casos respondem a uma segunda pergunta: **um modelo mais barato faz esse papel tão bem quanto?**

```
python scripts/evals_run.py compare --role feature-code-reviewer --models sonnet,haiku --trials 3 --max-cost-usd 15
```

roda os casos do papel no modelo que ele usa hoje (o de `agents.tools.<ferramenta>.models`, senão, no Claude Code, o do
frontmatter do agente) e em cada modelo informado, e imprime uma linha por modelo: casos, tentativas, taxa de
aprovação, taxa de defeitos plantados encontrados, taxa de casos limpos que continuaram limpos, custo por tentativa e
segundos por tentativa. Abaixo da tabela, uma sugestão por papel:

| Sugestão | Quando |
| -------- | ------ |
| `cheaper: <modelo>` | o modelo passa pelo menos tanto quanto o atual, encontra pelo menos o mesmo, não inventa mais e custa menos |
| `keep` | nenhum candidato é tão bom e mais barato |
| `insufficient` | menos de 2 casos ou de 3 tentativas por modelo: sem conclusão |
| `no-cost` | uma tentativa sem custo informado: o custo não pode ser comparado |

A sugestão nunca é aplicada: quem muda `agents.tools.<ferramenta>.models.<papel>` é a pessoa. O `compare` nunca grava
no ledger (um modelo que não está configurado não diz nada sobre o gate) e guarda o relatório em
`.stats/evals/compare/<carimbo>.json`. `--max-cost-usd` é obrigatório: uma comparação roda cada caso uma vez por modelo
e por tentativa.

Onde está o dinheiro: `python scripts/stats.py models --company <id> [--days <n>]` mostra o gasto por papel e modelo das
features da empresa (`main` = a sessão que conduz o fluxo). Compare primeiro os papéis do topo dessa tabela; um papel
abaixo de 1% do gasto economiza pouco mesmo num modelo dez vezes mais barato.

## De uma falha real a um caso

Os melhores casos vêm do que deu errado de verdade. O fluxo já registra isso, então a captura não custa nada:

1. **Captura, por script.** Quando os commits de uma feature são publicados (`push_feature.py`) e quando um card do
   fluxo sem terminal termina (`DONE` ou `FAILED`), os sinais daquela feature são acrescentados a
   `<artefatos>/<Projeto>/evals/candidates.jsonl`: as lições destiladas do Verifier e da Validation (um critério de
   aceite sem evidência, um mutante sobrevivente, um achado do revisor, uma lacuna de negócio), uma etapa que falhou,
   uma etapa que precisou de mais de uma tentativa para passar no gate, uma revisão do pull request que ainda encontrou
   um problema bloqueante, um comentário de uma pessoa na revisão do pull request aberto pelo fluxo que a Validation
   deixou passar (`human_review`, registrado pelo [`pr_feedback.py`](pr-feedback.md)). Cada candidato nomeia os
   prompts que um caso exercitaria. Nenhum modelo é chamado e nada é
   lido do código.
2. **Os candidatos ficam com a empresa.** São gravados no diretório de artefatos, fora deste repositório, e nunca saem
   dele sozinhos.
3. **Curadoria, por uma pessoa.** `python scripts/evals_run.py candidates --company <id> --root <repositório>` os
   lista.
4. **Escrita, por um agente independente.** `/jarvis evals add <candidato>` despacha o `eval-writer`: ele reduz a falha
   à menor reprodução numa fixture, sem nada do projeto de origem, planta um defeito, escreve o par limpo e os
   avaliadores, e deixa uma proposta em `<artefatos>/<Projeto>/evals/proposals/<id>/`. Nunca escreve neste repositório
   e nunca roda um caso.
5. **Revisão, por uma pessoa**, que move o caso para `evals/` como `capability`.

O agente é separado pelo mesmo motivo que o Verifier é: quem escreveu um prompt é o pior juiz do teste dele. Ele não
faz parte de nenhuma etapa do fluxo - uma feature nunca paga por ele.

## Casos de etapa precisam de um estado congelado

Uma etapa parte do que as etapas anteriores deixaram. `python scripts/evals_run.py bake <fixture> --through <etapa>`
roda o fluxo real na fixture até uma etapa, uma vez, e congela o resultado (o repositório com os commits e os
artefatos) em `evals/fixtures/<fixture>/baked/<etapa>/`; um caso de etapa o nomeia em `baked`. Congelar custa o que
essas etapas custam, e uma etapa que precisa de uma pessoa interrompe o processo.

## O que foi e o que não foi exercitado

- **Exercitado com a ferramenta real (Claude Code), uma tentativa cada:** os cinco casos de agente de `evals/agents/`;
  os cinco passaram, e as saídas foram lidas para confirmar que cada avaliador acertou pelo motivo certo. Uma tentativa
  é uma rodada de fumaça: nenhum deles rodou as três tentativas que um caso `regression` exige, então todos são
  `capability`.
- **Exercitado só com ferramenta falsa, em `scripts/tests/test_evals.py`:** casos de etapa, `bake`, o avaliador `llm`,
  a leitura do resultado da suíte de gatilho, Codex e Copilot como ferramenta.
- **Escrito e não executado:** os cinco casos de gatilho. Seguem o formato documentado do `claude plugin eval`, mas o
  comando respondeu "currently in early access" na instalação em que foram escritos (Claude Code 2.1.232), então nenhum
  caso da suíte rodou; o `evals_run.py` os reporta como não executados, o que não é uma reprovação.
- **Escrito, conferido com respostas perfeitas e não executado contra um modelo:** os oito casos do `verifier`, do
  `pull-request-writer`, do `decisions-writer` e do `jira-history` (`evals/agents/verifier-*`, `pr-writer-*`,
  `decisions-writer-*`, `jira-history-*`). As sementes passam nos scripts de gate reais, e uma resposta perfeita escrita
  à mão passa em todos os avaliadores enquanto uma errada reprova; nenhum modelo produziu resposta para eles ainda. São
  `capability`.
- **Exercitado só com ferramenta falsa:** o `compare`.
- **Não exercitado:** um `bake` real. Ainda não há caso de etapa nem fixture congelada.
