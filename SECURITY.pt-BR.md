# Política de segurança

> **English version:** [SECURITY.md](SECURITY.md)

## Como relatar uma vulnerabilidade

Não abra issue pública. Use o relato privado do GitHub: aba **Security** do repositório, botão **Report a vulnerability**.

Inclua o que for possível:

- a versão do Jarvis IA (`/jarvis version` ou o arquivo `VERSION`);
- o sistema operacional e o harness (Claude Code, GitHub Copilot);
- os passos para reproduzir e o impacto;
- uma sugestão de correção, se tiver.

Nunca cole tokens, chaves ou o conteúdo do seu `jarvis.config.json` no relato.

## Versões cobertas

Só a versão mais recente recebe correção de segurança.

## O que o Jarvis IA guarda na sua máquina

- **Arquivo de configuração de uso** (`jarvis.config.json`): fica fora do repositório e pode conter o token do Jira e a chave do JEV em texto puro (`store_token` / `store_key` em `true`). Com `false`, eles ficam em variáveis de ambiente do seu usuário. Proteja o arquivo como qualquer credencial e revogue o token se ele vazar.
- **Artefatos e estatísticas**: specs, planos, relatórios e o painel ficam no diretório de artefatos, fora do repositório do seu projeto. Podem conter regra de negócio e trechos de código.

## Para onde seus dados vão

- **Jira:** os agentes leem e escrevem no Jira da empresa escolhida, com as credenciais dela.
- **JEV (opcional, desligado por padrão):** ligado, envia texto de spec e de card para a API da TypeSafe.
- **RTK (opcional, desligado por padrão):** roda na sua máquina; nada é enviado para fora.
- **Painel de estatísticas:** servidor local em `127.0.0.1`; não aceita conexão de outra máquina.
