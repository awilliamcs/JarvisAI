# Ponte do Slack do jarvis-sdlc

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../../documents/pt-BR/sdlc.md">Como o jarvis-sdlc funciona</a> · <a href="../../documents/pt-BR/sdlc-setup.md">Guia de configuração</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <a href="README.md">English</a> · <b>Português</b></p>

**Onde se encaixa.** Um dos dois lugares onde as pessoas planejam um card (o outro são os comentários do card): a ponte transforma menções ao bot em `plan`, `answer` e `approve`, e aceita o OK só dos usuários do Slack listados como aprovadores. **Na Wiki** (em inglês): os eventos do Slack e os endpoints da ponte em [APIs and integrations](https://github.com/awilliamcs/JarvisAI/wiki/APIs-and-integrations); quem é autenticado e como em [Security](https://github.com/awilliamcs/JarvisAI/wiki/Security).

**Opcional.** O Slack é um dos lugares em que as pessoas planejam um card; a empresa sem ele responde nos comentários
do card, lidos pelo intake ([sdlc.md](../../documents/pt-BR/sdlc.md#onde-um-card-começa-e-onde-as-pessoas-respondem)).
Com a ponte o card segue no momento em que alguém responde na thread, ao preço de um serviço que o Slack precisa
conseguir chamar (um endereço HTTPS, ou um túnel até a máquina).

Com ela, o planejamento de um card acontece numa thread do Slack, com pessoas. O `bridge.py` é o pequeno serviço que escuta
essa thread e pede ao workflow `jarvis-sdlc` para rodar. Usa só a biblioteca padrão do Python, não roda LLM e não
guarda credencial do Jira.

| No Slack (sempre mencionando o bot) | O que a ponte faz |
| --- | --- |
| `@jarvis plan ABC-123` | inicia o planejamento; a thread dessa mensagem passa a ser a thread do card |
| `@jarvis <texto>` na thread do card | envia o texto como resposta à pergunta que o planejamento fez |
| `@jarvis ok` na thread do card | aprovação, **só de um usuário listado em `approvers`**; inicia o desenvolvimento |
| `@jarvis help` | mostra os comandos |

Mensagens que não mencionam o bot são ignoradas: as pessoas podem discutir livremente na thread. As perguntas, o
aviso de "aguardando aprovação" e a mensagem de início e de fim de cada execução são publicados na thread pelo
workflow (`scripts/slack_notify.py`).

**Índice**

<!-- toc -->

- [Quem é autenticado, e como](#quem-é-autenticado-e-como)
- [App do Slack](#app-do-slack)
- [Token do GitHub](#token-do-github)
- [Executando](#executando)
- [Limites conhecidos](#limites-conhecidos)

<!-- /toc -->

## Quem é autenticado, e como

1. Toda requisição é conferida com a assinatura do Slack (`SLACK_SIGNING_SECRET`) e precisa ter menos de cinco minutos.
2. Só o `channel` configurado é ouvido.
3. Um OK só vale quando o **id de usuário** do Slack do autor está em `approvers`. O nome escrito ali é o que vai
   para o fluxo, e precisa estar também em `sdlc.approvers` da configuração do Jarvis - o fluxo confere de novo.
4. O OK é encaminhado com o permalink da mensagem; essa é a referência gravada nos checkpoints
   (`sdlc (OK by <nome>, <link>)`).

Uma ponte atende uma empresa: o canal dela, o repositório dela, os tokens dela. Para outra empresa rode outro processo
com o seu próprio arquivo de configuração e os seus próprios segredos.

## App do Slack

1. Crie um app em api.slack.com/apps (from scratch) no workspace da empresa.
2. **OAuth & Permissions** - escopos do bot: `app_mentions:read`, `chat:write`. Instale o app e copie o token do bot (`xoxb-...`).
   O mesmo token pode ser o segredo `JARVIS_SLACK_TOKEN` do workflow.
3. **Basic Information** - copie o signing secret.
4. **Event Subscriptions** - habilite, defina a request URL como `https://<seu host>/slack/events` (a ponte já precisa
   estar rodando: o Slack verifica a URL) e assine o evento de bot `app_mention`.
5. Convide o bot para o canal (`/invite @jarvis`).

## Token do GitHub

O `GITHUB_DISPATCH_TOKEN` precisa conseguir criar um `repository_dispatch` no repositório onde o workflow está
instalado: um token fine-grained com **Contents: read and write** só nesse repositório (ou um token de instalação de
GitHub App). Use uma conta de serviço da empresa, não uma pessoal.

## Executando

```
cp config.example.json bridge.json      # empresa, repositório, id do canal, aprovadores
export SLACK_SIGNING_SECRET=...  SLACK_BOT_TOKEN=xoxb-...  GITHUB_DISPATCH_TOKEN=...
python3 bridge.py --config bridge.json --check
python3 bridge.py --config bridge.json --host 127.0.0.1 --port 8790
```

O serviço fala HTTP puro: publique-o atrás de um proxy reverso com TLS (pode ser o mesmo do painel central) que
encaminhe o `POST /slack/events`. O `GET /healthz` responde `ok`. O mapa thread → card fica em `bridge-state.json`,
ao lado da configuração (`--state` para mudar); mantenha esse arquivo num disco persistente.

## Limites conhecidos

- Uma resposta só é aceita pelo fluxo enquanto o card está esperando por uma. Uma mensagem enviada enquanto o card
  está em `AWAITING_APPROVAL` termina aquela execução do workflow com erro de uso e não muda nada; para pedir mudanças
  depois do planejamento, rode `plan --from <etapa>` à mão (workflow_dispatch).
- A ponte não conhece o estado do card; o painel central e a thread conhecem.
- O Socket Mode não é suportado (precisa de um cliente WebSocket, fora da biblioteca padrão).
