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
