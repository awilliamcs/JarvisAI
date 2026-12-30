# Painel central

<p align="center"><a href="../../README.pt-BR.md">← README</a> · <a href="../../documents/pt-BR/sdlc.md">Como o jarvis-sdlc funciona</a> · <a href="../../documents/pt-BR/sdlc-setup.md">Guia de configuração</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <a href="README.md">English</a> · <b>Português</b></p>

**Onde se encaixa.** Uma página com todos os cards do `jarvis-sdlc` e a etapa de cada um, alimentada pelo que as execuções enviam; `dashboard.public_url` é o endereço dos links quando a página é acessada por um túnel. **Na Wiki** (em inglês): os endpoints e o contrato OpenAPI em [APIs and integrations](https://github.com/awilliamcs/JarvisAI/wiki/APIs-and-integrations); os tokens, o login e o bloqueio de um endereço que tenta adivinhar em [Security](https://github.com/awilliamcs/JarvisAI/wiki/Security).

Opcional. Sem ele nada muda: cada máquina mantém o seu painel local (`stats_dashboard.py`, só em 127.0.0.1).
Com ele, as execuções **enviam** os seus snapshots para um único endereço, e os cards executados por runners de vida
curta continuam visíveis.

| Página | O que mostra |
| --- | --- |
| `/` | os cards do jarvis-sdlc: status, etapa, a pergunta aguardando resposta, aprovação, etapas, últimos eventos |
| `/flow` | a página de fluxo do painel local (tempo, tokens, custo, etapas), alimentada pelo que as execuções enviaram |

É um arquivo mais duas páginas (`scripts/sdlc_dashboard.py`, `sdlc_dashboard.html`, `stats_dashboard.html`), só com a
biblioteca padrão, e guarda arquivos JSON num diretório.

**Índice**

<!-- toc -->

- [1. Rodar o servidor](#1-rodar-o-servidor)
- [2. Apontar as execuções para ele](#2-apontar-as-execuções-para-ele)
- [O que vai para o servidor](#o-que-vai-para-o-servidor)

<!-- /toc -->

## 1. Rodar o servidor

```
export JARVIS_DASHBOARD_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
export JARVIS_DASHBOARD_READ_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"   # opcional
python3 scripts/sdlc_dashboard.py --data /var/lib/jarvis-dashboard --host 127.0.0.1 --port 8780
```

ou com o container:

```
docker build -f setups/dashboard/Dockerfile -t jarvis-dashboard .
docker run -d --name jarvis-dashboard -p 127.0.0.1:8780:8780 -v jarvis-dashboard:/data \
  -e JARVIS_DASHBOARD_TOKEN -e JARVIS_DASHBOARD_READ_TOKEN jarvis-dashboard
```

No contêiner todo visitante chega com o endereço da rede do Docker; atrás do proxy, acrescente
`-e JARVIS_DASHBOARD_TRUST_PROXY=1` ao comando acima.

- O servidor **não sobe sem um token** (16 caracteres ou mais).
- O `JARVIS_DASHBOARD_TOKEN` envia e lê; o `JARVIS_DASHBOARD_READ_TOKEN`, quando definido, só lê - é esse que se
  entrega às pessoas. O navegador faz o login uma vez na página.
- Ele fala HTTP puro. Fora de uma única máquina, coloque-o atrás de um proxy reverso com TLS que encaminhe tudo para
  a porta e defina `X-Forwarded-Proto: https` (o cookie de sessão passa a ser marcado como `Secure`). O `/events` é um
  stream de server-sent events: desabilite o buffer de resposta para ele.
- Um token errado custa tempo, e um endereço que apresenta 10 tokens errados em 15 minutos é recusado (`429`) por 15
  minutos, seja o que for que apresente. O bloqueio só conta um endereço que seja de um único visitante. Chamadas da
  própria máquina e de uma rede privada (10.x, 172.16-31.x, 192.168.x) nunca são bloqueadas por si: atrás de um proxy
  reverso, de um túnel ou da rede de um contêiner todo visitante chega com um desses, então ali o bloqueio fica
  desligado até o servidor subir com `--trust-proxy` (ou `JARVIS_DASHBOARD_TRUST_PROXY=1`), que conta o último endereço
  do `X-Forwarded-For`, o que o proxy escreveu. Use só atrás de um proxy - um cliente que alcança a porta direto poderia
  escrever esse cabeçalho. Pessoas que dividem um endereço público (um escritório com uma única saída) são bloqueadas
  juntas.
- Quando ele pode ser alcançado de fora da máquina e não há token de leitura, ou escuta fora da máquina sem
  `--trust-proxy` (o bloqueio fica então desligado para quem chega por um proxy), o servidor avisa ao subir.
- Fluxos sem atualização há `--keep-days` (padrão 30) são removidos; os cards são mantidos. Faça backup do diretório
  de dados se o histórico importa.

## 2. Apontar as execuções para ele

No arquivo de configuração do Jarvis (nível raiz):

```json
"dashboard": { "url": "https://jarvis.example.com", "token": null }
```

**Na máquina que roda os cards, aberto por um túnel.** As execuções enviam para um endereço e as pessoas abrem
outro: informe os dois, e os links das mensagens (do Slack, e os avisos no card) usam o público.

```json
"dashboard": { "url": "http://127.0.0.1:8780", "public_url": "https://<endereço do túnel>", "token": null }
```

```
ngrok http 8780        # ou qualquer túnel / proxy reverso com TLS; um domínio fixo mantém os links válidos
```

A `public_url` (ou `JARVIS_DASHBOARD_PUBLIC_URL`) nunca é usada para enviar. Quem tem o endereço ainda precisa do token
de leitura para ver alguma coisa; com um túnel, defina `JARVIS_DASHBOARD_READ_TOKEN`, entregue esse às pessoas e suba
o servidor com `--trust-proxy`. Uma empresa que não abre porta deixa a `public_url` vazia: o painel funciona só na
máquina, e nada aqui muda para ela.

Entregue o token a cada lugar que roda o Jarvis, como a variável de ambiente `JARVIS_DASHBOARD_TOKEN` (no GitHub
Actions: o segredo `JARVIS_DASHBOARD_TOKEN`, já lido pelos workflows). O `dashboard.token` no arquivo também
funciona, mas um segredo fica melhor fora de arquivos. Confira com:

```
python3 scripts/dashboard_client.py check
```

A partir daí:

- o `sdlc_run.py` envia o card a cada início de etapa, fim de etapa, parada e aprovação;
- o processo do painel local continua rodando e encaminha cada fluxo que muda; o link que as skills imprimem
  (`stats.py url`) é o central (`/flow?sid=...`);
- no fim de uma execução, `stats_dashboard.py --push-once --task <CHAVE>` envia as estatísticas finais.

O envio nunca segura uma execução: timeout de quatro segundos, erros ignorados, e o orquestrador para de tentar
depois de duas recusas seguidas. Remova o `dashboard.url` e tudo volta a ser local.

## O que vai para o servidor

O `result.json` do card, as últimas 200 linhas do `events.jsonl` dele e as estatísticas consolidadas do fluxo (os
mesmos dados que a página local mostra, incluindo os caminhos locais dos artefatos). Nenhum código-fonte, nenhum
arquivo de artefato, nenhuma credencial. Os links para arquivos de artefato da página de fluxo só funcionam no painel
local.

Um servidor pode receber várias empresas (cada snapshot carrega o id da empresa e a página de cards filtra por ele),
mas quem tem um token vê todas. Empresas que não podem se ver precisam de um servidor cada.
