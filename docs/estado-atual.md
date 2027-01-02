# Estado Atual do ELION

**Versão:** 0.15
**Atualização em 02/01/2027**

**Atualização de 02/01/2027 (PR #82 e PR #83 — permissão do SQLite e teto diário de IA real no Telegram).** Na noite de 01/01/2027, o **PR #82** (merge `b1eba37`) aplicou permissão `0o600` no arquivo SQLite de conversas e registrou o piloto do DeepSeek como executor pelo Command Code com auditoria do Neon; a suíte naquele momento ficou em **1.298 aprovados, 36 ignorados e 0 falhas**. Em 02/01/2027, o **PR #83** (commits `9e74cc0` e `c011f77`, merge `45af2fd`) entregou o teto diário de IA real no Telegram para qualquer provedor real (`deepseek`, `gemini`): padrão de **50 chamadas e 100.000 tokens**, configurável por ambiente; contador JSON local `0600` que sobrevive a reinício; fallback mock com aviso claro recebendo **só a mensagem atual** do usuário (sem histórico, sem memórias e sem rodapé); log `elion.usage` apenas com provedor, modelo, tokens, custo estimado e erro; custo `null` sem preços configurados por ambiente; e `DEEPSEEK_MODEL` explícito obrigatório no Telegram com `deepseek`, sem mudar o padrão `deepseek-v4-pro` do provider isolado. A auditoria do Neon reprovou a primeira versão do PR #83 por vazamento de contexto ao fallback; as correções foram aplicadas e a reauditoria aprovou. Suíte na `main` após o merge: **1.364 aprovados, 36 ignorados e 0 falhas**; a branch `feat/telegram-daily-usage-guard` foi apagada local e remotamente. **Nenhum serviço real foi chamado: a conversa com IA real NÃO está validada.** A trava de código está pronta; faltam a ligação operacional, com decisão separada do Lucas, sobre saldo/chave do DeepSeek e casa contínua do bot. Demais pendências: prova visível de memória, criptografar o backup, limpeza de roles/identidade/memória de teste, RLS operacional da A1, validação em aparelho físico e bloco C de voz.

**Atualização de 01/01/2027 (Supabase remoto 9/9 migrations aplicadas).** Por ordem do Lucas, as migrations **#8** (`20261229120000_enforce_memory_invariants`) e **#9** (`20261230120000_bind_memory_authorization_version`) foram **aplicadas no Supabase remoto**, após checklist somente leitura e backup `pg_dump` novo (`424K`, `703` entradas TOC). Verificação pós-aplicação confirmou: **9 migrations registradas**, colunas `target_version_id` e `revocation_confirmation_reference` presentes, triggers `trg_memories_enforce_invariants` e `protect_granted_memory_version` ativos, contagens iguais às de antes (**1 memória, 1 versão, 0 autorizações, 2 usuários**), **RLS forçado nas 7 tabelas** e `pgvector` ausente. Permanecem pendentes: baixar/criptografar o backup, limpeza de roles/identidade/memória de teste, IA real com aprovação separada, prova visível de memória em uso real, validação em aparelho físico e bloco C de voz.

**Histórico de 01/01/2027 (antes da aplicação remota — Fatia 1, PR #77, Fatia 2 / PR #78 e PR #79).** A experiência de memória avançou na `main` (commit de referência `8fa61d0`) em quatro merges: **PR #76** (`ad78e51`, Fatia 1 — motor da memória e migration #9 somente em arquivo), **PR #77** (`127e88d`, correção do setup dos testes de integração A2 para o vínculo autorização→versão; ensaio local das 9 migrations em PostgreSQL 17 descartável verde e teste real A2 **17/17**), **PR #78** (`b322f41`, Fatia 2 — comandos de memória no Telegram com auditoria independente em 3 rodadas e correções; suíte completa no codespace com **1.296 aprovados, 35 ignorados e 0 falhas**) e **PR #79** (`8fa61d0`, testes de integração PostgreSQL real da Fatia 2; **26/26** somando com A2, incluindo RLS direto como `elion_backend` sem filtro de `owner_id`). Naquele momento, o Supabase remoto ainda tinha **7 migrations aplicadas** (com leitura somente leitura de **1 memória, 0 autorizações**); as migrations #8 e #9 foram aplicadas posteriormente na mesma data, conforme registrado acima. IA real pelo Telegram/app e prova visível de memória em uso real continuam pendentes — nada disso é validado por mock.

**Histórico de 26/12/2026 (fechamento documental da B.6 / B.6.4).** As subetapas de implementação da B.6 foram concluídas na `main`: B.6.1 pelo PR #62 (merge `54b694e`), B.6.2 pelo PR #63 (merge `fb7556f`) e B.6.3 pelo PR #64 (merge `5f4cf50`), com as três branches (`feat/android-mascot-state-b6-1`, `feat/android-mascot-ui-b6-2` e `feat/android-mascot-art-b6-3`) excluídas (local e remota, sem força). A etapa B.6.4 corresponde a este fechamento documental em `docs/estado-atual.md`, usando `5f4cf50` (`5f4cf502e4b909375669906fbbffba37ae343ee6`) como commit de referência da implementação concluída. Os workflows pós-merge do PR #64 passaram: `Python tests` (`52005046081`) registrou `1.204` aprovados, `30` ignorados e zero falhas (`1204 passed, 30 skipped in 11.43s`); `Android debug APK` (`52005046020`) foi aprovado. A validação operacional e visual em aparelho Android físico permanece adiada; a conversa com IA real pelo Telegram e a prova visível de memória seguem pendentes; não há medições reais de bateria, desempenho ou memória do app. Não há plano formal aprovado de B.7 ou de implementação de voz. As seções 2.6, 2.9, 6, 7 e 8 trazem os detalhes e limitações.

**Histórico de 26/12/2026 (pós-PR #60).** A correção de invalidação local durável e coordenada da sessão Android foi concluída pelo PR #60, mesclado na `main` no commit de merge `9bbf1d1` (`9bbf1d131389ad3e93f87d3f94887c11457fe7ca`), com a branch `fix/android-session-invalidation` excluída (local e remota). A `main` está em `9bbf1d1`. Os workflows Python (`51936504719`) e Android (`51936504730`) pós-merge passaram: o workflow Python registrou `1.204` testes aprovados, `30` ignorados, zero falhas e zero erros de coleta (`1204 passed, 30 skipped in 11.40s`); o workflow Android aprovou os testes JVM (`testDebugUnitTest`), a compilação do APK debug (`assembleDebug`) e a publicação do artefato `elion-debug-apk`. A validação operacional em aparelho real continua sendo a próxima pendência prioritária. Não há garantia absoluta de invalidação durável em disco sob encerramento abrupto ou falha total de escrita; as garantias e limitações residuais estão nas seções 2.9 e 6. Não há plano formal aprovado de B.6. A seção 2.9 registra o bloco B e a seção 8 apresenta a fila.

**Histórico de 25/12/2026 (pós-B.5).** O bloco B do app Android concluiu a B.5 pelo PR #58, mesclado na `main` no commit de merge `e3d45a1`. A `main` está em `e3d45a1`. Os workflows Python e Android pós-merge passaram: o workflow Python registrou 1.204 testes aprovados, 30 ignorados, zero falhas e zero erros de coleta; o workflow Android aprovou os testes JVM, a compilação do APK debug e a publicação do artefato. A validação operacional em aparelho real continua pendente. A limitação de invalidação local durável está registrada nas seções 2.9 e 6. A seção 2.9 registra o bloco B e a seção 8 apresenta a fila.

**Status.** A ponte do app Android concluiu a A.4 (até a A.4.4) em `44fb3b4`, a A.5.1 na `main` em `b36e094`, a A.5.2 pelo PR #48 na `main` em `d0017ee` e a A.6 pelo PR #50 na `main` em `14f618b`. O bloco A da ponte está fechado. A seção 2.8 registra o fechamento e a seção 8 apresenta a fila.

**Atualização de 25/12/2026 (até a B.4).** O bloco B do app Android concluiu as etapas B.1 a B.4 na `main`: B.1 pelo PR #52 (`8c80bc8`), B.2 pelo PR #53 (`92ca99a`), B.3 pelo PR #54 (`c28a94f`) e B.4 pelo PR #55 (`8a1c3fa`). O PR #56 (`5536cb5`) integrou a infraestrutura de CI Python. A `main` está em `8a1c3fa`, com 1.204 testes Python aprovados, 30 ignorados, zero falhas e zero erros de coleta no GitHub Actions. Os testes JVM Android, a compilação e a publicação do APK debug foram aprovados. A validação operacional em aparelho real continua pendente. A seção 2.9 registra o bloco B e a seção 8 apresenta a fila.

**Histórico de 19/12/2026**

D2 concluída nas cinco etapas dos PRs #27 a #31, com a `main` em `7e54dae`. A suíte sem banco do fechamento teve 984 aprovados, 27 ignorados e 0 falhas. As validações do Supabase remoto e do Telegram real com provedor `mock`, realizadas em 19/12/2026, têm seus escopos e limites nas seções 2.3 e 2.4.

## 1. Situação geral

O ELION possui núcleo conversacional, provedores intercambiáveis e interface Telegram implementada.

A memória conversacional utiliza persistência SQLite. A Global Memory possui modelos, persistência de memórias, versões e fontes em PostgreSQL, com integração funcional do repositório validada em ambiente local de testes. A A1 integra a consulta de memórias ativas ao contexto do assistente e ao Telegram, com fallback sem memória quando a consulta falha ou não há repositório configurado; a validação operacional de RLS dessa consulta continua pendente.

A A2 implementa autorização e captura governada de memórias: memórias criadas pelo fluxo da aplicação nascem PENDING; os serviços e repositórios da aplicação não persistem memórias com sensibilidade credentials; a proposta só ocorre por chamada explícita e a ativação exige autorização GRANTED do mesmo dono. Essas são garantias dos caminhos da aplicação, não constraint universal do PostgreSQL; SQL administrativo direto continua fora dessa barreira. A integração da A2 contra PostgreSQL real foi validada em laboratório local pelo PR #22 e, em 19/12/2026, contra o Supabase remoto com 13 testes reais aprovados, limpeza e zero resíduo; o canal real do Telegram foi validado em 19/12/2026 com provedor mock, sem conversa com IA real.

O canal real do Telegram foi validado em 19/12/2026 com provedor `mock`, incluindo identidade real no Supabase remoto e fallback de memória; a conversa com IA real pelo Telegram ainda não foi validada. Desde o PR #83 (merge `45af2fd`, 02/01/2027), a trava de código para IA real no Telegram está pronta (teto diário, fallback mock sem contexto, log de uso e `DEEPSEEK_MODEL` explícito), mas falta a ligação operacional — saldo/chave do DeepSeek e casa contínua do bot — e nenhum serviço real foi chamado. A prova visível da memória na resposta continua pendente e depende de decisão separada do Lucas.

## 2. Funcionalidades implementadas

### 2.1 Núcleo
- ElionAssistant.
- Validação e processamento de mensagens.
- Histórico conversacional.
- SessionManager.
- Roteamento de tarefas e provedores.
- Tratamento de erros.

### 2.2 Provedores
- BaseAIProvider.
- MockAIProvider.
- DeepSeekAIProvider.
- GeminiAIProvider.
- Provider Factory.
- Histórico de conversas nos provedores.

As APIs reais ainda dependem de configuração, ligação operacional e validação externa; a trava de código do Telegram para IA real com teto diário e fallback mock está pronta desde o PR #83, mas nenhum serviço real foi chamado.

### 2.3 Memória

**Memória conversacional:**
- ConversationSession e ConversationMessage.
- ConversationStorage.
- InMemoryConversationStorage.
- SQLiteConversationStorage.
- Isolamento de sessões por usuário.
- Persistência e exclusão de conversas.
- Arquivo SQLite de conversas criado com permissão `0o600` (PR #82, merge `b1eba37`, noite de 01/01/2027).

**Global Memory:**
- Modelos de memória, versões e fontes.
- Cliente Supabase.
- Cliente PostgreSQL com psycopg.
- Persistência de memórias e versões no PostgreSQL.
- Recuperação do histórico completo de versões.
- Recuperação de uma versão específica.
- Associação entre versões e fontes.
- Isolamento por proprietário nas consultas do repositório.
- Abstração de provedores de embeddings.
- Estrutura de identidade dos usuários no Supabase.
- Migrações de segurança e políticas RLS.
- MemoryRepository validado em PostgreSQL real, em ambiente local de integração.
- Consulta de memórias ativas por proprietário (`list_active_memories`), com versão atual, fontes, validade e exclusão de credenciais.
- Injeção das memórias ativas no contexto do assistente como mensagem auxiliar separada, com limites iniciais de 5 memórias e 2000 caracteres.
- Ligação com o Telegram pelo `owner_id` resolvido e criação condicional do repositório por `ELION_MEMORY_DATABASE_URL`.

**A1 — memórias ativas no contexto (17/12/2026):**
- A1.1 (PR #12, squash commit c4c6e7d): `list_active_memories(owner_id)` no `MemoryRepository`, filtrando `owner_id`, status `active`, validade (`valid_from` e `valid_until` com `now()`), exclusão de sensibilidade `credentials`, versão atual e fontes; ordenação por `updated_at DESC, memory_id`.
- A1.2 (PR #13, squash commit fa9572a): bloco de memórias no `ContextAssembly` como mensagem `user` auxiliar separada, antes do histórico; limites iniciais de 5 memórias e 2000 caracteres; normalização de cada memória para uma linha; sem memória válida, a saída fica igual à anterior.
- A1.3 (PR #14, squash commit 6c3d933): `ElionAssistant` recebe `memory_repository` opcional e `owner_id` opcional; `owner_id` separado de `user_id`; falha na consulta continua a conversa sem memória; memória não é salva no histórico SQLite.
- A1.4 (PR #15, squash commit 7b35e22): Telegram passa o UUID resolvido como `owner_id`; `main_telegram.py` cria `MemoryRepository` somente quando `ELION_MEMORY_DATABASE_URL` está presente e contém conteúdo não vazio após a remoção de espaços (`strip()`); variável ausente, vazia ou só com espaços resulta em assistente sem repositório de memória.
- Validação: suíte na main com 859 aprovados, 14 ignorados e 0 falhas em 17/12/2026. Os 14 ignorados são operacionais/de integração sem URLs de laboratório; a validação operacional de RLS da A1 continua pendente. Não houve validação com Supabase remoto, Telegram real ou RLS operacional.

**A2 — autorização e captura governada de memórias (18/12/2026):**
- A2.1 (PR #17, squash commit 8a07c23): barreira de persistência em `save_memory()`; só aceita memória `PENDING` e sem `credentials`, rejeitando antes de abrir conexão; suíte na main com 869 aprovados, 14 ignorados e 0 falhas.
- A2.2 (PR #18, squash commit b80f763): `MemoryProposalService.propose(...)` em `src/elion/core/memory/proposals.py`; cria `Memory` com status `PENDING`, versão 1 e fonte do mesmo dono; rejeita `credentials`, dono inválido, conteúdo vazio, fonte de outro dono e validade inválida; só grava se `MemoryGovernance.evaluate()` retornar `CONFIRMATION_REQUIRED`; suíte na main com 883 aprovados, 14 ignorados e 0 falhas.
- A2.3 (PR #19, squash commit fda7c78): `grant_authorization()`, `deny_authorization()` e `expire_authorization()` em `MemoryAuthorizationRepository`; validam por `MemoryAuthorization` e atualizam com `WHERE authorization_id = %s AND owner_id = %s AND status = 'pending'`; recusa exige `confirmation_reference`; expiração preserva referência existente; suíte na main com 899 aprovados, 14 ignorados e 0 falhas.
- A2.4 (PR #20, squash commit 0241880): `activate_memory()`, `archive_memory()` e `expire_memory()` em `MemoryRepository`, em uma transação com `FOR UPDATE` nas duas linhas; ativação exige autorização `GRANTED` do mesmo dono, operação `SAVE`, recurso igual à memória e referência não vazia; recusa arquiva (`ARCHIVED`) e expiração marca `EXPIRED`; suíte na main com 961 aprovados, 14 ignorados e 0 falhas.
- Decisões valendo: memórias criadas pelo fluxo da aplicação nascem `PENDING`; os serviços e repositórios da aplicação não persistem memórias com sensibilidade `credentials`; proposta só por chamada explícita, sem captura automática; conceder e recusar exigem `confirmation_reference` da camada de controle; ativação exige autorização `GRANTED` do mesmo dono, operação `SAVE` e recurso igual à memória; recusa arquiva, expiração marca `EXPIRED`; sem migration nova e sem detector de segredos por conteúdo. Essas são garantias dos caminhos da aplicação, não constraint universal do PostgreSQL; SQL administrativo direto continua fora dessa barreira.
- Ensaio local do Supabase em 18/12/2026: PostgreSQL 17.12 portátil; 7 migrations aplicadas do zero; catálogo conferido com RLS ligada e forçada nas 7 tabelas; 14 testes reais aprovados contra o laboratório local.
- Testes reais da A2 (PR #22, merge b9d382d): 13 testes novos em `tests/test_memory_a2_integration.py`; suíte sem banco com 961 aprovados, 27 ignorados e 0 falhas; contra o laboratório local, 13 aprovados e zero resíduo.
- Validação no Supabase remoto em 19/12/2026: projeto despausado; auditoria inicial só de leitura, anterior às 2 migrations de autorização, no PostgreSQL 17.11 encontrou 5 de 7 migrations aplicadas, 6 tabelas com RLS ligada e forçada, e roles `elion_backend` e `elion_identity_resolver` sem super e sem bypass. Não houve nova leitura do catálogo remoto após as migrations de autorização.
- Em 19/12/2026, a restauração do backup foi aprovada em laboratório local.
- As 2 migrations de autorização pendentes foram aplicadas no remoto pela Supabase CLI; 7 de 7 migrations aplicadas.
- Validação remota da A2 em 19/12/2026: 13 testes reais aprovados contra o Supabase remoto, com limpeza e zero resíduo.
- Os demais testes reais não rodaram contra o Supabase remoto. A validação operacional de RLS da consulta da A1 continua pendente.
- Os acessos temporários de teste e a proteção das cópias do backup seguem pendentes de decisão do Lucas. Os detalhes ficam fora deste repositório público.

**Experiência de Memória — Fatia 1, PR #77, Fatia 2 e PR #79 (01/01/2027):**
- **Fatia 1 — motor e migration #9 (PR #76, merge `ad78e51`):** vínculo da autorização à versão exata (`target_version_id`, FK composta por dono), proteção contra alteração de `target_version_id` em autorização `granted`, `revocation_confirmation_reference`, filtro de validade em `list_memories_with_sources` e `used_memory_ids` no resultado do assistente. As migrations #8 (`20261229120000_enforce_memory_invariants.sql`) e #9 (`20261230120000_bind_memory_authorization_version.sql`) entraram inicialmente apenas como arquivo no repositório e foram aplicadas no Supabase remoto em 01/01/2027 (ver item abaixo).
- **Correção de setup dos testes de integração A2 (PR #77, merge `127e88d`):** ajustou `tests/test_memory_a2_integration.py` para o vínculo autorização→versão (`target_version_id`), incluindo cenário de `target_version_id` `NULL` e comentário honesto de isolamento entre donos. Ensaio local descartável em PostgreSQL 17: **9/9 migrations** aplicadas do zero e teste real A2 **17/17**.
- **Fatia 2 — comandos no Telegram (PR #78, merge `b322f41`):** comandos `/lembrar`, `/confirmar`, `/recusar`, `/memorias`, `/revogar`, confirmações literais `SIM, SALVAR` / `SIM, EXCLUIR` e rodapé discreto de memória usada. Decisões fechadas: memória sensível via `--sensivel` (sem classificador automático), heurística conservadora/calibrada para `credentials` na entrada do Telegram (a trava do motor segue garantia principal), expiração de pendente em 24h (aplicada na listagem, no detalhe, na confirmação e na recusa), `sensitive` com validade de 90 dias a partir da ativação (fluxo de revalidação fora desta fatia) e `SIM, EXCLUIR <id>` literal. Passou por auditoria independente em 3 rodadas com correções (incluindo vínculo de `target_version_id` na criação da pendente, atualização pós-envio confirmado no Telegram e retomada idempotente de estados parciais `denied`/`expired`/`granted`/`revoked` com memória `pending`). Suíte completa no codespace: **1.296 aprovados, 35 ignorados e 0 falhas**.
- **Integração PostgreSQL real da Fatia 2 (PR #79, merge `8fa61d0`):** `tests/test_telegram_memory_pg_integration.py`, validando contra PostgreSQL 17 real (26/26 somando com A2 no codespace), incluindo janela de TTL de 24h, duplicidade de pendentes, troca de versão, retomada de estados parciais, validade de `sensitive` e **verificação direta de RLS como `elion_backend` sem filtro de `owner_id`**.
- **Aplicação no Supabase remoto em 01/01/2027 (9/9 migrations):** por ordem do Lucas, após checklist somente leitura e backup `pg_dump` novo (`424K`, `703` entradas TOC), foram aplicadas a 8ª (`20261229120000_enforce_memory_invariants`) e a 9ª (`20261230120000_bind_memory_authorization_version`) migrations. Verificação pós-aplicação: **9 migrations registradas**, colunas `target_version_id` e `revocation_confirmation_reference` presentes, triggers `trg_memories_enforce_invariants` e `protect_granted_memory_version` ativos, contagens iguais às de antes (**1 memória, 1 versão, 0 autorizações, 2 usuários**), **RLS forçado nas 7 tabelas** e `pgvector` ausente. Pendentes: baixar/criptografar o backup e limpeza de roles/identidade/memória de teste.

**Validação do Memory Repository em 05/12/2026:**
- PostgreSQL 17.12.
- Banco isolado `elion_memory_integration`.
- 9 testes específicos de integração aprovados.
- Persistência, versionamento e fontes testados.
- Rollback de operações com falha testado.
- Isolamento entre proprietários testado com RLS e `SET ROLE elion_backend`.
- Banco sem registros residuais após a execução.
- Nenhum trigger temporário restante.

**Validação operacional da conexão PostgreSQL para o Memory Repository em 05/12/2026:**
- PostgreSQL 17.12 no laboratório local `elion-identity-audit`.
- Banco utilizado: `elion_memory_integration`.
- Certificado TLS local autoassinado, com chave privada restrita ao usuário `postgres`.
- SSL habilitado e confirmado com `SHOW ssl = on`.
- Conexão estabelecida pelo próprio `create_postgres_connection()`.
- `sslmode=require` mantido na aplicação.
- `pg_stat_ssl` confirmou `ssl = true` na sessão Python.
- Autenticação confirmada com acesso restrito de laboratório.
- Psycopg 3.3.9 no ambiente virtual Python 3.14.2.
- Nenhuma alteração no código da aplicação para contornar a configuração TLS.
- Certificado autoassinado utilizado exclusivamente no laboratório; validação da identidade do servidor ainda não realizada.

**Validação operacional do Identity Resolver em 05/12/2026:**
- Banco isolado `elion_identity_resolver_replay`.
- Migrações 1 a 5 aplicadas no laboratório local.
- Conexão com acesso restrito de teste.
- TLS confirmado por `pg_stat_ssl`.
- Resolução de identidade Telegram existente validada.
- Identidade inexistente retorna `None`.
- Consulta direta do backend à tabela `elion.user_identities` bloqueada por `InsufficientPrivilege`.
- Teste automatizado com preparação e limpeza administrativa dos registros fictícios.
- Validação restrita ao laboratório local; não representa validação operacional no Supabase remoto nem auditoria completa de segurança da função.

**Validação operacional complementar do Identity Resolver em 05/12/2026:**
- PostgreSQL 17.12, banco local isolado `elion_audit`.
- Acesso operacional de laboratório confirmado.
- Autenticação confirmada.
- SELECT direto em `elion.user_identities` negado.
- SELECT em `elion.memories` permitido.
- EXECUTE da função `resolve_telegram_identity` permitido.
- Identificador inexistente retornou NULL.
- Identidade Telegram fictícia existente retornou o UUID associado corretamente.
- Registros fictícios removidos e ausência de resíduos confirmada.
- Conexão realizada com `sslmode=disable`; esta rodada não valida TLS.
- Resultado complementar e independente do teste no banco `elion_identity_resolver_replay`.

**Validação operacional complementar do Memory Repository em 08/12/2026:**
- PostgreSQL 17 no laboratório local isolado `elion_memory_test`.
- Conexão operacional do repositório pela variável `ELION_MEMORY_DATABASE_URL`.
- Login operacional `elion_memory_login`, associado a `elion_backend` com `INHERIT=false` e `SET=true`.
- Preparação, inspeção administrativa e limpeza dos testes pela variável `ELION_OPERATIONAL_TEST_ADMIN_URL`, utilizando `elion_test_admin`.
- Separação entre operações administrativas de teste e operações executadas pelo repositório.
- Contexto operacional configurado por `SET LOCAL ROLE` e `app.current_user_id`.
- Isolamento entre proprietários, bloqueio de DELETE e bloqueio de transferência de propriedade validados.
- 10 testes específicos de integração e operação aprovados em 08/12/2026.
- Suíte completa: 718 testes aprovados e 1 ignorado.
- Validação realizada em laboratório local; não representa validação no Supabase remoto nem auditoria completa de segurança em produção.

### 2.4 Telegram
- python-telegram-bot 22.8.
- TelegramInterface.
- Autorização por IDs.
- Restrição a conversas privadas.
- Identificação telegram:<ID>.
- Encaminhamento ao ElionAssistant.
- Envio do UUID resolvido como `owner_id` ao assistente, separado do `user_id` da sessão.
- Identidade não cadastrada ou falha no resolvedor continua sem chamar o assistente.
- Divisão de respostas longas.
- O despacho de atualizações do Telegram segue sequencial. A D2 removeu o lock global do handler e o núcleo serializa os turnos por sessão.

**Validação real do Telegram em 19/12/2026:**
- Bot novo `@Elion2lucasbot` criado em 19/12/2026, porque o bot antigo está em outro número ainda não recuperado.
- Etapa 1: canal real validado com provedor `mock`, sem banco de dados; o bot respondeu que a identidade não estava validada.
- Etapa 2: identidade real cadastrada no Supabase remoto e resolvida pelo login operacional; o bot respondeu com a resposta simulada do provedor `mock`.
- Etapa 3: memória ativa de teste criada para o dono; a consulta de memória no Supabase remoto não gerou erro no log, com RLS do login operacional. O provedor `mock` não mostra a memória na resposta.
- Etapa 4: fallback validado sem `ELION_MEMORY_DATABASE_URL` e com URL de memória inválida; o bot respondeu normalmente nos dois casos.
- A conversa com IA real pelo Telegram, a prova visível de memória na resposta e a validação operacional de RLS da consulta da A1 continuam pendentes.

**Comandos de memória no Telegram — Fatia 2 (PR #78, merge `b322f41`, 01/01/2027):**
- Comandos implementados em `src/elion/interfaces/telegram_memory.py` e ligados ao `TelegramInterface`: `/lembrar` (com `--sensivel`), `/confirmar`, `/recusar`, `/memorias`, `/revogar`, frases literais `SIM, SALVAR` / `SIM, EXCLUIR` e rodapé discreto com os IDs curtos das memórias efetivamente usadas na resposta.
- Esses comandos foram validados por testes unitários, auditoria independente em 3 rodadas e integração PostgreSQL real (PR #79). A conversa com **IA real** pelo Telegram e a prova visível de memória em uso real **não** foram validadas por mock e continuam pendentes.

**Teto diário e fallback mock para IA real no Telegram (PR #83, merge `45af2fd`, 02/01/2027):**
- Para qualquer provedor real (`deepseek`, `gemini`; `mock` não consome teto): teto diário padrão de 50 chamadas e 100.000 tokens, configurável por `ELION_DAILY_CALL_LIMIT` e `ELION_DAILY_TOKEN_LIMIT`.
- Contador diário em JSON local `0600` (`ELION_USAGE_STATE_PATH`, padrão `data/elion_usage_daily.json`) que sobrevive a reinício.
- Ao bater o teto ou em erro do provedor, responde com aviso claro e fallback mock recebendo apenas a mensagem atual do usuário (sem histórico, sem memórias e sem rodapé), sem gravar o turno simulado no histórico.
- Log `elion.usage` sem conteúdo da conversa: apenas provedor, modelo, tokens, custo estimado e erro; sem preços configurados por `ELION_AI_INPUT_PRICE_PER_MILLION` e `ELION_AI_OUTPUT_PRICE_PER_MILLION`, o custo fica `null`.
- No Telegram com `ELION_PROVIDER=deepseek`, `DEEPSEEK_MODEL` explícito é obrigatório (o bot não inicia sem); o padrão `deepseek-v4-pro` do `DeepSeekAIProvider` isolado não mudou.
- Auditoria do Neon reprovou a primeira versão por vazamento de contexto ao fallback; após as correções, a reauditoria aprovou. Nenhum serviço real foi chamado; a conversa com IA real pelo Telegram NÃO está validada.

### 2.5 Inicialização
- main_telegram.py.
- Seleção por ELION_PROVIDER.
- Configuração de token e usuários autorizados.
- Inicialização explícita do SQLite.
- Criação condicional do `MemoryRepository` somente quando `ELION_MEMORY_DATABASE_URL` está presente e contém conteúdo não vazio após a remoção de espaços (`strip()`); variável ausente, vazia ou só com espaços resulta em assistente sem repositório de memória.
- Validação explícita de `DEEPSEEK_MODEL` quando `ELION_PROVIDER=deepseek`.
- Criação da guarda diária de uso (`DailyUsageGuard`) para provedores reais (`deepseek`, `gemini`), com contador em `ELION_USAGE_STATE_PATH` e limites por ambiente; `mock` não cria guarda.
- Fechamento do armazenamento no encerramento.

### 2.6 Testes
- **Suíte completa na main após o PR #83 (merge `45af2fd`, em 02/01/2027):** **1.364 aprovados, 36 ignorados e 0 falhas**. Teste ignorado nunca conta como aprovado e não representa validação operacional.
- **Suíte completa após o PR #82 (merge `b1eba37`, noite de 01/01/2027):** **1.298 aprovados, 36 ignorados e 0 falhas**.
- **Integração PostgreSQL real da Fatia 2 (PR #79, `8fa61d0`, em 01/01/2027):** `tests/test_telegram_memory_pg_integration.py` validado contra PostgreSQL 17 descartável no codespace, com **26/26 aprovados** somando com `tests/test_memory_a2_integration.py`, incluindo verificação direta de RLS como `elion_backend` sem filtro de `owner_id`. Nesse teste, as migrations #8 e #9 rodaram apenas no laboratório descartável; a aplicação delas no Supabase remoto ocorreu depois, ainda em 01/01/2027 (seção 2.3).
- **Suíte completa após a Fatia 2 no Telegram (PR #78, `b322f41`, em 01/01/2027):** executada no codespace com **1.296 aprovados, 35 ignorados e 0 falhas**. Teste ignorado nunca conta como aprovado e não representa validação operacional.
- **Integração real A2 após correção de setup (PR #77, `127e88d`, em 01/01/2027):** ensaio local em PostgreSQL 17 descartável com **9/9 migrations** aplicadas do zero e `tests/test_memory_a2_integration.py` com **17/17 aprovados** (0 falhas).
- Suíte completa sem banco pós-merge da B.6.3 (PR #64, identidade visual Cápsula Viva), no commit de referência `5f4cf50`, em 26/12/2026, executada no GitHub Actions pelo workflow Python (`52005046081`): 1.204 aprovados, 30 ignorados e zero falhas (`1204 passed, 30 skipped in 11.43s`), confirmados independentemente pelo Sol. A execução não configurou as URLs dos bancos de laboratório; os 30 testes ignorados não contam como aprovados e não representam validação operacional.
- Workflow Android pós-merge da B.6.3 (PR #64), no commit `5f4cf50`, em 26/12/2026 (`52005046020`): testes JVM Android (`testDebugUnitTest`), compilação do APK debug (`assembleDebug`) e publicação do artefato `elion-debug-apk` aprovados no GitHub Actions. Os testes JVM não substituem validação operacional ou visual em aparelho físico, nem medições reais de bateria, desempenho ou memória.
- Workflows pós-merge da B.6.2 (PR #63, `fb7556f`) em 26/12/2026: `Python tests` (`52002705781`) e `Android debug APK` (`52002705727`) aprovados no GitHub Actions.
- Workflows pós-merge da B.6.1 (PR #62, `54b694e`) em 26/12/2026: `Python tests` (`52000162999`) e `Android debug APK` (`52000163176`) aprovados no GitHub Actions.
- Suíte completa sem banco pós-merge do PR #60 (correção de invalidação local da sessão Android), na `main` em `9bbf1d1`, em 26/12/2026, executada no GitHub Actions pelo workflow Python (`51936504719`): 1.204 aprovados, 30 ignorados, zero falhas e zero erros de coleta (`1204 passed, 30 skipped in 11.40s`). A execução não configurou as URLs dos bancos de laboratório; os 30 testes ignorados não contam como aprovados e não representam validação operacional.
- Workflow Android pós-merge do PR #60, no commit `9bbf1d1`, em 26/12/2026 (`51936504730`): testes JVM Android (`testDebugUnitTest`), compilação do APK debug (`assembleDebug`) e publicação do artefato `elion-debug-apk` aprovados no GitHub Actions. É validação automatizada com dublês (`FakeSharedPreferences`); a validação operacional em aparelho real está pendente.
- Suíte completa sem banco pós-merge da B.5, na `main` em `e3d45a1`, em 25/12/2026, executada no GitHub Actions pelo workflow Python: 1.204 aprovados, 30 ignorados, zero falhas e zero erros de coleta. A execução não configurou as URLs dos bancos de laboratório; os 30 testes ignorados não contam como aprovados e não representam validação operacional.
- Workflow Android pós-merge da B.5, no commit `e3d45a1`, em 25/12/2026: testes JVM Android (`testDebugUnitTest`), compilação do APK debug (`assembleDebug`) e publicação do artefato `elion-debug-apk` aprovados no GitHub Actions. É validação automatizada; a validação operacional em aparelho real está pendente.
- Suíte completa sem banco após a B.4, na `main` em `8a1c3fa`, com 1.204 aprovados, 30 ignorados, zero falhas e zero erros de coleta em 25/12/2026, executada no GitHub Actions pelo workflow Python do PR #56. A execução não configurou as URLs dos bancos de laboratório; os 30 testes ignorados não contam como aprovados e não representam validação operacional.
- Testes JVM Android, compilação do APK debug (`assembleDebug`) e publicação do artefato `elion-debug-apk` aprovados no workflow `android.yml` do PR #55, no commit `1b11d8a`, em 25/12/2026.
- Suíte completa sem banco após a A.6, na `main` em `14f618b`, com 1.204 aprovados, 30 ignorados e 0 falhas em 22/12/2026.
- Suíte completa sem banco após a A.5.2, na `main` em `d0017ee`, com 1.197 aprovados, 27 ignorados e 0 falhas em 22/12/2026.
- Suíte completa sem banco após a A.5.1, na `main` em `b36e094`, com 1.172 aprovados, 27 ignorados e 0 falhas em 21/12/2026.
- Suíte completa sem banco após a A.4.4, na `main` em `44fb3b4`, com 1.158 aprovados, 27 ignorados e 0 falhas em 21/12/2026.
- Suíte completa sem banco após a A.4.3, na `main` em `9e68156`, com 1.151 aprovados, 27 ignorados e 0 falhas em 21/12/2026.
- Suíte completa sem banco após a A.3.2, com 1028 aprovados, 27 ignorados e 0 falhas em 20/12/2026.
- Suíte completa sem variáveis de banco no fechamento da D2 em 19/12/2026, com a `main` em `7e54dae` após o PR #31. Resultado registrado de 984 aprovados, 27 ignorados e 0 falhas.
- Os 27 testes ignorados são os 14 operacionais/de integração anteriores e os 13 novos da A2, pulados por falta das URLs do laboratório (`ELION_BACKEND_DATABASE_URL`, `ELION_OPERATIONAL_TEST_ADMIN_URL` e `ELION_MEMORY_DATABASE_URL` não configuradas nesta execução). Eles incluem o teste de integração de `list_active_memories` da A1.1. A ausência de ambiente de laboratório não representa validação operacional bem-sucedida dessas áreas, a validação operacional de RLS da A1 continua pendente, e teste ignorado nunca conta como aprovado. Os 13 testes reais da A2 foram aprovados separadamente contra o laboratório local.
- Marcos datados da suíte na main:
  - 13/12/2026, após o PR #1 (merge commit 5fa3fdf), v0.10 na main: 760 aprovados, 13 ignorados, 0 falhas.
  - 14/12/2026, após o PR #3 (A5, squash commit 3fa12e9): 779 aprovados, 13 ignorados, 0 falhas.
  - 14/12/2026, após o PR #4 (A6, squash commit 680f904): 780 aprovados, 13 ignorados, 0 falhas.
  - 15/12/2026, após o PR #6 (A7, squash commit 077efe3): 784 aprovados, 13 ignorados, 0 falhas.
  - 17/12/2026, após o PR #8 (A8, squash commit 053e3b0): 798 aprovados, 13 ignorados, 0 falhas.
  - 17/12/2026, após o PR #10 (A9, squash commit 886f765): 816 aprovados, 13 ignorados, 0 falhas.
  - 17/12/2026, após o PR #12 (A1.1, squash commit c4c6e7d): 824 aprovados, 14 ignorados, 0 falhas.
  - 17/12/2026, após o PR #13 (A1.2, squash commit fa9572a): 845 aprovados, 14 ignorados, 0 falhas.
  - 17/12/2026, após o PR #14 (A1.3, squash commit 6c3d933): 856 aprovados, 14 ignorados, 0 falhas.
  - 17/12/2026, após o PR #15 (A1.4, squash commit 7b35e22): 859 aprovados, 14 ignorados, 0 falhas.
  - 18/12/2026, após o PR #17 (A2.1, squash commit 8a07c23): 869 aprovados, 14 ignorados, 0 falhas.
  - 18/12/2026, após o PR #18 (A2.2, squash commit b80f763): 883 aprovados, 14 ignorados, 0 falhas.
  - 18/12/2026, após o PR #19 (A2.3, squash commit fda7c78): 899 aprovados, 14 ignorados, 0 falhas.
  - 18/12/2026, após o PR #20 (A2.4, squash commit 0241880): 961 aprovados, 14 ignorados, 0 falhas.
  - 18/12/2026, após o PR #22 (merge b9d382d): suíte sem banco com 961 aprovados, 27 ignorados, 0 falhas; 13 testes reais da A2 aprovados contra o laboratório local com zero resíduo.
  - 19/12/2026, após o PR #24 (squash commit dbd1a2f): suíte sem banco com 961 aprovados, 27 ignorados, 0 falhas.
- A5 (PR #3, 3fa12e9): validação de `UUID` antes de abrir conexão no `MemoryRepository`.
- A6 (PR #4, 680f904): `MemoryAuthorization` com status `PENDING` rejeita `confirmation_reference` preenchida.
- A7 (PR #6, 077efe3): consistência do `ModelRouter`. `select_by_cost` pula provedores compatíveis sem preço cadastrado e escolhe o menor custo entre os preços conhecidos, mantendo `LookupError` quando nenhum provedor compatível tem preço. `select_by_score` consulta as capabilities pelo catálogo, usando `entry.capabilities`.
- A8 (PR #8, 053e3b0): alinhamento de `BaseAIProvider.generate_conversation` com DeepSeek/Gemini, rejeitando conteúdo só de espaços e exigindo última mensagem do usuário; mapeamento de erros genéricos do DeepSeek por status HTTP igual ao Gemini, preservando os quatro erros específicos e com testes usando exceções reais do SDK.
- A9 (PR #10, 886f765): normalização e validação de `provider_id` no `PricingRegistry`, seguindo `AvailabilityRegistry` e `LatencyRegistry`. Não texto levanta `TypeError`; vazio ou só espaços levanta `ValueError`. `register` grava e `get` consulta a chave com `.strip()`; `calculate` herda a validação pelo `get`, sem mudar a fórmula de custo; preço desconhecido válido continua retornando `None`.
- A1 (PRs #12, #13, #14 e #15; squash commits c4c6e7d, fa9572a, 6c3d933 e 7b35e22): consulta de memórias ativas por proprietário no `MemoryRepository`, bloco de memórias no `ContextAssembly`, consulta e injeção no `ElionAssistant` e ligação com Telegram e inicialização. `owner_id` fica separado de `user_id`; memórias entram como mensagem auxiliar separada, com limites iniciais de 5 memórias e 2000 caracteres; falha na consulta continua a conversa sem memória; memórias vencidas, futuras ou de sensibilidade `credentials` ficam fora da consulta; o Telegram passa o UUID resolvido como `owner_id`; sem `ELION_MEMORY_DATABASE_URL`, o assistente roda sem repositório de memória.
- A2 (PRs #17, #18, #19 e #20; squash commits 8a07c23, b80f763, fda7c78 e 0241880): autorização e captura governada de memórias. Memórias criadas pelo fluxo da aplicação nascem PENDING; os serviços e repositórios da aplicação não persistem memórias com sensibilidade credentials; a proposta só ocorre por chamada explícita, sem captura automática; conceder e recusar exigem confirmation_reference da camada de controle; a ativação exige autorização GRANTED do mesmo dono, operação SAVE e recurso igual à memória; a recusa arquiva e a expiração marca EXPIRED. Sem migration nova e sem detector de segredos por conteúdo. Essas são garantias dos caminhos da aplicação, não constraint universal do PostgreSQL; SQL administrativo direto continua fora dessa barreira. A integração da A2 contra PostgreSQL real foi validada em laboratório local pelo PR #22; testes ignorados não provam isso, e o canal real do Telegram foi validado em 19/12/2026 com provedor mock, sem conversa com IA real; a validação no Supabase remoto em 19/12/2026 está registrada na seção 2.3.
- Histórico: em 13/12/2026, a suíte completa na branch piloto-vibe-code, antes do merge, teve 760 testes aprovados, 13 ignorados (skipped) e 0 falhas. Essas áreas não foram modificadas pelos 8 commits da branch, e a ausência de ambiente de laboratório não representou validação operacional bem-sucedida delas.
- A branch piloto-vibe-code consolida 8 commits: sete commits de correções pequenas e testes e o commit da documentação v0.10 (`399f7d2`). As sete tarefas são: validação de entrada dos roteadores de custo, latência e pontuação; divisão de mensagens do Telegram em fronteira de palavra; limpeza de metadados obsoletos do assistente; validação de entradas do cálculo de custo; e rejeição de `provider_id` só com espaços no executor de recuperação.
- Histórico: em 13/12/2026, antes do merge, os oito commits estavam preparados para integração via Pull Request; foram integrados à main pelo PR #1 (merge commit 5fa3fdf) no mesmo dia.
- Execução anterior (histórico): 720 testes aprovados e 1 ignorado na suíte completa em 09/12/2026.
- 10 testes de integração do MemoryRepository e 1 teste operacional do MemoryRepository aprovados na rodada de 09/12/2026.
- Teste operacional do MemoryRepository aprovado com a conexão dedicada, login `elion_memory_login`, contexto por transação e TLS.
- Teste de rollback de `save_memory()` quando a associação entre versão e fonte falha, confirmando a reversão de memória, versão, fonte e associação.
- Teste de rollback na mesma conexão física, confirmando a restauração de `current_user` e a ausência de vazamento de `app.current_user_id` após a falha.
- Na execução de 09/12/2026, o teste operacional do Identity Resolver foi ignorado porque `ELION_BACKEND_DATABASE_URL` não estava configurada; sua validação operacional anterior permanece registrada separadamente.
- Teste operacional do Identity Resolver aprovado, utilizando o banco isolado com as cinco migrações de segurança.
- Testes de núcleo, memória, provedores, Telegram e inicialização.
- Testes de persistência, versionamento, fontes e rollback.
- Teste específico de isolamento RLS entre proprietários.
- Verificação de limpeza do banco de integração após os testes.
- Verificação de ausência de triggers temporários.
- `git diff --check` executado sem erros.
- Dois novos testes de integração para rollback e limpeza do contexto transacional.
- Commit local `782b282`; alterações registradas sem push.

### 2.7 D2 concluída em 19/12/2026

| Etapa | PR | Commit na main | Entrega |
|---|---|---|---|
| 1 | #27 | `82014d3` | Uso de tokens devolvido por tentativa do provedor. |
| 2 | #28 | `d4ea806` | Metadados, custo e interpretação por requisição do assistente. |
| 3 | #29 | `92c306e` | Turnos serializados por sessão e snapshots independentes em RAM, com o esquema SQLite preservado. |
| 4 | #30 | `32d76c6` | Estado operacional dos provedores sincronizado, com uma sondagem em `HALF_OPEN` e descarte de resultados antigos para atualização do circuito. |
| 5 | #31 | `7e54dae` | Isolamento dos handlers do Telegram testado com serviços simulados, incluindo cancelamento. Lock global removido e despacho sequencial preservado. |

O isolamento foi validado para um processo com um `SessionManager` compartilhado. Os testes de concorrência da D2 usaram dublês e SQLite temporário.

### 2.8 Ponte do app Android em 20/12/2026

Sol auditou as etapas integradas à `main` e o plano da A.3.

- **A.2 (PR #35).** O servidor HTTP mínimo entrou na `main` com a rota local `GET /health` e o runtime compartilhado da A.1.
- **Plan da A.3.** Lucas aprovou o plano de pareamento e autenticação por aparelho.
- **A.3.1 (PR #36).** O cadastro local e a revogação individual foram integrados após a correção do vazamento do código de pareamento na cadeia de exceções do CLI (A31-01). Sol auditou novamente a correção.
- **A.3.2 (PR #37, squash `16ae86c`).** A prova criptográfica de posse da chave do aparelho e a recuperação da identidade autenticada pelo servidor entraram na `main`. Os testes locais usaram um resolvedor simulado para comparar a identidade com a do Telegram.

**Avanços integrados até 21/12/2026**

- **A.3.3 (PR #39).** Rotas HTTP de autenticação do app Android integradas à `main`.
- **A.4.1 (PR #40).** Montagem conjunta do Telegram e da API em um único processo.
- **A.4.2 (PR #41).** Chat autenticado na API, com limite de 20 pedidos por minuto por proprietário.
- **A.4.3 (PR #42, `9e68156`).** Proteção de erros na ponte: falha de provedor e ausência de modelo retornam `502` genérico, sem campo de estado.
- **A.4.4 (PR #44, `44fb3b4`).** Validação determinística de concorrência entre Telegram e API no mesmo processo (`tests/test_interface_concurrency.py`), sem alterações em código de produção.
- **A.4 completa.** Montagem conjunta, chat autenticado, proteção de erros e concorrência entre interfaces validados.
- **A.5.1 (PR #46, `b36e094`).** Idempotência do `POST /chat`: `request_id` obrigatório no corpo assinado, replay sem reexecutar o turno, `409` em andamento ou corpo diferente, `502` em cache, TTL de 24h e estado `unknown` para resultado desconhecido sem duplicação de histórico.
- **A.5.2 (PR #48, `d0017ee`).** Timeout do provedor: prazo total de 30 segundos por turno, variável `ELION_PROVIDER_TIMEOUT_SECONDS`, timeout vira `502` genérico em cache, sem retry ou fallback após o prazo. O prazo total cobre retry e fallback dentro do `hold_turn` antes de persistir histórico; um resultado atrasado é descartado sem gravar histórico e sem alterar o circuit breaker.
- **A.5 completa.** Idempotência e timeout validados na ponte do app Android.
- **A.6 (PR #50, `14f618b`).** Validação operacional da ponte concluída. Roteiro local executado com provedor simulado, saída sanitizada e bancos temporários apagados ao final. O bloco A da ponte está fechado.

**Ressalva da auditoria da A.3.2 para as rotas HTTP.** Para verificar a assinatura, o servidor deve obter o método HTTP, o caminho e o corpo diretamente da requisição que efetivamente processa.

**Pendências futuras recomendadas por Sol, sem bloqueio para a A.3.2**

- **A32-01.** Testar isoladamente a verificação final de revogação com o desafio ainda presente.
- **A32-02.** Após um rollback, repetir a operação com o mesmo desafio e a mesma prova.
- **A32-03.** Documentar o contrato de serialização para o cliente Android.
- **A32-04.** Validar em operação se o aparelho e o Telegram real identificam o mesmo proprietário.

### 2.9 App Android (bloco B) em 26/12/2026

| Etapa | PR | Commit na main | Entrega |
|---|---|---|---|
| B.1 | #52 | `8c80bc8` | Esqueleto Android em Kotlin com Jetpack Compose, sem rede, e workflow `android.yml` com compilação do APK debug. |
| B.2 | #53 | `92ca99a` | Protocolo elion-v1 puro em Kotlin, testes JVM e contrato `docs/contrato-ponte-android.md`. |
| B.3 | #54 | `c28a94f` | Chave ECDSA P-256 no AndroidKeyStore, cliente HTTP local da ponte e `DeviceIdStore` com apenas o `device_id`. |
| B.4 | #55 | `8a1c3fa` | Fluxo e tela de pareamento, `ChatScreen` mínimo como destino, `ElionApp`, testes JVM do ViewModel e duas dependências novas. |
| B.5 | #58 | `e3d45a1` | Chat autenticado com idempotência, reenvio explícito, proteção contra submissões simultâneas e isolamento de sessões. |
| B.5 (correção) | #60 | `9bbf1d1` | Invalidação local durável e coordenada da sessão Android entre Activities, com `DeviceIdStore` compartilhado e proteção contra 401 atrasado. |
| B.6.1 | #62 | `54b694e` | Modelo determinístico de estados do mascote (`IDLE`, `SENDING`, `REPLIED`, `ERROR`) e política de animação. |
| B.6.2 | #63 | `fb7556f` | Temas claro e escuro, evolução do `ChatScreen`, acessibilidade, rolagem automática imediata e mascote geométrico temporário. |
| B.6.3 | #64 | `5f4cf50` | Identidade visual definitiva **Cápsula Viva** em `Canvas` nativo, escolhida pelo Lucas. |

- O PR #55 teve dois commits antes do merge: `3f41954` (implementação) e `1b11d8a` (merge da `main` na branch `feat/android-pairing-b4`, sem rebase e sem force push). O diff em relação à `main` ficou restrito aos 12 arquivos da B.4, com 645 inserções e 15 exclusões.
- **CI Python (PR #56, `5536cb5`).** O workflow `.github/workflows/python.yml` instala as dependências e roda `python -m pytest` em push e pull request, com Python 3.14, permissões mínimas (`contents: read`) e sem segredos, bancos ou serviços reais.
- **Validação automatizada.** No commit `1b11d8a`, os workflows Python e Android passaram. A suíte Python registrou 1.204 aprovados, 30 ignorados, zero falhas e zero erros de coleta; os testes JVM Android passaram; o APK debug foi compilado e publicado como artefato `elion-debug-apk`.
- **Limpeza pós-merge.** As branches `ci/python-tests` e `feat/android-pairing-b4` foram excluídas depois do merge dos PRs #55 e #56.
- **Validação operacional em aparelho real: pendente.** Não houve instalação do APK em aparelho real, pareamento contra o servidor real nem uso do chat em aparelho real. A validação automatizada não prova esses comportamentos.
- **Próxima etapa planejada na B.4 (histórico):** B.5 — chat autenticado com idempotência. Naquele momento a B.4 entregou apenas o destino mínimo de chat; a B.5 foi concluída depois pelo PR #58.
- **B.5 (PR #58).** Histórico de commits antes do merge: `4ade4f1` (implementação) e `abe3184` (correção dos testes), publicados sem amend, rebase ou force push. Merge pelo GitHub em 25/12/2026 no commit de merge `e3d45a1`.
- **Escopo final da B.5.** 10 arquivos: `MainActivity.kt`, `ElionChatApi.kt`, `ElionHttpClient.kt`, `ElionApp.kt`, `ChatScreen.kt`, `ChatViewModel.kt`, `PairingViewModel.kt`, `strings.xml`, `ElionHttpClientTest.kt` e `ChatViewModelTest.kt`. 1.310 inserções e 17 exclusões. Sem novas dependências. Backend Python, protocolo e `DeviceIdStore` inalterados.
- **Chat autenticado e idempotência.** Cada mensagem usa um `request_id`; o reenvio explícito preserva `request_id` e bytes; o botão Enviar preserva o `request_id` quando o texto corresponde à mesma mensagem pendente, e uma mensagem nova ou editada recebe outro `request_id`; não há reenvio automático.
- **Proteção contra submissões simultâneas.** A seleção do pendente e a admissão do envio são atômicas; submissões concorrentes geram uma única chamada à API.
- **Isolamento de sessões (histórico do PR #58).** No 401, a tentativa de limpeza do armazenamento (`deviceIdStorage.clear()`) é separada do bloqueio efetivo da sessão em memória: mesmo se `clear()` falhar, a sessão em memória fica bloqueada, o estado é descartado e `resetSession()` não libera o envio; exceções de `clear()` e de `load()` não vazam detalhe. A sessão invalidada permanece bloqueada até um novo pareamento com sucesso. A sessão de chat é vinculada ao `device_id` e à geração do pareamento: a ativação repetida da mesma sessão é idempotente, evento antigo não reativa sessão invalidada, a mesma geração com outro `device_id` é rejeitada, divergência entre a sessão e o armazenamento bloqueia o envio sem chamar a API, e o envio antes da ativação da sessão não chama a API.
- **Validação automatizada da B.5 (HEAD `abe3184`).** Workflow Python verde em push e pull request; workflow Android verde, com testes JVM Android, compilação do APK debug e publicação do APK debug aprovados. A validação foi no GitHub Actions, com dublês e sem serviços reais.
- **Limitação pendente de invalidação local durável (histórico da B.5).** Na entrega do PR #58, se `deviceIdStorage.clear()` falhasse no 401 e o aplicativo fosse reiniciado, o identificador antigo poderia ser recarregado e o chat poderia aparecer. Esse ponto foi tratado pelo PR #60, mantendo as limitações residuais descritas abaixo e na seção 6.
- **Validação operacional em aparelho real: pendente.** Não houve instalação do APK em aparelho real, pareamento contra o servidor real nem uso do chat em aparelho real. A validação automatizada não prova esses comportamentos.
- **Limpeza pós-merge da B.5.** A branch `feat/android-chat-b5` foi excluída, local e remota, depois do merge confirmado do PR #58.
- **Correção de invalidação local da sessão Android (PR #60).** Histórico de commits antes do merge: `aeb27f3`, `6ca28b7`, `f5a73c2` e `2b5615f` (sem amend, rebase ou force push). Merge pelo GitHub em 26/12/2026 no commit de merge `9bbf1d1` (`9bbf1d131389ad3e93f87d3f94887c11457fe7ca`).
- **Escopo final do PR #60.** 9 arquivos (`+1149 / -65`): `MainActivity.kt`, `DeviceIdStorage.kt`, `DeviceIdStore.kt`, `ElionApp.kt`, `ChatViewModel.kt`, `PairingViewModel.kt`, `ElionHttpClientTest.kt`, `ChatViewModelTest.kt` e `PairingViewModelTest.kt`. Sem novas dependências e sem alterações em backend Python, protocolo ou workflows.
- **Garantias implementadas no PR #60.**
  - `DeviceIdStore` compartilhado por processo (`shared(context)`), com marca `session_invalidated`, `commit()` síncrono sob `ioLock` e fallback da marca quando o primeiro `commit()` falha.
  - `stateLock` exclusivo para estado em memória (`uncertain`, `invalidatedInMemory`, `version`, `inFlightSaveDeviceId`), sem gravações em disco sob `stateLock`.
  - `DeviceIdStorage` com contrato explícito `InvalidationPersistenceResult` (`PERSISTED`, `SUPERSEDED`, `FAILED`) e sem implementações padrão; `uncertain` só é limpo por `save()` bem-sucedido e não superado.
  - `load()` revalida versão e estado de confiança após a leitura das preferências (SI-05), descartando leituras concorrentes a um `save()` ainda não confirmado em disco.
  - `save()` mantém `inFlightSaveDeviceId` até a finalização atômica sob `stateLock` (SI-06), com limpeza fail-closed em `finally` caso a finalização não conclua.
  - `ChatViewModel` chama `beginInvalidation(expectedDeviceId)` sincronamente antes do despacho de IO e persiste com `CoroutineStart.UNDISPATCHED` e `NonCancellable + ioDispatcher`, preservando a propagação de `CancellationException` e mantendo `resetSession()`/`onSessionPaired()` bloqueados enquanto `invalidationPending == true`.
  - Quando `beginInvalidation()` lança exceção, há **bloqueio apenas em memória** no `ChatViewModel` (`unauthenticated = true, invalidationPending = false`), sem despacho de persistência incondicional no armazenamento (para evitar sobrescrever uma sessão mais nova sem registro prévio); quando retorna `null` (operação superada), o mesmo bloqueio em memória preserva a nova sessão no armazenamento.
  - `PairingViewModel` não ativa a sessão se `save()` falhar ou lançar exceção, exibindo apenas mensagem estática.
- **Validação automatizada do PR #60.** Pré-merge no SHA `2b5615f`: quatro runs verdes (`Python tests` `51935625290` / `51935618928` e `Android debug APK` `51935625349` / `51935618958`). Pós-merge na `main` em `9bbf1d1`: `Python tests` (`51936504719`) com `1.204` aprovados, `30` ignorados, zero falhas e zero erros de coleta (`1204 passed, 30 skipped in 11.40s`); `Android debug APK` (`51936504730`) com testes JVM, compilação do APK debug e publicação do artefato `elion-debug-apk` aprovados.
- **Limitações residuais do PR #60.** Não há garantia absoluta de invalidação durável em disco: encerramento abrupto do processo antes da confirmação do `commit()` ou falha total de escrita no armazenamento podem manter o `device_id` anterior após reinício, sem garantia de novo 401 do servidor (salvo quando o aparelho foi revogado no servidor). A proteção contra 401 atrasado entre Activities distintas pressupõe unicidade de `device_id` por pareamento (hoje garantida por `uuid4()` em `auth_storage.py`, mas não formalizada no contrato escrito). Detalhes completos na seção 6.
- **Limpeza pós-merge do PR #60.** A branch `fix/android-session-invalidation` foi excluída, local e remota, sem força, após o merge confirmado do PR #60.
- **B.6.1 — Modelo de estados do mascote (PR #62, subetapa de implementação).** Head `fb46486`, merge na `main` em 26/12/2026 no commit `54b694e` (`54b694ec3592dd260a7aa1b3c0e4f6462a16301b`). Escopo de 2 arquivos novos (`MascotState.kt` e `MascotStateTest.kt`), sem novas dependências. Define quatro estados reais (`IDLE`, `SENDING`, `REPLIED`, `ERROR`) derivados deterministicamente do `ChatUiState`, sem temporizadores nem atividade cognitiva fictícia; `unauthenticated` e `invalidationPending` prevalecem sobre `SENDING` e impedem animação contínua. Pré-merge no SHA `fb46486`: `Python tests` (`push` `51999252253` aprovado; `pull_request` `51999265684`: 1.204 aprovados, 30 ignorados, zero falhas, em 12,55s) e `Android debug APK` (`push` `51999252280` / `pull_request` `51999265805`) aprovados. Pós-merge na `main` em `54b694e`: `Python tests` (`52000162999`) e `Android debug APK` (`52000163176`) aprovados. Branch `feat/android-mascot-state-b6-1` excluída (local e remota, sem força).
- **B.6.2 — Interface, tema e acessibilidade do chat (PR #63, subetapa de implementação).** Head `2e4b330`, merge na `main` em 26/12/2026 no commit `fb7556f` (`fb7556f88d0351ab10e225500e2ef6ee374caf2a`). Escopo de 5 arquivos (`ChatScreen.kt`, `ElionMascot.kt`, `Theme.kt`, `strings.xml` e `MascotStateTest.kt`), sem novas dependências. Introduziu paletas clara e escura seguindo `isSystemInDarkTheme()`, evolução visual do `ChatScreen` com preservação dos bloqueios de sessão e callbacks, `clearAndSetSemantics` nas bolhas estáticas, rolagem automática imediata não suspensiva (`requestScrollToItem`) considerando todo o lote recém-adicionado e preservando leitura de mensagens antigas, mascote geométrico temporário no cabeçalho (`40.dp`) e estático no estado vazio (`72.dp`), leitura de `ANIMATOR_DURATION_SCALE` na entrada e em `ON_RESUME` com padrão/fallback conservadores (`0f` / `false`) e remoção dos observadores de ciclo de vida em `DisposableEffect`. Pré-merge no SHA `2e4b330`: `Python tests` (`push` `52002070406` aprovado; `pull_request` `52002086693`: 1.204 aprovados, 30 ignorados, zero falhas, em 11,51s) e `Android debug APK` (`push` `52002070383` / `pull_request` `52002086732`) aprovados. Pós-merge na `main` em `fb7556f`: `Python tests` (`52002705781`) e `Android debug APK` (`52002705727`) aprovados. Branch `feat/android-mascot-ui-b6-2` excluída (local e remota, sem força).
- **B.6.3 — Identidade visual "Cápsula Viva" (PR #64, subetapa de implementação).** Head `32b5dc9`, merge na `main` em 26/12/2026 no commit `5f4cf50` (`5f4cf502e4b909375669906fbbffba37ae343ee6`), que é o commit de referência da implementação concluída da B.6. Escopo de 2 arquivos (`ElionMascot.kt` e `MascotStateTest.kt`), sem novas dependências. Substituiu o mascote geométrico temporário pela identidade visual **Cápsula Viva**, escolhida pelo Lucas, em `Canvas` nativo: silhueta compacta de cápsula arredondada azul (token mais luminoso entre `primary` e `primaryContainer` via `luminance()`), visor frontal escuro, detalhe superior discreto e quatro variações distintas por forma e cor (`IDLE` com olhos circulares, `SENDING` com três barras horizontais com pulso suave, `REPLIED` com olhos arqueados positivos e destaque `tertiary`, `ERROR` com exclamação e destaque `error`). Animação contínua exclusiva de `SENDING` com `animationsEnabled && isResumed`; respeito às configurações do Android e ao ciclo de vida preservados. Pré-merge no SHA `32b5dc9`: `Python tests` (`push` `52004357756` aprovado; `pull_request` `52004371082`: 1.204 aprovados, 30 ignorados, zero falhas, em 14,13s) e `Android debug APK` (`push` `52004357775` / `pull_request` `52004371075`) aprovados. Pós-merge no commit `5f4cf50`: `Python tests` (`52005046081`: `1204 passed, 30 skipped in 11.43s`, zero falhas, confirmados independentemente pelo Sol) e `Android debug APK` (`52005046020`) aprovados. Branch `feat/android-mascot-art-b6-3` excluída (local e remota, sem força).
- **B.6.4 — Fechamento documental da B.6.** Atualização exclusiva de `docs/estado-atual.md` para a versão `0.14`, consolidando B.6.1 a B.6.3, os workflows pré e pós-merge e as pendências/limitações residuais.
- **Próxima etapa.** Com as subetapas de implementação da B.6 (B.6.1 a B.6.3) concluídas em `5f4cf50` e o fechamento documental em B.6.4, a **validação operacional e visual em aparelho Android físico** permanece adiada; conversa com IA real pelo Telegram e prova visível de memória seguem pendentes. Não há plano formal aprovado de **B.7** nem de implementação de **voz**; qualquer etapa nova depende de autorização do Lucas. (Registro histórico: após o PR #60, ainda não havia plano formal aprovado de B.6.)

## 3. Arquivos relevantes
- AGENTS.md
- main.py
- main_telegram.py
- src/elion/core/
- src/elion/interfaces/telegram.py
- src/elion/interfaces/telegram_memory.py
- src/elion/core/context/assembly.py
- src/elion/core/usage/daily_guard.py
- src/elion/core/memory/
- src/elion/core/memory/identity_resolver.py
- src/elion/core/memory/proposals.py
- src/elion/core/memory/authorization_repository.py
- docs/experiencia-memoria.md
- supabase/migrations/20261207170000_create_memory_authorizations.sql
- supabase/migrations/20261112215828_create_elion_identity.sql
- supabase/migrations/20261203090000_create_global_memory_core.sql
- supabase/migrations/20261203214431_secure_elion_identity.sql
- supabase/migrations/20261203221842_secure_global_memory.sql
- supabase/migrations/20261204100000_secure_identity_resolver_role.sql
- supabase/migrations/20261229120000_enforce_memory_invariants.sql (aplicada no remoto em 01/01/2027)
- supabase/migrations/20261230120000_bind_memory_authorization_version.sql (aplicada no remoto em 01/01/2027)
- supabase/drafts/secure_identity_resolver_review.sql
- tests/test_telegram_interface.py
- tests/test_telegram_memory_commands.py
- tests/test_telegram_memory_pg_integration.py
- tests/test_telegram_startup.py
- tests/test_daily_usage_guard.py
- tests/test_telegram_memory_integration.py
- tests/test_memory_a2_integration.py
- tests/test_context_assembly.py
- tests/test_assistant_memory.py
- tests/test_memory_repository.py
- tests/test_memory_repository_operational.py
- tests/test_identity_resolver.py
- tests/test_identity_resolver_operational.py
- tests/test_memory_repository_integration.py
- tests/test_memory_repository_rls.py
- tests/test_memory_versions.py
- tests/test_memory_sources.py
- tests/test_memory_proposals.py
- tests/test_memory_authorization_repository.py
- tests/test_memory_authorization_flow.py
- tests/test_memory_embeddings.py
- tests/test_postgres_client.py
- tests/test_supabase_client.py

## 4. Ambiente e dependências
- Python 3.14.2.
- GitHub Codespaces.
- pytest 9.2.0.
- PostgreSQL 17.12 no laboratório local de integração.
- python-telegram-bot 22.8.
- google-genai.
- openai.
- psycopg.

## 5. Configuração Telegram
- ELION_TELEGRAM_BOT_TOKEN.
- ELION_TELEGRAM_ALLOWED_USERS.
- ELION_PROVIDER.
- ELION_STORAGE_BACKEND.
- ELION_DATABASE_PATH.
- ELION_MEMORY_DATABASE_URL (opcional; sem ela, o assistente roda sem repositório de memória).
- DEEPSEEK_MODEL (obrigatório em `main_telegram.py` quando `ELION_PROVIDER=deepseek`, por exemplo `deepseek-flash`; o padrão do `DeepSeekAIProvider` isolado continua `deepseek-v4-pro`).
- ELION_DAILY_CALL_LIMIT (teto diário de chamadas aos provedores reais no Telegram, padrão `50`).
- ELION_DAILY_TOKEN_LIMIT (teto diário de tokens de entrada e saída, padrão `100000`).
- ELION_USAGE_STATE_PATH (arquivo JSON `0600` do contador diário, padrão `data/elion_usage_daily.json`).
- ELION_AI_INPUT_PRICE_PER_MILLION e ELION_AI_OUTPUT_PRICE_PER_MILLION (opcionais, ambos juntos; sem eles o custo estimado no log fica `null`).

## 6. Limitações atuais
- **Supabase remoto em 01/01/2027:** **9/9 migrations aplicadas** (8ª `20261229120000_enforce_memory_invariants` e 9ª `20261230120000_bind_memory_authorization_version` aplicadas após checklist somente leitura e backup `pg_dump` novo de `424K` / `703` entradas TOC). Verificação pós-aplicação confirmou colunas `target_version_id` e `revocation_confirmation_reference`, triggers `trg_memories_enforce_invariants` e `protect_granted_memory_version` ativos, contagens inalteradas (**1 memória, 1 versão, 0 autorizações, 2 usuários**), RLS forçado nas 7 tabelas e `pgvector` ausente.
- **Backup e limpeza pendentes:** baixar/criptografar o backup novo e decidir a limpeza de roles/identidade/memória de teste seguem pendentes.
- **Fatia 2 (Telegram):** o fluxo de revalidação de memórias `sensitive` após 90 dias ficou fora da Fatia 2 (após vencer, a memória sai de `list_active_memories`, continua visível em `/memorias` como expirada e revogável). A heurística de `credentials` no `/lembrar` é apenas primeira barreira; a trava do motor segue como garantia principal.
- Canal real do Telegram validado em 19/12/2026 com provedor mock; a validação não cobre IA real nem prova visível de memória na resposta.
- **IA real no Telegram (PR #83, 02/01/2027):** a trava de código está pronta (teto diário para provedores reais, fallback mock recebendo só a mensagem atual, log `elion.usage` e `DEEPSEEK_MODEL` explícito no `deepseek`), mas a conversa com IA real **não** está validada: nenhum serviço real foi chamado; faltam a ligação operacional com saldo/chave do DeepSeek e casa contínua do bot, decisão separada do Lucas.
- O isolamento de turnos da D2 vale dentro de um processo com um `SessionManager` compartilhado. O despacho de atualizações do Telegram permanece sequencial.
- Global Memory ainda em desenvolvimento.
- A validação operacional de RLS da consulta de memórias ativas da A1 continua pendente; os testes de integração correspondentes foram ignorados sem as URLs de laboratório.
- A integração da A2 contra PostgreSQL real foi validada em laboratório local pelo PR #22 e contra o Supabase remoto em 19/12/2026, com 13 testes reais aprovados e zero resíduo.
- Conversa com IA real pelo Telegram continua não validada; a trava de código do PR #83 está pronta, e o que falta é a ligação operacional (saldo/chave do DeepSeek e casa contínua do bot), com decisão separada do Lucas. A prova visível da memória na resposta depende de provedor real.
- Sem `ELION_MEMORY_DATABASE_URL`, o assistente roda sem repositório de memória.
- O `MemoryRepository` utiliza a conexão operacional dedicada por `ELION_MEMORY_DATABASE_URL`, com o login `elion_memory_login` e contexto de proprietário configurado por transação.
- Os testes de integração separam operações administrativas de preparação e limpeza, realizadas por `ELION_OPERATIONAL_TEST_ADMIN_URL`, das operações executadas pelo repositório.
- A validação local confirmou persistência, recuperação, versionamento, reutilização de fontes, isolamento entre proprietários, bloqueio de DELETE, bloqueio de transferência de propriedade e TLS ativo.
- A role `elion_test_admin` e sua capacidade de bypass de RLS são exclusivas do laboratório de testes e não devem ser utilizadas pela aplicação.
- O app Android (bloco B) tem validação automatizada na nuvem, com testes JVM e compilação do APK debug. A **validação operacional em aparelho real** (instalação, pareamento contra o servidor real, uso do chat e comportamento real de `SharedPreferencesImpl`) é a **pendência prioritária**.
- A B.5 foi implementada pelo PR #58 (`e3d45a1`) e a invalidação local durável e coordenada da sessão Android foi tratada pelo PR #60 (`9bbf1d1`). Permanecem as seguintes **limitações residuais** (não há garantia absoluta de invalidação durável):
  - Encerramento abrupto do processo antes da confirmação do `commit()` em disco ou falha total de escrita no armazenamento podem manter o `device_id` anterior em disco após reinício, **sem garantia de novo 401 do servidor** (salvo quando o aparelho foi revogado no servidor).
  - A proteção contra `401` atrasado entre Activities distintas no mesmo processo pressupõe unicidade de `device_id` por pareamento (garantida hoje por `uuid4()` em `auth_storage.py`, mas não formalizada como cláusula normativa em `docs/contrato-ponte-android.md`).
  - Os testes unitários Android executam em JVM com `FakeSharedPreferences`, não substituindo validação em aparelho/emulador Android real nem testes operacionais com serviços/bancos reais.
  - Em falha de `save()` após `201 Created` em `/auth/pair`, a sessão não é ativada localmente e eventual `device_id` órfão pode ser revogado via `main_pairing.py`.
  - Quando `beginInvalidation()` lança exceção, há **bloqueio apenas em memória** no `ChatViewModel`, sem persistência incondicional no armazenamento (para evitar sobrescrever uma sessão mais nova sem registro prévio).
- A B.6 foi concluída nas subetapas de implementação B.6.1 (PR #62, `54b694e`), B.6.2 (PR #63, `fb7556f`) e B.6.3 (PR #64, `5f4cf50`), com fechamento documental em B.6.4. (Registro histórico: após o PR #60, ainda não havia plano formal aprovado de B.6.) Permanecem as seguintes limitações e manutenções futuras:
  - **Validação operacional e visual em aparelho Android físico:** adiada.
  - **Risco residual visual da rolagem (B6.2-07):** existe uma janela entre `requestScrollToItem` e a próxima emissão estabilizada do `snapshotFlow` em que um arraste manual para cima poderia manter `wasNearBottom = true` até o próximo evento (sem afirmar duração comprovada de um quadro).
  - **Manutenção futura não bloqueante:** migração de `androidx.compose.ui.platform.LocalLifecycleOwner` (depreciado) em `ElionMascot.kt`.
  - **Bolhas estáticas:** `clearAndSetSemantics` atende às bolhas atuais de texto puro; deverá ser revisitado caso haja seleção de texto ou links clicáveis no futuro.
  - **Ausência de medições reais:** não há medições reais de bateria, desempenho ou memória do aplicativo em aparelho físico.
  - **Próximas frentes:** não há plano formal aprovado de **B.7** nem de implementação de **voz**.
**Registros históricos da auditoria de 05/12/2026:**
- A necessidade das permissões de auditoria continua em análise no laboratório.
- O Identity Resolver foi validado operacionalmente em banco isolado com cinco migrações.
- A validação operacional do Identity Resolver confirmou resolução autorizada, retorno para identidade inexistente, TLS e bloqueio de consulta direta à tabela protegida.
- As credenciais definitivas da aplicação e a validação operacional equivalente no Supabase remoto permanecem pendentes.
- A auditoria completa de segurança do Identity Resolver permanece pendente; o teste operacional não cobre todas as propriedades da função `SECURITY DEFINER`.
- A revisão complementar de privilégios em 05/12/2026 comparou `elion_memory_integration` e `elion_identity_resolver_replay`.
- No replay, a função pertence à role dedicada `elion_identity_resolver`, com SELECT limitado a `user_id`, `provider` e `external_id`.
- No banco de integração, a função pertence ao superusuário `elion_admin` e o login operacional possui privilégio efetivo de SELECT em `elion.user_identities` por herança de privilégios de `elion_backend`.
- Os schemas e as seis tabelas examinadas pertencem a `elion_admin`, superusuário do laboratório, nos dois bancos.
- Não foram encontradas ACLs explícitas de PUBLIC nos objetos examinados; a execução pública do Identity Resolver foi negada nos dois bancos.
- Não foram encontradas ACLs padrão personalizadas nos escopos consultados. A revisão de privilégios efetivos e propriedade ainda possui escopo delimitado.
- pgvector disponível, mas ainda não instalado; busca semântica e híbrida pendentes.
- n8n ainda não integrado.
- Voz e ferramentas externas ainda não implementadas.

## 7. Qualidade e validação

**Última execução completa (02/01/2027, pós-PR #83).** A suíte completa na `main` após o merge do PR #83 (merge `45af2fd`) registrou **1.364 aprovados, 36 ignorados e 0 falhas**. Teste ignorado nunca conta como aprovado e não representa validação operacional.

**Execução anterior (01/01/2027, noite, pós-PR #82).** A suíte completa registrou **1.298 aprovados, 36 ignorados e 0 falhas** após o PR #82 (merge `b1eba37`), que aplicou permissão `0o600` no arquivo SQLite de conversas e o piloto do DeepSeek como executor pelo Command Code com auditoria do Neon.

**Execução anterior (01/01/2027, pós-PR #78).** A suíte completa no codespace registrou **1.296 aprovados, 35 ignorados e 0 falhas** após o merge da Fatia 2 no Telegram (PR #78, `b322f41`), precedida por auditoria independente em 3 rodadas com correções. Teste ignorado nunca conta como aprovado e não representa validação operacional.

**Integração PostgreSQL real em 01/01/2027 (PR #77 e PR #79).** Em PostgreSQL 17 descartável no codespace, com as 9 migrations do repositório aplicadas do zero: **PR #77** (`127e88d`) aprovou `tests/test_memory_a2_integration.py` (**17/17**, 0 falhas); **PR #79** (`8fa61d0`) adicionou `tests/test_telegram_memory_pg_integration.py`, totalizando **26/26 aprovados** somando com A2, incluindo verificação direta de RLS como `elion_backend` sem filtro de `owner_id`.

**Aplicação no Supabase remoto em 01/01/2027 (9/9 migrations).** Por ordem do Lucas, após checklist somente leitura e backup `pg_dump` novo (`424K`, `703` entradas TOC), as migrations #8 (`20261229120000_enforce_memory_invariants`) e #9 (`20261230120000_bind_memory_authorization_version`) foram aplicadas no remoto. Verificação pós-aplicação confirmou: 9 migrations registradas, colunas `target_version_id` e `revocation_confirmation_reference` presentes, triggers `trg_memories_enforce_invariants` e `protect_granted_memory_version` ativos, contagens inalteradas (**1 memória, 1 versão, 0 autorizações, 2 usuários**), RLS forçado nas 7 tabelas e `pgvector` ausente. Baixar/criptografar o backup e limpar roles/identidade/memória de teste seguem pendentes.

**Execução anterior (26/12/2026, pós-B.6.3 / PR #64).** A suíte sem banco registrou 1.204 aprovados, 30 ignorados e zero falhas (`1204 passed, 30 skipped in 11.43s`) em 26/12/2026, no commit de referência `5f4cf50`, após o merge do PR #64 (B.6.3), executada no GitHub Actions pelo workflow Python (`52005046081`) e confirmada independentemente pelo Sol. A execução não configurou as URLs dos bancos de laboratório. Teste ignorado nunca conta como aprovado e não representa validação operacional.

**Execução anterior (26/12/2026, pós-PR #60).** A suíte sem banco registrou 1.204 aprovados, 30 ignorados, zero falhas e zero erros de coleta (`1204 passed, 30 skipped in 11.40s`) em 26/12/2026, na `main` em `9bbf1d1`, após o merge do PR #60, executada no GitHub Actions pelo workflow Python (`51936504719`). A execução não configurou as URLs dos bancos de laboratório. Teste ignorado nunca conta como aprovado e não representa validação operacional.

**Execução anterior (25/12/2026, pós-B.5).** A suíte sem banco registrou 1.204 aprovados, 30 ignorados, zero falhas e zero erros de coleta em 25/12/2026, na `main` em `e3d45a1`, após o merge do PR #58 (B.5), executada no GitHub Actions pelo workflow Python. A execução não configurou as URLs dos bancos de laboratório. Teste ignorado nunca conta como aprovado e não representa validação operacional.

**Execução anterior (25/12/2026, pós-B.4).** A suíte sem banco registrou 1.204 aprovados, 30 ignorados, zero falhas e zero erros de coleta em 25/12/2026, na `main` em `8a1c3fa`, após o PR #55, executada no GitHub Actions pelo workflow Python do PR #56. A execução não configurou as URLs dos bancos de laboratório. Teste ignorado nunca conta como aprovado e não representa validação operacional.

**Validação Android em 26/12/2026 (pós-B.6.3 / PR #64).** No commit de referência `5f4cf50`, o workflow Android (`52005046020`) aprovou os testes JVM Android (`testDebugUnitTest`), a compilação do APK debug (`assembleDebug`) e a publicação do artefato `elion-debug-apk` no GitHub Actions. Os workflows pós-merge anteriores de B.6.2 (`fb7556f`: Python `52002705781`, Android `52002705727`) e B.6.1 (`54b694e`: Python `52000162999`, Android `52000163176`) também foram aprovados. É validação automatizada; a validação operacional e visual em aparelho Android físico permanece adiada, e não há medições reais de bateria, desempenho ou memória.

**Validação Android anterior (26/12/2026, pós-PR #60).** No commit `9bbf1d1`, na `main` após o merge do PR #60, o workflow Android (`51936504730`) aprovou os testes JVM Android (`testDebugUnitTest`), a compilação do APK debug (`assembleDebug`) e a publicação do artefato `elion-debug-apk` no GitHub Actions. O workflow Python (`51936504719`) também passou no mesmo commit. Essa é validação automatizada com dublês (`FakeSharedPreferences`); a validação operacional em aparelho real é a pendência prioritária.

**Validação Android anterior (25/12/2026, B.5).** No commit `e3d45a1`, na `main` após o merge do PR #58 (B.5), o workflow Android aprovou os testes JVM Android (`testDebugUnitTest`), a compilação do APK debug (`assembleDebug`) e a publicação do artefato `elion-debug-apk` no GitHub Actions. O workflow Python também passou no mesmo commit. Essa é validação automatizada; a validação operacional em aparelho real está pendente.

**Validação Android anterior (25/12/2026, B.4).** No commit `1b11d8a`, os testes JVM Android (`testDebugUnitTest`), a compilação do APK debug (`assembleDebug`) e a publicação do artefato `elion-debug-apk` foram aprovados no GitHub Actions.

**Execução anterior (22/12/2026, pós-A.6).** A suíte sem banco registrou 1.204 aprovados, 30 ignorados e 0 falhas em 22/12/2026, na `main` em `14f618b`, após o PR #50. Teste ignorado nunca conta como aprovado.

**Execução anterior (22/12/2026, pós-A.5.2).** A suíte sem banco registrou 1.197 aprovados, 27 ignorados e 0 falhas em 22/12/2026, na `main` em `d0017ee`. Teste ignorado nunca conta como aprovado.

**Execução anterior (21/12/2026, pós-A.5.1).** A suíte sem banco registrou 1.172 aprovados, 27 ignorados e 0 falhas em 21/12/2026, na `main` em `b36e094`. Teste ignorado nunca conta como aprovado.

**Execução anterior (21/12/2026, pós-A.4.4).** A suíte sem banco registrou 1.158 aprovados, 27 ignorados e 0 falhas em 21/12/2026, na `main` em `44fb3b4`. Teste ignorado nunca conta como aprovado.

**Execução anterior (21/12/2026, pós-A.4.3).** A suíte sem banco registrou 1.151 aprovados, 27 ignorados e 0 falhas em 21/12/2026, na `main` em `9e68156`. Teste ignorado nunca conta como aprovado.

**Execução anterior (20/12/2026).** A suíte sem banco registrou 1028 aprovados, 27 ignorados e 0 falhas em 20/12/2026. Teste ignorado nunca conta como aprovado.

**Fechamento anterior.** Suíte sem variáveis de banco em 19/12/2026, no fechamento da D2 incorporada à `main` em `7e54dae` pelo PR #31. Foram 984 aprovados, 27 ignorados e 0 falhas. Os 27 ignorados incluem os 14 testes operacionais ou de integração anteriores e os 13 da A2, pulados pela ausência das URLs do laboratório. Entre eles está o teste de integração de `list_active_memories` da A1.1. Teste ignorado nunca conta como aprovado. Os 13 testes reais da A2 foram aprovados em execuções separadas contra o laboratório local e o Supabase remoto.

**Validação do Supabase remoto em 19/12/2026.** Foram aplicadas 7 de 7 migrations e aprovados 13 testes reais da A2, com limpeza e zero resíduo. Outros testes reais ainda não foram executados contra o remoto. A restauração do backup foi confirmada em laboratório local. Os acessos temporários de teste e a proteção das cópias do backup seguem pendentes de decisão do Lucas. Os detalhes ficam fora deste repositório público. A seção 2.3 registra a auditoria inicial de catálogo e os limites da validação de RLS.

**Validação real do Telegram (19/12/2026):** bot novo `@Elion2lucasbot` criado porque o bot antigo está em outro número ainda não recuperado; Etapa 1 com provedor mock sem banco e resposta de identidade não validada; Etapa 2 com identidade real cadastrada no Supabase remoto e resolvida pelo login operacional, com resposta simulada; Etapa 3 com memória ativa de teste do dono e consulta de memória no remoto sem erro no log, com RLS do login operacional, sem exibição da memória pelo mock; Etapa 4 com fallback validado sem URL de memória e com URL inválida, resposta normal nos dois casos. Conversa com IA real pelo Telegram continua não validada; a prova visível da memória na resposta depende de provedor real, decisão separada. Essas etapas não representam validação operacional de RLS da A1, que continua pendente.

**Marcos datados na main:**
- 13/12/2026, após o PR #1 (merge commit 5fa3fdf): 760 aprovados, 13 ignorados, 0 falhas.
- 14/12/2026, após o PR #3 (A5, squash commit 3fa12e9): 779 aprovados, 13 ignorados, 0 falhas.
- 14/12/2026, após o PR #4 (A6, squash commit 680f904): 780 aprovados, 13 ignorados, 0 falhas.
- 15/12/2026, após o PR #6 (A7, squash commit 077efe3): 784 aprovados, 13 ignorados, 0 falhas.
- 17/12/2026, após o PR #8 (A8, squash commit 053e3b0): 798 aprovados, 13 ignorados, 0 falhas.
- 17/12/2026, após o PR #10 (A9, squash commit 886f765): 816 aprovados, 13 ignorados, 0 falhas.
- 17/12/2026, após o PR #12 (A1.1, squash commit c4c6e7d): 824 aprovados, 14 ignorados, 0 falhas.
- 17/12/2026, após o PR #13 (A1.2, squash commit fa9572a): 845 aprovados, 14 ignorados, 0 falhas.
- 17/12/2026, após o PR #14 (A1.3, squash commit 6c3d933): 856 aprovados, 14 ignorados, 0 falhas.
- 17/12/2026, após o PR #15 (A1.4, squash commit 7b35e22): 859 aprovados, 14 ignorados, 0 falhas.
- 18/12/2026, após o PR #22 (merge b9d382d): suíte sem banco com 961 aprovados, 27 ignorados, 0 falhas; 13 testes reais da A2 aprovados contra o laboratório local com zero resíduo.
- 19/12/2026, após o PR #24 (squash commit dbd1a2f): suíte sem banco com 961 aprovados, 27 ignorados, 0 falhas.

**Execução anterior:** 760 testes aprovados, 13 ignorados (skipped) e 0 falhas em 13/12/2026, na branch piloto-vibe-code, antes do merge, em 9,26 segundos. Os 13 testes ignorados são operacionais/de integração de memória e do Identity Resolver, pulados porque `ELION_BACKEND_DATABASE_URL`, `ELION_OPERATIONAL_TEST_ADMIN_URL` e `ELION_MEMORY_DATABASE_URL` não estavam configuradas nesta execução; essas áreas não foram modificadas pelos 8 commits da branch, e a ausência de ambiente de laboratório não representa validação operacional bem-sucedida delas.

**Execução anterior (histórico):** 720 testes aprovados e 1 ignorado em 09/12/2026, em 8,56 segundos. O teste ignorado foi o teste operacional do Identity Resolver, devido à ausência de `ELION_BACKEND_DATABASE_URL`.

**Consolidação integrada à main pelo PR #1 em 13/12/2026:**
- Branch de origem: piloto-vibe-code.
- Merge commit 5fa3fdf.
- Oito commits auditados: sete tarefas e o commit da documentação v0.10 (`399f7d2`).
- Alterações restritas às sete tarefas descritas na seção 2.6 e à atualização da documentação de estado atual.

**Integrações na main após o PR #1:**
- PR #2, em 13/12/2026, merge commit a3e4ea6: entrada do `AGENTS.md` na main (68 linhas).
- PR #3, em 14/12/2026, squash commit 3fa12e9: A5, validações de `UUID` no `MemoryRepository`; suíte com 779 aprovados, 13 ignorados, 0 falhas.
- PR #4, em 14/12/2026, squash commit 680f904: A6, `PENDING` rejeita `confirmation_reference`; suíte com 780 aprovados, 13 ignorados, 0 falhas.
- PR #5, em 14/12/2026, squash commit 9c5e0f9: atualização desta documentação após A5 e A6.
- PR #6, em 15/12/2026, squash commit 077efe3: A7, consistência do `ModelRouter` (`select_by_cost` e `select_by_score`); suíte com 784 aprovados, 13 ignorados, 0 falhas.
- PR #7, em 15/12/2026, squash commit 2d8d665: atualização desta documentação após a A7.
- PR #8, em 17/12/2026, squash commit 053e3b0: A8, alinhamento do contrato de `BaseAIProvider.generate_conversation` e mapeamento de erros genéricos do DeepSeek; suíte com 798 aprovados, 13 ignorados, 0 falhas.
- PR #9, em 17/12/2026, squash commit b71314b: atualização desta documentação após a A8 e da regra de commit/push do `AGENTS.md`.
- PR #10, em 17/12/2026, squash commit 886f765: A9, normalização e validação de `provider_id` no `PricingRegistry`; suíte com 816 aprovados, 13 ignorados, 0 falhas.
- PR #11, em 17/12/2026, squash commit 6baca6f: atualização desta documentação após a A9.
- PR #12, em 17/12/2026, squash commit c4c6e7d: A1.1, consulta de memórias ativas no `MemoryRepository`; suíte com 824 aprovados, 14 ignorados, 0 falhas.
- PR #13, em 17/12/2026, squash commit fa9572a: A1.2, bloco de memórias no `ContextAssembly`; suíte com 845 aprovados, 14 ignorados, 0 falhas.
- PR #14, em 17/12/2026, squash commit 6c3d933: A1.3, consulta e injeção de memórias no `ElionAssistant`; suíte com 856 aprovados, 14 ignorados, 0 falhas.
- PR #15, em 17/12/2026, squash commit 7b35e22: A1.4, ligação com Telegram e inicialização; suíte com 859 aprovados, 14 ignorados, 0 falhas.
- PR #16, em 17/12/2026, squash commit a598f2c: atualização desta documentação após a A1.
- PR #17, em 18/12/2026, squash commit 8a07c23: A2.1, barreira de persistência em `save_memory()`; suíte com 869 aprovados, 14 ignorados, 0 falhas.
- PR #18, em 18/12/2026, squash commit b80f763: A2.2, serviço de proposta pendente; suíte com 883 aprovados, 14 ignorados, 0 falhas.
- PR #19, em 18/12/2026, squash commit fda7c78: A2.3, transições da autorização; suíte com 899 aprovados, 14 ignorados, 0 falhas.
- PR #20, em 18/12/2026, squash commit 0241880: A2.4, ativação condicionada; suíte com 961 aprovados, 14 ignorados, 0 falhas.
- PR #22, em 18/12/2026, merge b9d382d: testes reais da A2 em PostgreSQL local; suíte sem banco com 961 aprovados, 27 ignorados, 0 falhas; 13 testes reais aprovados contra o laboratório local com zero resíduo.
- PR #24, em 19/12/2026, squash commit dbd1a2f: nomes de roles dos testes lidos por variável de ambiente; suíte sem banco com 961 aprovados, 27 ignorados, 0 falhas.

**Testes específicos do MemoryRepository:** 10 testes de integração e 1 teste operacional aprovados em 09/12/2026.

**Ambientes recentes de validação:** `elion_memory_test` para o Memory Repository e `elion_identity_resolver_replay` e `elion_audit` para validações anteriores do Identity Resolver, em PostgreSQL local.

**Verificações complementares (execução de 09/12/2026):**
- Isolamento RLS entre proprietários.
- Rollback de operações com falha.
- Limpeza dos registros temporários.
- Ausência de triggers temporários.
- `git diff --check` sem erros.
- Conexão real pelo cliente PostgreSQL do ELION com TLS confirmado.
- Teste operacional do Memory Repository realizado com `elion_memory_login`, separado do acesso administrativo utilizado na preparação e limpeza dos testes.
- Teste operacional do Identity Resolver realizado em banco separado com as cinco migrações aplicadas.
- Bloqueio de acesso direto à tabela de identidades confirmado para o login operacional.

**Histórico anterior:** 693 testes aprovados em 03/12/2026.

**Commit da implementação do histórico de versões:** cc7e102.

**Commit dos testes de rollback e limpeza do contexto transacional:** 782b282.

Os testes automatizados não substituem validações de serviços externos, auditorias de segurança ou testes operacionais com as credenciais definitivas da aplicação.

## 8. Próximas etapas
1. Auditar os privilégios efetivos de `elion_backend` e a associação de `elion_memory_login`, considerando `INHERIT=false`, `SET=true` e o princípio do menor privilégio.
2. Revisar as propriedades de segurança da função `SECURITY DEFINER` do Identity Resolver.
3. Planejar as validações operacionais remotas pendentes, incluindo RLS da consulta da A1.
4. Planejar a instalação do pgvector e implementar a busca semântica.
5. Concluir a ligação operacional da IA real no Telegram (saldo/chave do DeepSeek e casa contínua do bot, decisão separada do Lucas) e então validar a conversa com IA real e a prova visível de memória na resposta; a trava de código do PR #83 já está pronta.
6. Evoluir a integração do Pense Bem e das automações.

**Fila em 02/01/2027 (pós-PR #82 e PR #83)**

- **Concluído em 01/01/2027 (noite):** PR #82 (merge `b1eba37`): permissão `0o600` no arquivo SQLite de conversas e piloto do DeepSeek como executor pelo Command Code com auditoria do Neon; suíte então com **1.298 aprovados, 36 ignorados e 0 falhas**.
- **Concluído em 02/01/2027:** PR #83 (commits `9e74cc0` e `c011f77`, merge `45af2fd`): trava de código de IA real no Telegram para qualquer provedor real (`deepseek`, `gemini`), teto diário padrão de 50 chamadas/100.000 tokens configurável por ambiente, contador JSON local `0600` persistente a reinício, fallback mock com aviso claro recebendo só a mensagem atual (sem histórico, sem memórias e sem rodapé), log `elion.usage` sem conteúdo da conversa, custo `null` sem preços por ambiente e `DEEPSEEK_MODEL` explícito obrigatório no Telegram com `deepseek` (sem mudar o padrão Pro do provider isolado); auditoria do Neon reprovou a primeira versão por vazamento de contexto ao fallback e a reauditoria aprovou as correções; suíte na `main` com **1.364 aprovados, 36 ignorados e 0 falhas**; branch apagada local e remotamente.
- **Agora (decisões e ligações operacionais pendentes reais):**
  - Ligação operacional da IA real no Telegram: saldo/chave do DeepSeek e casa contínua do bot, com decisão separada do Lucas. A trava de código está pronta; nenhum serviço real foi chamado e a conversa com IA real NÃO está validada.
  - Prova visível de memória em uso real (não validada por mock).
  - Baixar/criptografar o backup `pg_dump` novo (`424K`, `703` entradas TOC).
  - Limpeza de roles/identidade/memória de teste.
  - RLS operacional da consulta de memórias ativas da A1.
- **Depois:**
  - Validação operacional e visual em aparelho Android físico, `AndroidKeyStore` e TLS (adiada).
  - Fluxo de revalidação de memórias `sensitive` expiradas (90 dias) e interface de memória no app/HTTP (fora da Fatia 2).
- **Estacionado (sem plano/aprovação própria):**
  - Bloco C de **voz**, com aprovação própria.
  - Demais itens e limitações residuais anteriores preservados abaixo.

**Fila em 01/01/2027 (pós-aplicação remota 9/9 migrations)**

- **Concluído em 01/01/2027:** PR #76 (`ad78e51`, Fatia 1 da experiência de memória), PR #77 (`127e88d`, setup dos testes de integração A2, 17/17 no PostgreSQL 17 descartável), PR #78 (`b322f41`, Fatia 2 no Telegram com 1.296 aprovados / 35 ignorados / 0 falhas no codespace), PR #79 (`8fa61d0`, integração PostgreSQL real da Fatia 2, 26/26 somando com A2 e RLS direto como `elion_backend`), PR #80 (`cda479c`, atualização documental pré-aplicação) e **aplicação das migrations #8 e #9 no Supabase remoto (9/9 registradas)** após checklist somente leitura e backup `pg_dump` novo (`424K`, `703` entradas TOC), com colunas, triggers, contagens (`1 memória, 1 versão, 0 autorizações, 2 usuários`) e RLS forçado nas 7 tabelas verificados (`pgvector` ausente).
- **Agora (decisões e validações pendentes reais):**
  - Baixar/criptografar o backup `pg_dump` novo (`424K`, `703` entradas TOC).
  - Limpeza de roles/identidade/memória de teste.
  - Conversa com IA real pelo Telegram/app, com aprovação separada de provedor real.
  - Prova visível de memória em uso real (não validada por mock).
- **Depois:**
  - Validação operacional e visual em aparelho Android físico, `AndroidKeyStore` e TLS (adiada).
  - Fluxo de revalidação de memórias `sensitive` expiradas (90 dias) e interface de memória no app/HTTP (fora da Fatia 2).
- **Estacionado (sem plano/aprovação própria):**
  - Bloco C de **voz**, com aprovação própria.
  - Demais itens e limitações residuais anteriores preservados abaixo.

**Histórico da fila em 26/12/2026 (fechamento documental da B.6 / B.6.4)**

- Subetapas de implementação do bloco B concluídas até a B.6.3: B.1 (PR #52, `8c80bc8`), B.2 (PR #53, `92ca99a`), B.3 (PR #54, `c28a94f`), B.4 (PR #55, `8a1c3fa`), B.5 (PR #58, `e3d45a1`), correção da invalidação local (PR #60, `9bbf1d1`), B.6.1 (PR #62, `54b694e`), B.6.2 (PR #63, `fb7556f`) e B.6.3 (PR #64, `5f4cf50`, commit de referência da implementação concluída). A B.6.4 realiza este fechamento documental.
- Branches `feat/android-mascot-state-b6-1`, `feat/android-mascot-ui-b6-2` e `feat/android-mascot-art-b6-3` excluídas (local e remota, sem força) após os merges confirmados.
- **Pendências preservadas:** validação operacional e visual em aparelho Android físico (adiada); conversa com IA real pelo Telegram e prova visível de memória; limitações residuais do PR #60; risco residual visual da rolagem (B6.2-07, sem afirmar duração comprovada de um quadro); manutenção futura de `LocalLifecycleOwner` (depreciado); revisão futura de `clearAndSetSemantics` caso as bolhas deixem de ser texto estático; ausência de medições reais de bateria, desempenho e memória do aplicativo.
- Não há plano formal aprovado de **B.7** nem de implementação de **voz**; qualquer nova etapa depende de autorização do Lucas.
- Demais itens da fila anterior permanecem como estavam.

**Histórico da fila em 26/12/2026 (pós-PR #60)**

- Bloco B concluído até a B.5 com correção de invalidação local da sessão Android: B.1 (PR #52, `8c80bc8`), B.2 (PR #53, `92ca99a`), B.3 (PR #54, `c28a94f`), B.4 (PR #55, `8a1c3fa`), B.5 (PR #58, `e3d45a1`) e correção da invalidação local (PR #60, merge commit `9bbf1d1`). A `main` está em `9bbf1d1`.
- Branch `fix/android-session-invalidation` excluída (local e remota, sem força) após o merge confirmado do PR #60.
- **Próxima pendência prioritária:** validação operacional em aparelho real (instalação do APK, pareamento contra o servidor real, uso do chat e comportamento real de `SharedPreferencesImpl`).
- Limitações residuais do PR #60 (sem garantia absoluta de invalidação durável em disco e demais pontos) registradas na seção 6.
- Não há plano formal aprovado de B.6; a definição e o Plan dependem de autorização do Lucas. Nada de B.6, mascote ou voz está implementado.
- Demais itens da fila anterior permanecem como estavam.

**Histórico da fila em 25/12/2026 (pós-B.5)**

- Bloco B concluído até a B.5: B.1 (PR #52, `8c80bc8`), B.2 (PR #53, `92ca99a`), B.3 (PR #54, `c28a94f`), B.4 (PR #55, `8a1c3fa`) e B.5 (PR #58, merge commit `e3d45a1`). A `main` está em `e3d45a1`.
- Branch `feat/android-chat-b5` excluída após o merge confirmado do PR #58.
- Pendências abertas da B.5: validação operacional em aparelho real e invalidação local durável quando `clear()` do `device_id` falha.
- Próxima etapa conforme o planejamento existente: a fila histórica de 19/12/2026 previa, depois do chat, chat mínimo com mascote e, depois, voz. Não há plano formal aprovado de B.6; a definição e o Plan dependem de autorização do Lucas. Nada de B.6, mascote ou voz está implementado.
- Demais itens da fila anterior permanecem como estavam.

**Histórico da fila em 25/12/2026 (até a B.4)**

- Bloco B concluído até a B.4: B.1 (PR #52, `8c80bc8`), B.2 (PR #53, `92ca99a`), B.3 (PR #54, `c28a94f`) e B.4 (PR #55, `8a1c3fa`).
- CI Python integrada pelo PR #56 (`5536cb5`). A `main` está em `8a1c3fa`.
- Próxima etapa planejada naquele momento: B.5 — chat autenticado com idempotência, ainda não implementada; concluída depois pelo PR #58.
- Validação operacional em aparelho real continua pendente.
- Demais itens da fila anterior permanecem como estavam.

**Fila em 22/12/2026**

- A.5 concluída: A.5.1 (PR #46, `b36e094`) e A.5.2 (PR #48, `d0017ee`).
- A.6 concluída no PR #50 (`14f618b`). Bloco A da ponte fechado.
- Fila seguinte: bloco B, app Android mínimo de chat, começando pelo Plan.

**Histórico da fila em 21/12/2026**

- A.5.1 concluída no PR #46 (`b36e094`). A.5.2, timeout do provedor, era a próxima.

**Histórico da fila em 20/12/2026**

- A.3.3 estava aberta para implementar as rotas HTTP de autenticação do app Android (concluída no PR #39).

**Histórico da fila pós-D2 em 19/12/2026**
- A7 concluída em 15/12/2026 pelo PR #6 (squash commit 077efe3).
- A8 concluída em 17/12/2026 pelo PR #8 (squash commit 053e3b0).
- A9 concluída em 17/12/2026 pelo PR #10 (squash commit 886f765).
- A1 concluída em 17/12/2026 nas quatro etapas: A1.1 (PR #12, squash commit c4c6e7d), A1.2 (PR #13, squash commit fa9572a), A1.3 (PR #14, squash commit 6c3d933) e A1.4 (PR #15, squash commit 7b35e22).
- A2 concluída em 18/12/2026 nas quatro etapas: A2.1 (PR #17, squash commit 8a07c23), A2.2 (PR #18, squash commit b80f763), A2.3 (PR #19, squash commit fda7c78) e A2.4 (PR #20, squash commit 0241880).
- Supabase remoto validado em 19/12/2026 com 7 de 7 migrations, restauração do backup em laboratório local e 13 testes reais da A2 aprovados no remoto com limpeza e zero resíduo. A seção 2.3 registra a auditoria inicial e as limitações da validação de RLS.
- Telegram real validado com provedor mock em 19/12/2026 nas etapas 1 a 4, sem conversa com IA real e sem prova visível de memória.
- Com a D2 concluída, a fila de 19/12/2026 previa a ponte do app Android, seguida de chat mínimo com mascote e, depois, voz. As chaves de API ficam exclusivamente no servidor.
- A2.5 (nova versão e interface explícita) só com aprovação separada.

**Evidência complementar sobre associação de roles em 05/12/2026:**
- A auditoria verificou o uso do acesso de teste no laboratório e a ausência de referências à conta no código, nos testes e nas migrações.
- Sua necessidade operacional não foi demonstrada; a configuração foi preservada, sem alteração de permissões.

- A auditoria confirmou a associação de permissões no ambiente de teste.
- Os testes operacionais do Memory Repository e do Identity Resolver foram aprovados sem uso explícito de `SET ROLE`.
- A necessidade das permissões no segundo ambiente PostgreSQL permanece em investigação.
- Nenhuma permissão ou associação foi alterada.
- Detalhes e limitações registrados na seção 4.9 de `docs/auditoria-identity-resolver.md`.

## 9. Regra de atualização

Funcionalidades planejadas não deverão ser apresentadas como implementadas.

Resultados de testes deverão identificar o ambiente utilizado, o escopo validado e as limitações existentes.

Validações funcionais, operacionais e de segurança deverão ser documentadas separadamente.
