# ELION

Gerenciador pessoal de IA em Python que coordena múltiplos modelos tentando extrair o melhor de cada um — o ELION é o orquestrador modular entre o usuário e os provedores, não um modelo próprio.

## O que já funciona hoje

- **Provedores de IA implementados:** adaptadores para Gemini (`GeminiAIProvider`) e DeepSeek (`DeepSeekAIProvider`), além do `MockAIProvider` para testes, sob uma interface comum (`BaseAIProvider`).
- **Memória conversacional:** histórico persistido em SQLite (`SQLiteConversationStorage`) com sessões isoladas por usuário e turnos serializados por sessão.
- **Memória Global (PostgreSQL / Supabase):** persistência via `psycopg` com versionamento, fontes, isolamento por proprietário (RLS) e governança por autorização explícita — memórias propostas nascem `pending`, sensibilidade `credentials` é rejeitada e a ativação exige autorização `granted` do dono.
- **Ponte HTTP local (FastAPI):** servidor em `127.0.0.1` com pareamento por código e revogação individual por aparelho (`main_pairing.py`), autenticação criptográfica ECDSA P-256 (chave privada no `AndroidKeyStore`), `POST /chat` com idempotência (`request_id`) e timeout de provedor.
- **App Android mínimo (Kotlin / Jetpack Compose):** pareamento, chat autenticado com idempotência e reenvio explícito, temas claro/escuro e mascote com estados derivados do fluxo real (`IDLE`, `SENDING`, `REPLIED`, `ERROR`).
- **Bot do Telegram:** interface em `python-telegram-bot` restrita a conversas privadas e usuários autorizados, com resolução de identidade e consulta condicional de memórias ativas.
- **Testes automatizados em CI:** mais de 1.200 testes Python rodando no GitHub Actions (`python.yml`), além de testes unitários JVM e compilação do APK debug no workflow Android (`android.yml`).

## Arquitetura em resumo

- **Roteamento (`ModelRouter`):** escolhe candidatos por custo, latência, pontuação de capacidades ou estratégia adaptativa, com fallback e `CircuitBreaker` (`RecoveryExecutor`).
- **Controle de contexto e uso:** limites no `ContextAssembly` (até 20 mensagens de histórico, 5 memórias ativas e 2.000 caracteres de memória), contabilização de tokens por requisição, suporte a `budget_limit` por tarefa no roteador e teto `max_tokens=1024` no provedor DeepSeek.
- **Um cérebro, várias bocas:** Telegram e ponte HTTP/Android compartilham o mesmo `ElionAssistant` e `SessionManager` em um único processo (`main_server.py --joint`), com a arquitetura preparada para unificar identidade e sessão do proprietário entre interfaces.

## Estado e limites honestos

- Projeto pessoal em desenvolvimento incremental — não está pronto para uso aberto em produção.
- A ponte HTTP (`main_server.py`) opera hoje fixa com provedor `mock` e restrita a `127.0.0.1` por decisão de segurança.
- A validação operacional e visual do app Android em aparelho físico continua pendente (os testes Android atuais rodam em JVM com dublês).
- A conversa com IA real pelo Telegram, a prova visível da Memória Global na resposta, a validação operacional de RLS da consulta de memórias ativas e a confirmação operacional de identidade conjunta entre aparelho e Telegram real seguem pendentes.
- Provedores OpenAI (GPT) e Anthropic (Claude) ainda estão apenas no planejamento (`docs/roadmap.md`), assim como voz, busca semântica (`pgvector`) e automações externas (n8n).

## Como rodar

### Requisitos

- **Python:** o CI usa Python `3.14` (`.github/workflows/python.yml`). As dependências ficam em `requirements.txt` e `requirements-dev.txt`.
- **Sem `pyproject.toml`:** os comandos a partir da raiz do repositório usam `PYTHONPATH=src`.
- **Opcional — App Android:** JDK 17 e Gradle 8.9 apenas para compilar e testar `android/`.
- **Opcional — Memória Global / testes de integração:** PostgreSQL acessível via `psycopg` (o cliente de produção usa `sslmode="require"`).

### Configuração mínima (variáveis de ambiente)

Apenas os **nomes** das variáveis realmente lidas pelo código (nenhum valor real deve ser commitado; use placeholders óbvios ao testar, como `seu-token-aqui` ou `sua-chave-aqui`):

| Modo / componente | Variável | Para que serve |
|---|---|---|
| Ponte HTTP e pareamento | `ELION_PAIRING_OWNER_ID` | UUID do proprietário usado por `main_server.py` e `main_pairing.py`. Se ausente ou inválido em `main_server.py`, `/health` responde `200` e `/auth/*` e `/chat` falham fechadas com `503`. |
| Telegram | `ELION_TELEGRAM_BOT_TOKEN` | Token do bot lido por `main_telegram.py` e `main_server.py --joint`. |
| Telegram | `ELION_TELEGRAM_ALLOWED_USERS` | IDs numéricos do Telegram autorizados, separados por vírgula. |
| Telegram | `ELION_PROVIDER` | Provedor usado por `main_telegram.py`: `mock`, `deepseek` ou `gemini`. |
| Provedor Gemini | `GEMINI_API_KEY` | Chave de API exigida quando `GeminiAIProvider` é instanciado. |
| Provedor Gemini | `GEMINI_MODEL` | Modelo opcional (padrão no código: `gemini-3.5-flash`). |
| Provedor DeepSeek | `DEEPSEEK_API_KEY` | Chave de API exigida quando `DeepSeekAIProvider` é instanciado. |
| Provedor DeepSeek | `DEEPSEEK_MODEL` | Modelo opcional no provider isolado (padrão no código: `deepseek-v4-pro`); obrigatório em `main_telegram.py` quando `ELION_PROVIDER=deepseek` (por exemplo, `deepseek-flash`). |
| Timeout de provedor | `ELION_PROVIDER_TIMEOUT_SECONDS` | Prazo máximo em segundos por chamada ao provedor (padrão: `30.0`). |
| Teto diário de IA | `ELION_DAILY_CALL_LIMIT` | Teto diário de chamadas aos provedores reais no Telegram (padrão: `50`; `mock` não consome). |
| Teto diário de IA | `ELION_DAILY_TOKEN_LIMIT` | Teto diário de tokens de entrada e saída reportados pelos provedores reais no Telegram (padrão: `100000`). |
| Teto diário de IA | `ELION_USAGE_STATE_PATH` | Arquivo de estado do contador diário (padrão: `data/elion_usage_daily.json`, permissão `0600`). |
| Custo estimado de IA | `ELION_AI_INPUT_PRICE_PER_MILLION` | Preço opcional de entrada por milhão de tokens para o log de uso; usar junto com a variável de saída. Sem preços, o custo fica `null`. |
| Custo estimado de IA | `ELION_AI_OUTPUT_PRICE_PER_MILLION` | Preço opcional de saída por milhão de tokens para o log de uso; usar junto com a variável de entrada. |
| Conversas (SQLite) | `ELION_DATABASE_PATH` | Caminho do banco SQLite de conversas (padrão: `data/elion_memory.db`; aceita `:memory:`). |
| Memória Global (PostgreSQL) | `ELION_MEMORY_DATABASE_URL` | Quando definida, ativa a consulta de memórias ativas via `MemoryRepository` no `shared_runtime`. |
| Identidade (PostgreSQL) | `ELION_BACKEND_DATABASE_URL` | URL de conexão restrita usada por `create_postgres_connection()` para o `IdentityResolver`. |

Outras variáveis presentes apenas em utilitários e testes operacionais: `ELION_OPERATIONAL_TEST_ADMIN_URL` (preparo/limpeza de testes operacionais PostgreSQL), `ELION_A6_SERVER_URL` (`tests/test_bridge_operational_a6.py`) e `ELION_TEST_DATABASE_URL` (`scripts/audit_identity_resolver.py`). `ELION_STORAGE_BACKEND` (`memory` ou `sqlite`) é lida apenas por `create_conversation_storage()` em `src/elion/core/conversation/config.py`, não pelos pontos de entrada `main*.py` atuais.

### Comandos de execução

Todos os comandos abaixo existem na raiz do repositório e foram conferidos nos respectivos pontos de entrada:

```bash
# CLI local no terminal: fixa em mock, sem SQLite
PYTHONPATH=src python main.py

# Ponte HTTP FastAPI em 127.0.0.1:8000 (workers=1): fixa em mock, com SQLite
PYTHONPATH=src python main_server.py

# Ponte HTTP + bot do Telegram no mesmo processo e shared_runtime("mock")
# Exige ELION_TELEGRAM_BOT_TOKEN e ELION_TELEGRAM_ALLOWED_USERS
PYTHONPATH=src python main_server.py --joint

# Administração local de aparelhos pareados (exige ELION_PAIRING_OWNER_ID; issue exige terminal interativo)
PYTHONPATH=src python main_pairing.py issue
PYTHONPATH=src python main_pairing.py list
PYTHONPATH=src python main_pairing.py revoke <device_id>

# Bot do Telegram com SQLite e ELION_PROVIDER (mock, deepseek ou gemini)
# Exige ELION_TELEGRAM_BOT_TOKEN e ELION_TELEGRAM_ALLOWED_USERS
PYTHONPATH=src python main_telegram.py
```

Não há comando pronto na raiz para subir a ponte HTTP com provedor real nem para expor o `ModelRouter` diretamente pela CLI.

### Modos mock e real

- **Ponte HTTP (`main_server.py`, inclusive `--joint`):** fixa em `mock` por decisão de segurança, ouvindo apenas em `127.0.0.1:8000`.
- **CLI (`main.py`):** fixa em `mock`, sem persistência em SQLite.
- **Telegram (`main_telegram.py`):** permite escolher `mock`, `deepseek` ou `gemini` via `ELION_PROVIDER`; os provedores reais exigem a respectiva `*_API_KEY`, e `deepseek` exige `DEEPSEEK_MODEL` explícito. Em provedor real, o teto diário configurável cai para respostas simuladas com aviso claro ao bater o teto ou em erro do provedor, sem gravar o turno simulado no histórico.
- **Sem nenhuma credencial externa:** você consegue rodar a CLI `mock`, a ponte HTTP `mock` (com um UUID local em `ELION_PAIRING_OWNER_ID` para pareamento e chat) e a suíte unitária Python (com os testes que dependem de banco ignorados).
- **Com credenciais reais:** `main_telegram.py` conecta ao Telegram e ao provedor escolhido; definir `ELION_MEMORY_DATABASE_URL` liga a consulta de memórias ativas em PostgreSQL no `shared_runtime`.

## O que roda hoje vs. o que depende de credencial vs. planejado

| Executável agora sem credencial externa | Exige credencial ou serviço externo | Continua planejado |
|---|---|---|
| CLI local em modo `mock` (`main.py`) | Bot do Telegram real (`ELION_TELEGRAM_BOT_TOKEN` e `ELION_TELEGRAM_ALLOWED_USERS`) | Provedores OpenAI (GPT) e Anthropic (Claude) |
| Ponte HTTP FastAPI em `127.0.0.1:8000` em modo `mock` (`main_server.py`) | Conversa com provedor real (`GEMINI_API_KEY` ou `DEEPSEEK_API_KEY`) | Ponte HTTP com provedor real e acesso fora de `127.0.0.1` |
| Pareamento e revogação local de aparelhos (`main_pairing.py` com UUID local) | Memória Global em PostgreSQL/Supabase (`ELION_MEMORY_DATABASE_URL` / `ELION_BACKEND_DATABASE_URL`) | Voz (entrada e saída) |
| Memória conversacional em SQLite (`ELION_DATABASE_PATH`) | Testes operacionais e de integração PostgreSQL (`ELION_OPERATIONAL_TEST_ADMIN_URL` e URLs de laboratório) | Busca semântica (`pgvector`) e embeddings |
| Suíte unitária Python (`python -m pytest`, com testes de banco ignorados) | Validação operacional e visual do app Android em aparelho físico (pendente) | Automações externas (n8n) |
| Testes unitários JVM e compilação debug do app Android (JDK 17 + Gradle/dependências) | Validação operacional de conversa com IA real pelo Telegram e prova visível de memória (pendente) | App/cliente com seleção de provedor real via roteador |

## Como rodar os testes

### Suíte Python

A partir da raiz do repositório, em um ambiente virtual Python (o CI usa Python 3.14):

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

Para rodar um arquivo específico:

```bash
python -m pytest tests/<arquivo>.py -v
```

Sem as variáveis de ambiente dos bancos de laboratório, os testes operacionais e de integração com PostgreSQL são ignorados (`skipped`) e não representam validação operacional.

### Testes unitários Android (JVM)

Requer JDK 17 e acesso/cache das dependências Android/Gradle. A partir de `android/`:

```bash
./gradlew testDebugUnitTest --no-daemon
```

Se `android/gradle/wrapper/gradle-wrapper.jar` não estiver presente localmente, gere o wrapper antes com `gradle wrapper --gradle-version 8.9 --distribution-type bin` (como feito em `.github/workflows/android.yml`).

## Documentação

- [Estado atual do projeto](docs/estado-atual.md) — marcos concluídos, resultados de testes e limitações registradas
- [Documento mestre](docs/documento-mestre.md) — visão geral e fundamentos do ELION
- [Arquitetura técnica](docs/arquitetura.md) — componentes, camadas e decisões estruturais
- [Roadmap](docs/roadmap.md) — direção de evolução incremental
- [Memória Global](docs/memoria-global.md) — especificação técnica da memória persistente
- [Contrato da ponte Android (`elion-v1`)](docs/contrato-ponte-android.md) — protocolo de pareamento, autenticação e chat
- [Plano de evolução técnica](docs/plano-evolucao-tecnica.md) — planejamento técnico das frentes
- [Auditoria do Identity Resolver](docs/auditoria-identity-resolver.md) — relatório de auditoria de segurança do resolvedor de identidade
