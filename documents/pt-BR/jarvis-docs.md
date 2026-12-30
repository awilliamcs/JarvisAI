# jarvis-docs - documentação de um sistema inteiro

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="confluence-api.md">API do Confluence</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <a href="../jarvis-docs.md">English</a> · <b>Português</b></p>

Documentação de um sistema inteiro, independente de como ele é desenvolvido: **As-Is** (o que existe, por engenharia reversa do código com evidência `caminho:linha` - a base de contexto antes de uma migração, por exemplo monolito → microsserviços), **To-Be** (arquitetura alvo, domínio, decisões, contratos, plano de migração, uma especificação e um runbook por serviço, rastreabilidade As-Is → To-Be), **sync** (atualiza só o que o código alterado afeta, depois do `jarvis-dev` ou de qualquer desenvolvimento) e **publish**. Empresa → Escopo → Tasks (uma task por documento, acompanhada no painel) → Geração (agentes especialistas por pacote, diagramas em PNG) → Verificação (gate + verificador independente) → Aprovação → Publicação, onde **sempre pergunta**: Local (o diretório de documentação do arquivo de configuração) ou Confluence (e então o caminho base do tópico e das subpáginas). Documentos fora do repositório, versionados por execução, no idioma configurado (inglês por padrão); a publicação é só um repositório para eles

**Um exemplo real.** A [Wiki deste repositório](https://github.com/awilliamcs/JarvisAI/wiki) é a documentação As-Is do próprio Jarvis IA, gerada pelo `jarvis-docs` (pacotes D1 a D12) e depois reescrita para leitores de negócio (em inglês).

**Conteúdo**

<!-- toc -->

- [Linhas de prompt](#linhas-de-prompt)
- [Diretório da documentação](#diretório-da-documentação)

<!-- /toc -->

<p align="center">
  <img src="../assets/docs-flow.pt-BR.png" alt="jarvis-docs: modos e etapas de uma execução" width="880">
  <br><sub><em>jarvis-docs: modos e etapas de uma execução</em></sub>
</p>

## Linhas de prompt

| O que você quer | Linha de prompt |
| --------------- | --------------- |
| Documentar o que existe (todos os pacotes As-Is) | `/jarvis-docs as-is` |
| Só alguns pacotes | `/jarvis-docs as-is D4,D7` (regras de negócio e dados) |
| Regras de negócio explicadas para quem não é técnico | `/jarvis-docs as-is D12` (reaproveita o D4 existente) |
| Arquitetura alvo e plano de migração | `/jarvis-docs to-be` |
| Especificação e runbook de um serviço | `/jarvis-docs to-be service pedidos` |
| Atualizar depois de uma feature ou de qualquer desenvolvimento | `/jarvis-docs sync as-is` (`--range <primeiro>^..HEAD` para os commits de uma feature) |
| Publicar os documentos aprovados (Local ou Confluence - perguntado) | `/jarvis-docs publish as-is` |
| Versões, aprovação, defasagem e rastreabilidade | `/jarvis-docs status to-be` |

Os 82 documentos de uma lista típica de monolito → microsserviços (40 As-Is, 42 To-Be) ficam agrupados em **22 pacotes**: As-Is D1-D12 (arquitetura, código, domínio, regras de negócio, catálogo funcional, fluxos e estados, dados, APIs e integrações, segurança, não funcionais, qualidade e o guia de regras de negócio - cada regra explicada em linguagem simples para quem não é técnico) e To-Be T1-T8 (arquitetura alvo, domínio alvo, decisões, contratos e eventos, plano de migração, qualidade, operação, rastreabilidade) mais S1-S2 por serviço (especificação, runbook). O catálogo é o `scripts/docs_catalog.json`; detalhes em [skills/jarvis-docs/SKILL.md](../../skills/jarvis-docs/SKILL.md).

## Diretório da documentação

O `jarvis-docs` também não grava nada dentro do repositório: os documentos ficam no diretório de documentação - `docs.dir` no arquivo de configuração (passo [2/3] do `setup.py`, `--docs-dir`; `JARVIS_DOCS_DIR` tem precedência), por padrão `<pasta do arquivo de configuração>/docs`.

```
<docs.dir>/
└── [<Empresa>/]<Projeto>/
    ├── as-is/
    └── to-be/
```

| Caminho | O que fica ali |
| --- | --- |
| `as-is/` | architecture\_v1.md, codebase\_v1.md, ... (um arquivo por pacote, \_vN por execução), assets/ (PNG, openapi.yaml), runs.json, .sources.json (hash de cada arquivo citado: defasagem e sync), publish.json, published/ (Local) |
| `to-be/` | target-architecture\_vN.md, ..., traceability\_vN.md, services/&lt;serviço&gt;/ (service-spec\_vN.md, runbook\_vN.md) |

A publicação é um repositório para os documentos, nunca parte deles: **Local** grava `published/` (últimas versões aprovadas sem o sufixo + `index.md`); **Confluence** cria uma página de tópico sob o caminho base que você informar (URL de página, chave do espaço ou `ESPAÇO/Título/Sub`) com uma subpágina por pacote e os diagramas como anexos, de forma idempotente (republicar atualiza as mesmas páginas), pelo MCP da Atlassian da sua ferramenta quando ele alcança o site **da empresa escolhida**, ou com o e-mail e o token Atlassian dessa empresa caso contrário. Cópia extra opcional no repositório documentado, nunca commitada: `docs.repo_copy.enabled: true` (`path`, padrão `docs`; `setup.py --docs-repo-copy on`). Referência da API do Confluence: [documents/pt-BR/confluence-api.md](confluence-api.md).
