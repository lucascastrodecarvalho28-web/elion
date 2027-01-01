# Experiência de Memória Confiável do ELION

**Versão:** 1.0 (desenho aprovado)
**Data:** 30/12/2026
**Status:** Desenho aprovado pelo Lucas; **Fatia 1 (PR #76, `ad78e51`), correção de setup A2 (PR #77, `127e88d`), Fatia 2 no Telegram (PR #78, `b322f41`) e integração PostgreSQL real da Fatia 2 (PR #79, `8fa61d0`) mergeadas na `main`**. Em **01/01/2027**, as migrations **#8 e #9 foram aplicadas no Supabase remoto** (9/9 registradas) após checklist somente leitura e backup `pg_dump` novo (`424K`, `703` entradas TOC), com colunas, triggers, contagens (`1 memória, 1 versão, 0 autorizações, 2 usuários`) e RLS forçado nas 7 tabelas verificados (`pgvector` ausente). Baixar/criptografar o backup, limpeza de roles/identidade/memória de teste e etapas futuras (revalidação de `sensitive` expirada, interface HTTP/Android, extração automática, `pgvector` e `DELETE` físico) seguem pendentes.
**Base de referência:** `main` em `a389c77797b1dd4afbd129fd203e943d8a1f142f`.

---

## 1. Objetivo

Definir como o usuário **vê, confirma, acompanha e revoga** o que o ELION lembra na Memória Global, aproveitando integralmente o motor já implementado e registrando de forma honesta o que ainda precisa ser adicionado no motor e na interface.

---

## 2. Estado real do motor vs. lacunas para a experiência

### Já existe hoje (não redesenhar)

- **Ciclo de vida e estados** (`src/elion/core/memory/enums.py`): `pending`, `active`, `superseded`, `archived`, `expired`, `deleted`.
- **Classificação completa** (`src/elion/core/memory/enums.py`): `MemoryCategory` (9 categorias), `InformationNature` (`explicit`, `inferred`, `recurring`) e `SensitivityLevel` (`common`, `personal`, `sensitive`, `credentials`).
- **Proposta sempre pendente** (`src/elion/core/memory/proposals.py`): `MemoryProposalService.propose(...)` cria `Memory` (`pending`), versão 1 e fonte do mesmo `owner_id`; exige `MemoryGovernance.evaluate()` retornando `CONFIRMATION_REQUIRED`; rejeita `credentials`.
- **Governança conservadora** (`src/elion/core/memory/governance.py`): promoção automática desligada (`automatic_promotion_enabled: bool = False`); `credentials` sempre `REJECTED`.
- **Autorizações** (`src/elion/core/memory/authorizations.py`, `authorization_repository.py`): `save_authorization` (só `pending`), `grant_authorization`, `deny_authorization`, `expire_authorization` e `get_authorization`, exigindo `confirmation_reference` não vazia para `granted` e `denied`.
- **Transições no repositório** (`src/elion/core/memory/repository.py`): `activate_memory`, `archive_memory` e `expire_memory` (todas só a partir de `pending`, em transação com `FOR UPDATE`).
- **Versionamento restrito a `pending`** (`src/elion/core/memory/repository.py`): `add_version` rejeita qualquer memória fora de `pending` (PR #69). `get_memory_versions` e `get_memory_version` já existem.
- **Consulta de ativas** (`src/elion/core/memory/repository.py`): `list_active_memories(owner_id)` retorna ativas válidas, excluindo `credentials`, com versão atual e `source_ids`.
- **Invariantes no banco (aplicadas no Supabase remoto em 01/01/2027)** (`supabase/migrations/20261229120000_enforce_memory_invariants.sql`): `CHECK (sensitivity <> 'credentials')`, proíbe `INSERT` direto como `active`, proíbe retorno para `pending`, bloqueia troca de `current_version_id` fora de `pending` ou na ativação e exige autorização `save`/`granted` não expirada.

### Lacunas reais a fechar para sustentar esta experiência

1. **Sem revogação de memória já `active`:** `archive_memory` e `expire_memory` só aceitam `status = 'pending'`; não existe `revoke_memory` nem `revoke_authorization` em `MemoryAuthorizationRepository`.
2. **Sem listagem de pendentes / origem legível:** não há `list_pending_memories` (ou listagem por status), e `list_active_memories` devolve apenas `source_ids` (sem `JOIN` para `source_type` / `source_reference` / `description`).
3. **Janela `grant → activate` aberta:** `elion.memory_authorizations` não referencia `version_id` (apenas `resource_id = memory_id`), permitindo teoricamente trocar o conteúdo via `add_version` enquanto `pending` entre `grant_authorization` e `activate_memory`.
4. **Sem rastro de quais memórias foram usadas num turno:** `ContextAssembly` e `ElionAssistant.process_message_result` não expõem os IDs das memórias efetivamente injetadas no contexto.
5. **Sem comandos/telas de memória** no Telegram nem na ponte HTTP/app Android.
6. **`confirmation_reference` é texto livre** (sem formato estruturado obrigatório).

---

## 3. Decisões aprovadas pelo Lucas (30/12/2026)

| # | Tema | Decisão aprovada |
|---|---|---|
| 1 | Canal da primeira fatia | **Telegram primeiro** (ponte HTTP e app Android ficam para etapa posterior). |
| 2 | Fechamento da janela `grant → activate` | **Migration #9 com `target_version_id`** em `elion.memory_authorizations` (garantia no banco e na aplicação). |
| 3 | Revogação na v1 | **Desativar** (`archived` + autorização `revoked`, preservando histórico e auditoria). Apagamento físico (`DELETE`) fica para evolução separada. |
| 4 | Memória `sensitive` | Confirmação reforçada com frase exata **`SIM, SALVAR`**, **uso normal** após confirmada e **revalidação obrigatória em 90 dias** (`valid_until`). Revogação de `sensitive` exige **`SIM, EXCLUIR`**. `credentials` continua rejeitada sempre, sem exceção. |
| 5 | Transparência por resposta | **Rodapé discreto** apenas quando pelo menos uma memória entrar no contexto, exibindo os IDs curtos. |
| 6 | Persistência do desenho | Salvar neste arquivo (`docs/experiencia-memoria.md`), em branch e PR exclusivamente de documentação. |

---

## 4. Fluxos desenhados

### 4.1 Proposta de memória

Toda proposta (explícita na v1, ex.: `/lembrar <texto>`) nasce **sempre `pending`**. O usuário vê:

- **Identificador curto** (primeiros 8 caracteres de `memory_id`) e número da versão (`v1`).
- **Conteúdo literal** exato que será salvo (nunca resumido silenciosamente).
- **Origem:** tipo (`conversation`, `user_instruction`, `external_content`, `system_event`) + canal/referência legível de `MemorySource`.
- **Classificação:** categoria funcional + natureza (`Declarada por você` / `Inferida` / `Recorrente`).
- **Sensibilidade:** selo claro (`Comum`, `Pessoal` ou `Sensível`).
- **Validade:** `Sem prazo` (padrão para `common`/`personal`) ou data de revalidação de 90 dias (obrigatória para `sensitive`).
- **Consequência explícita das 3 ações:**
  - **Confirmar:** ativa exatamente a versão exibida (`vN`) e passa a usá-la em respostas futuras.
  - **Recusar:** nega a autorização e arquiva a proposta (`archived`).
  - **Ignorar:** mantém a proposta `pending` e fora do contexto. **Ignorar nunca vira confirmação.** Após expirar o prazo da autorização pendente (ex.: 24 h), ela vira `expired`.

Exemplo fictício de exibição:

> **Proposta de memória (`a1b2c3d4 · v1`)**
> **Conteúdo:** "Prefere respostas curtas e em tópicos."
> **Origem:** Conversa no Telegram (30/12/2026)
> **Tipo:** Preferência · Declarada por você · **Sensibilidade:** Comum
> **Validade:** Sem prazo
> Confirmar ativa esta versão exata. Recusar arquiva. Ignorar mantém pendente (nunca confirma).

### 4.2 Confirmação explícita e fechamento da janela `grant → activate`

- **Canal único inicial:** Telegram (`/confirmar <id>` para `common`/`personal`; `SIM, SALVAR <id>` para `sensitive`).
- **Vínculo à versão exata (Fatia 1 — migration #9):**
  1. Adicionar `target_version_id UUID` em `elion.memory_authorizations`, validando que pertence a `(memory_id, version_id, owner_id)` em `elion.memory_versions`.
  2. Atualizar o trigger `enforce_memory_invariants()` para exigir, na transição `pending → active`, autorização `save`/`granted` com `a.target_version_id = NEW.current_version_id` (além das validações já previstas na migration #8).
  3. Atualizar `MemoryAuthorization`, `MemoryAuthorizationRepository` e `MemoryRepository.activate_memory()` para receber e validar `target_version_id` sob `FOR UPDATE`.
  4. A migration #9 entrará inicialmente **somente como arquivo**, exigindo ensaio local do zero em PostgreSQL 17 e checklist/backup antes de qualquer aplicação remota (mesma regra da migration #8).

### 4.3 Memória sensível

- `credentials` permanece **rejeitada sempre** em `MemoryGovernance`, `MemoryProposalService`, `save_memory` e no `CHECK` do banco — sem exceção.

| Sensibilidade | Confirmação | Expiração / revalidação | Uso em resposta |
|---|---|---|---|
| `common` | Explícita (`/confirmar <id>`) vinculada a `target_version_id` | Sem prazo automático (até revogar) | Normal (limite atual: 5 memórias / 2.000 chars) |
| `personal` | Explícita mostrando conteúdo completo e origem, vinculada a `target_version_id` | Sem prazo automático (até revogar) | Normal após `active` |
| `sensitive` | Reforçada: frase exata **`SIM, SALVAR <id>`** (revogação exige **`SIM, EXCLUIR <id>`**) | **Obrigatória em 90 dias** (`valid_until`) | Normal após confirmada até expirar ou ser revogada |

### 4.4 Transparência

- **Listagem:** `/memorias` (ativas), `/memorias pendentes` (fila `pending`) e `/memorias <id_curto>` (detalhe completo com versão e origem legível). Exige novo método de leitura com `JOIN` em `elion.memory_sources`.
- **Uso por resposta (sem poluir):** quando nenhuma memória entrar no contexto, nenhum texto extra é adicionado. Quando uma ou mais entrarem, acrescenta-se rodapé discreto apenas com os IDs curtos:
  `_(Memória usada: a1b2c3d4 — /memorias para ver)_`
- **Suporte necessário no motor:** `ContextAssembly` e `ElionAssistant.process_message_result` deverão retornar os IDs efetivamente incluídos (após o teto de 5 memórias / 2.000 caracteres), sem gravar o texto das memórias no histórico SQLite.

### 4.5 Revogação na v1 (desativar)

- A revogação de uma memória `active` será implementada como **desativação**: `status = 'archived'` em `elion.memories` e autorização marcada como `revoked`.
- **Efeitos claros:**
  - Para imediatamente de entrar em novas respostas (`list_active_memories` filtra `status = 'active'`).
  - Preserva versões e trilha de auditoria/consentimento.
  - Não reescreve conversas antigas já salvas no SQLite (e a memória auxiliar já não é gravada no SQLite).
  - Não pode retornar automaticamente para `pending` (bloqueado pela migration #8). Se o usuário quiser lembrar de novo, cria uma nova proposta.
- **Aviso obrigatório ao usuário ao revogar:** deixar explícito que a memória foi desativada, não será mais usada em novas respostas e que conversas antigas não são reescritas.
- **Fora da v1:** exclusão física (`DELETE` / `deleted`), que exigiria revisão de RLS (`elion_backend` tem `DELETE` bloqueado), política de backup e migration própria.

---

## 5. Fatiamento aprovado

1. **Fatia 1 — Motor mínimo (terá Plan próprio, sem UI):**
   - Migration #9 (`target_version_id` em `elion.memory_authorizations` + trigger atualizado, somente em arquivo).
   - `list_memories_with_sources(owner_id, statuses=...)` para ativas e pendentes com origem legível.
   - `revoke_memory(memory_id, owner_id, confirmation_reference)` (`active → archived` + autorização `revoked`).
   - `used_memory_ids` retornado em `ContextAssembly` / `AssistantResult` (sem salvar texto de memória no SQLite).
   - *Critérios de prova:* troca de versão entre `grant` e `activate` rejeitada no Python e no PostgreSQL; revogação remove imediatamente de `list_active_memories` e bloqueia retorno a `pending`; RLS impede ver pendentes/fontes de outro `owner_id`; `used_memory_ids` reflete exatamente o bloco respeitando 5 memórias / 2.000 chars; `credentials` rejeitada em todos os caminhos.
2. **Fatia 2 — Experiência no Telegram (canal único):**
   - Comandos: `/lembrar <texto>`, `/confirmar <id>` (`SIM, SALVAR <id>` para `sensitive`), `/recusar <id>`, `/memorias`, `/memorias pendentes`, `/revogar <id>` (`SIM, EXCLUIR <id>` para `sensitive`).
   - Rodapé discreto quando `used_memory_ids` não for vazio.
   - *Critérios de prova:* ignorar não confirma; frase incorreta em `sensitive` não ativa nem revoga; texto exibido corresponde ao `version_id` ativado; memória revogada não entra no turno seguinte; isolamento por `owner_id`.
3. **Etapas futuras (fora da v1):**
   - Endpoints de memória na ponte HTTP (`elion-v1` ou `elion-v2`) e telas no app Android (após validação física do app).
   - Extração/proposta automática pós-turno.
   - Busca semântica (`pgvector`).
   - Exclusão física (`DELETE` / `deleted`) com política de backup.

---

## 6. Riscos e mitigações

- **Confirmação por engano:** exibir sempre conteúdo literal, sensibilidade e ID curto; exigir `SIM, SALVAR <id>` para `sensitive`.
- **Fadiga de confirmação:** v1 só tem proposta explícita (`/lembrar`), sem extração automática; pendentes ignoradas expiram.
- **Vazamento entre usuários/canais:** manter RLS forçada e derivar `owner_id` exclusivamente do `IdentityResolver` / credencial autenticada.
- **Memória revogada ainda no contexto:** não introduzir cache de memória sem invalidação; `list_active_memories` continua consultando o banco a cada turno.
- **Expectativa sobre conversas antigas:** avisar explicitamente ao revogar que mensagens já salvas no chat não são alteradas.
- **Defasagem entre migrations em arquivo e Supabase remoto:** *mitigada em 01/01/2027* — as migrations #8 e #9 foram aplicadas no Supabase remoto (9/9 registradas) após checklist somente leitura e backup `pg_dump` novo (`424K`, `703` entradas TOC), com colunas, triggers e RLS forçado nas 7 tabelas verificados. Baixar/criptografar o backup segue pendente.
