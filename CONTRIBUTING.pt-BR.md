# Como contribuir

<p align="center"><a href="README.pt-BR.md">← README</a> · <a href="CONTRIBUTING.md">English</a> · <b>Português</b></p>

Obrigado pelo interesse no Jarvis IA. Este guia cobre o que você precisa para propor uma mudança.

**Índice**

<!-- toc -->

- [Antes de começar](#antes-de-começar)
- [Ambiente](#ambiente)
- [Verificações antes do pull request](#verificações-antes-do-pull-request)
- [Convenções](#convenções)
- [Agente novo ou alterado](#agente-novo-ou-alterado)
- [Skill nova ou alterada](#skill-nova-ou-alterada)
- [Versão](#versão)

<!-- /toc -->

## Antes de começar

- Para um bug ou uma ideia, abra uma issue descrevendo o cenário, o que você esperava e o que aconteceu.
- Para uma mudança grande (etapa nova do fluxo, agente novo, mudança de formato de artefato), combine na issue antes de escrever o código.
- Falha de segurança não vai em issue pública: veja [SECURITY.pt-BR.md](SECURITY.pt-BR.md).

## Ambiente

- Python 3 (só biblioteca padrão; nenhuma dependência para instalar).
- Git.
- PowerShell 7 (`pwsh`) para o cliente do Jira (`setups/jira/jira.ps1`) e para `setups/jarvis/set-artifacts-dir.ps1`.

Nunca versione o arquivo de configuração de uso (`jarvis.config.json`): ele guarda tokens. O modelo, sem credenciais, é o `setups/jarvis.config.example.json`.

## Verificações antes do pull request

```bash
python setups/bump_version.py --check        # versão igual em VERSION, plugin.json, SKILL.md, READMEs e CHANGELOGs
python setups/gen_agents_doc.py --check      # catálogo de agentes em dia
python setups/gen_docs_toc.py --check        # índices da documentação em dia
python scripts/evals_run.py check            # casos de eval bem formados (não chama modelo)
cd scripts
python -m unittest discover -s tests -p "test_*.py"
```

A suíte leva alguns minutos. O CI roda as mesmas quatro verificações.

Uma mudança em um prompt - uma `SKILL.md`, uma referência de etapa, um agente - não é coberta pela suíte: ali são testados os scripts; os prompts são medidos pelos [evals](documents/pt-BR/evals.md). Depois de uma mudança dessas, `python scripts/evals_run.py list` mostra os casos que ela deixou `STALE`, e `python scripts/evals_run.py run --stale` os roda contra a ferramenta real (custa o que a ferramenta custa; nada disso roda no CI).

## Convenções

- **Commits:** [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`).
- **Idioma:** skills e agentes em inglês; tudo o que é gerado (artefatos e comentários no Jira) segue o idioma da empresa (`language`, inglês por padrão); README e documentação em inglês, com a versão em português (pt-BR, com acentos) em `*.pt-BR.md` na raiz e em `documents/pt-BR/` (atualize as duas versões); scripts (mensagens, ajuda, comentários e docstrings) em inglês. Rótulo novo de artefato entra com o par português/inglês em `scripts/labels/` e nos dois modelos (`*-template.md` e `*-template.pt-BR.md`).
- **Scripts:** só biblioteca padrão do Python. Todo gate novo vem com teste em `scripts/tests/`.
- **Comentários:** explicam o porquê, não o que o código faz. Sem data, sem nome de pessoa, de empresa ou de card.
- **Exemplos:** dados fictícios (`NN-1234`, `meu-servico`, `voce@empresa.com`). Nada de nome de empresa real, caminho pessoal, token ou hostname interno.

## Agente novo ou alterado

1. Crie ou edite `agents/<categoria>/<nome>.md`, com o frontmatter na ordem `name`, `description`, `model`, `color`, `tools`.
2. Na `description`, diga o que o agente faz, quando usar e quando não usar.
3. Rode `python setups/gen_agents_doc.py` para regenerar `documents/agents.md`, `documents/agents-index.md` e o catálogo do roteador.

## Skill nova ou alterada

1. A skill fica em `skills/<nome>/SKILL.md`, com `metadata.version` no frontmatter e a linha `**Version:**` no corpo, iguais ao arquivo `VERSION`.
2. Os instaladores encontram a pasta sozinhos; acrescente a skill à tabela do [README](README.md) (e do [README.pt-BR.md](README.pt-BR.md)).

## Versão

A fonte única é o arquivo `VERSION`. Uma versão nova é recusada enquanto um eval de regressão não tiver um passe válido (`python scripts/evals_run.py gate`); `--skip-evals "<motivo>"` grava mesmo assim, e o motivo vai para o CHANGELOG. Para subir: `python setups/bump_version.py <nova>`, e descreva a mudança na seção aberta no [CHANGELOG](CHANGELOG.md) (o script a abre também no [CHANGELOG.pt-BR.md](CHANGELOG.pt-BR.md)).
