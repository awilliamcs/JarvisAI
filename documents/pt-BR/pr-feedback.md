# Feedback da revisão - o que as pessoas dizem dos pull requests do fluxo

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../pr-feedback.md">English</a> · <b>Português</b></p>

O fluxo aprende com os próprios juízes: o Verifier e a Validation deixam lições (`lessons.py`) e candidatos de eval
(`evals_run.py capture`). O que uma **pessoa** escreve na revisão do pull request aberto pelo fluxo se perdia: o
defeito que a Validation deixou passar, a convenção do time que ninguém escreveu, a regra que a história nunca citou.
O feedback da revisão traz isso de volta, depois do fato e fora do fluxo. Nenhuma etapa de uma feature espera por ele.

**Conteúdo**

<!-- toc -->

- [O ciclo](#o-ciclo)
- [O que é lido e o que fica de fora](#o-que-é-lido-e-o-que-fica-de-fora)
- [Categorias](#categorias)
- [As diretrizes da memória do projeto](#as-diretrizes-da-memória-do-projeto)
- [jarvis-dev: sob demanda](#jarvis-dev-sob-demanda)
- [jarvis-sdlc: a varredura agendada](#jarvis-sdlc-a-varredura-agendada)
- [Comandos](#comandos)
- [O que foi e o que não foi exercitado](#o-que-foi-e-o-que-não-foi-exercitado)

<!-- /toc -->

## O ciclo

| Passo | Quem | O quê |
| ----- | ---- | ----- |
| Coletar | `pr_feedback.py collect <ID_Task>` | Lê `Plan/<ID_Task>/pull-requests.json` (gravado quando o fluxo abriu o pull request) e busca, de cada pull request, o estado, os comentários de linha, as revisões com texto, os comentários gerais e os commits enviados depois de ele ser aberto. Grava `Plan/<ID_Task>/pr-feedback.json` |
| Classificar | `pr-feedback-analyst` (haiku) | Uma categoria por comentário novo e, para o que o fluxo deveria ter pego, uma regra geral. Grava `pr-feedback-analysis.json` |
| Registrar | `pr_feedback.py record` | Um defeito, uma lacuna da spec ou uma convenção vira lição com o sinal `human_review` e o link do comentário como fonte; os candidatos de eval da feature são capturados de novo; uma convenção com linha de diretriz vira sugestão |
| Decidir | uma pessoa | Se uma sugestão entra no `guidelines.md` da memória do projeto |

A lição segue a mesma vida de qualquer outra: nasce `candidate` e vira `confirmed` quando a mesma regra aparece numa
segunda feature; só as confirmadas chegam ao Specify, ao Plan e ao Tasks das próximas features.

## O que é lido e o que fica de fora

- **Só pessoas.** Bots (conta `Bot`, ou login terminado em `[bot]`) ficam de fora, e também tudo o que o próprio Jarvis
  publicou: os comentários dele levam um marcador oculto (`<!-- jarvis:comment -->`), e os comentários de revisão de
  antes do marcador são reconhecidos pelo cabeçalho.
- **Sem autor.** O login de quem revisou nunca é guardado.
- **Sem segredo.** Tokens, chaves e senhas num comentário são mascarados antes de qualquer gravação, e o comentário é
  cortado em 2.000 caracteres.
- **O token da própria empresa.** O token do GitHub é o da empresa (`pr.token`, ou `JARVIS_GITHUB_TOKEN_<ID>`; o
  `GITHUB_TOKEN` do runner só num runner de CI), e o repositório precisa pertencer a um dos donos da empresa. Sem esse
  token a coleta termina com `result=OFF` - nunca usa outro.
- **De novo e de novo.** Uma coleta sobrescreve o arquivo; um comentário já classificado mantém a classificação. Um pull
  request mesclado ou fechado não é coletado de novo.

Só GitHub, como a abertura do pull request.

## Categorias

| Categoria | O que é | Vira |
| --------- | ------- | ---- |
| `defect` | Algo errado no código entregue que a revisão da feature deveria ter achado | lição + candidato de eval |
| `spec` | O código faz o que a spec dizia, mas a spec estava errada ou incompleta | lição |
| `convention` | Uma regra do time sobre como se escreve código aqui | lição + sugestão de diretriz |
| `question`, `nit`, `praise`, `out_of_scope` | Uma pergunta, uma questão de gosto, uma aprovação, um pedido de outra coisa | só marcado como lido |

Na dúvida, o analista escolhe `question`: uma lição errada custa mais do que uma que falta, porque chega a todas as
próximas features.

## As diretrizes da memória do projeto

Uma convenção que um revisor precisou apontar é uma que a memória do projeto (`.claude/memory/guidelines.md`) ainda não
tem. O analista escreve a linha como o time a escreveria; o `pr_feedback.py` a guarda como sugestão
(`<artefatos>/<Projeto>/guideline-suggestions.jsonl`, `G-001`, `G-002`...) com a fonte. A sugestão só é aplicada depois
do sim de uma pessoa, pelo `project-memory-keeper` - nunca pelo analista, nunca pelo fluxo sem terminal.

## jarvis-dev: sob demanda

`/jarvis feedback <ID_Task>` roda o ciclo de uma feature: coleta, classifica (só quando há comentários novos), mostra o
resumo, depois mostra as sugestões de diretriz pendentes e pergunta uma vez quais entram na memória. As escolhidas são
gravadas pelo `project-memory-keeper`; as recusadas são fechadas como `dismissed`; as sem decisão continuam pendentes.

`/jarvis feedback` sem `ID_Task` lista as features com algo a coletar ou classificar. O início de uma feature nova faz
a mesma verificação (só arquivos locais, nenhuma requisição) e, quando há algo, acrescenta uma linha ao anúncio da
Constitution - um aviso, nunca uma pergunta.

## jarvis-sdlc: a varredura agendada

Cada execução do intake (`sdlc_run.py intake`) também roda o ciclo nos projetos das suas regras, depois dos cards:

- coleta os pull requests ainda não mesclados nem fechados;
- classifica os comentários novos com o `pr-feedback-analyst` no **modelo mais barato** da ferramenta:
  `agents.tools.<provedor>.models["pr-feedback"]` quando definido, senão `haiku` no Claude Code, senão o modelo da
  própria ferramenta; com as mesmas credenciais das etapas (assinaturas por prioridade, depois chaves de API);
- as sugestões de diretriz ficam pendentes para uma pessoa (`/jarvis feedback`).

`sdlc.intake.feedback: false` desliga. Uma falha aqui (a forja não respondeu, o analista não terminou) é impressa e
tentada de novo na próxima execução: nunca para um card. Um limite de uso atingido encerra a execução como `LIMIT`,
como uma etapa faria. A última linha do intake ganha `feedback=<n>`, as features cujos comentários novos foram
classificados.

## Comandos

Todos recebem `--company <id> --root <repositório>`.

| Comando | O que faz |
| ------- | --------- |
| `pr_feedback.py collect <ID_Task>` | Busca os comentários. `result=COLLECTED prs= comments= new= rework_commits= final=`, `OFF` (sem token da empresa), `NONE` (nenhum pull request registrado) |
| `pr_feedback.py pending [--json]` | As features com algo a coletar ou classificar. Só arquivos locais |
| `pr_feedback.py brief <ID_Task> [--json]` | Os comentários ainda não classificados |
| `pr_feedback.py record <ID_Task> --file <análise>` | Aplica uma classificação; recusa id desconhecido, categoria desconhecida ou categoria de aprendizado sem a regra |
| `pr_feedback.py suggestions [--all] [--json]` | As sugestões de diretriz |
| `pr_feedback.py suggestion <id> --status applied\|dismissed` | Fecha uma depois que a pessoa decidiu |

O painel da feature mostra, junto do pull request, os comentários das pessoas, quantos viraram lição e os commits
enviados depois de ele ser aberto (o `stats.py` lê o `pr-feedback.json`).

## O que foi e o que não foi exercitado

- **Exercitado com GitHub falso e analista falso** (`scripts/tests/test_pr_feedback.py`,
  `scripts/tests/test_sdlc_intake.py`): a coleta, os filtros, o mascaramento, a paginação, a regra do token da
  empresa, o registro, as sugestões, a varredura e a escolha do modelo mais barato.
- **Não exercitado:** uma coleta contra um pull request real, e o `pr-feedback-analyst` com um modelo real.
