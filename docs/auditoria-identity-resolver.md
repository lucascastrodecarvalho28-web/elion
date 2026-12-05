# Auditoria de Segurança: Identity Resolver

**Projeto:** ELION
**Versão do relatório:** 0.2
**Data:** 05/12/2026
**Status:** Auditoria técnica local concluída, com validações externas pendentes.

---

## 1. Objetivo

Registrar a análise de segurança da função
`elion_private.resolve_telegram_identity(TEXT)` e da role
`elion_identity_resolver`.

A auditoria busca verificar a separação de privilégios, a aplicação
de Row Level Security (RLS), as permissões de execução e as proteções
da função SECURITY DEFINER.

## 2. Escopo

Foram examinados:

- Migração inicial de identidade.
- Migração de segurança da identidade.
- Migração de criação da role dedicada.
- Implementação Python do Identity Resolver.
- Propriedades efetivas da função no PostgreSQL.
- Atributos e associações das roles.
- Privilégios dos schemas e da tabela.
- Políticas RLS.
- Permissões efetivas de execução.
- Teste operacional com conexão real ao PostgreSQL local.

### 2.1 Ambiente

- PostgreSQL 17.12 no laboratório local.
- Banco `elion_identity_resolver_replay`.
- Login operacional `elion_app_login_probe`.
- Role administrativa de laboratório `elion_admin`.
- Role funcional `elion_backend`.
- Role dedicada `elion_identity_resolver`.
- Conexão TLS confirmada por `pg_stat_ssl`.

As cinco migrações existentes foram aplicadas sequencialmente
no banco isolado de replay. Elas abrangem a estrutura inicial de
identidade, a Global Memory e suas respectivas configurações de
segurança.

Esta auditoria não representa uma validação operacional no Supabase
remoto.

## 3. Arquivos examinados

- `supabase/migrations/20261112215828_create_elion_identity.sql`
- `supabase/migrations/20261203090000_create_global_memory_core.sql`
- `supabase/migrations/20261203214431_secure_elion_identity.sql`
- `supabase/migrations/20261203221842_secure_global_memory.sql`
- `supabase/migrations/20261204100000_secure_identity_resolver_role.sql`
- `src/elion/core/memory/identity_resolver.py`
- `tests/test_identity_resolver.py`
- `tests/test_identity_resolver_operational.py`

## 4. Resultados da auditoria

### 4.1 Função SECURITY DEFINER

Propriedades observadas no catálogo PostgreSQL:

- Proprietário: `elion_identity_resolver`.
- `SECURITY DEFINER`: habilitado.
- `search_path`: vazio (`""`).
- Linguagem: PL/pgSQL.
- Volatilidade: STABLE.

A definição utiliza o nome qualificado
`elion.user_identities`, evitando depender da resolução de objetos
pelo search_path.

**Resultado:** conforme os critérios examinados.

### 4.2 Role dedicada

A role `elion_identity_resolver` apresentou:

- NOSUPERUSER.
- NOCREATEROLE.
- NOCREATEDB.
- NOLOGIN.
- NOREPLICATION.
- NOBYPASSRLS.
- NOINHERIT.

Não foram encontradas associações registradas de entrada ou saída
envolvendo a role dedicada nas consultas realizadas.

**Resultado:** conforme os critérios examinados.

### 4.3 Permissões dos schemas

| Schema | USAGE | CREATE |
|---|---|---|
| `elion` | Sim | Não |
| `elion_private` | Sim | Não |

A role dedicada possui acesso de utilização aos schemas necessários,
sem permissão de criação de objetos.

**Resultado:** conforme os critérios examinados.

### 4.4 Permissões da tabela

Na tabela `elion.user_identities`:

| Permissão | Backend | Resolver |
|---|---|---|
| SELECT na tabela inteira | Não | Não |
| SELECT em `user_id` | Não | Sim |
| SELECT em `provider` | Não | Sim |
| SELECT em `external_id` | Não | Sim |
| SELECT em `identity_id` | Não | Não |

O proprietário da tabela é `elion_admin`, enquanto o proprietário
da função é `elion_identity_resolver`.

**Resultado:** separação de privilégios confirmada nas consultas.

### 4.5 Row Level Security

A tabela apresentou:

- RLS habilitado.
- FORCE ROW LEVEL SECURITY habilitado.
- Política permissiva limitada ao provedor Telegram.
- Política restritiva também limitada ao provedor Telegram.

As duas políticas foram encontradas no catálogo `pg_policies`.

**Resultado:** configuração observada coerente com o objetivo da role.

### 4.6 Permissões de execução

Resultados de `has_function_privilege` e `pg_has_role`:

| Papel | EXECUTE | Membro do resolver |
|---|---|---|
| `elion_app_login_probe` | Sim | Não |
| `elion_backend` | Sim | Não |
| `elion_identity_resolver` | Sim | Sim |
| `anon` | Não | Não |
| `authenticated` | Não | Não |
| `service_role` | Não | Não |
| `elion_admin` | Sim | Sim |

A associação indicada para `elion_admin` decorre de seu privilégio
de superusuário no laboratório e não deve ser interpretada como
concessão explícita da migração.

A própria role dedicada é considerada membro de si mesma pela
verificação `pg_has_role`.

A ACL da função não apresentou concessão de EXECUTE para PUBLIC,
anon, authenticated ou service_role.

**Resultado:** permissões observadas coerentes com o desenho esperado.

### 4.7 Teste operacional

O teste `test_identity_resolver_operational.py` confirmou:

- Conexão com `elion_app_login_probe`.
- Utilização do banco isolado de replay.
- TLS ativo.
- Resolução de identidade Telegram existente.
- Retorno `None` para identidade inexistente.
- Bloqueio de SELECT direto na tabela protegida.
- Limpeza administrativa dos registros fictícios do teste.

O teste unitário também cobre entradas inválidas e propagação
de erros de banco.

**Resultado:** teste operacional aprovado no laboratório local.

### 4.8 Validação operacional complementar no laboratório elion_audit

Em 05/12/2026, foi realizada uma segunda validação operacional independente, utilizando o banco local `elion_audit`.

**Ambiente:**
- PostgreSQL 17.12.
- Container `elion-migration-audit`.
- Banco `elion_audit`.
- Login operacional `elion_audit_login`.
- Role funcional herdada: `elion_backend`.
- Conexão TCP local pela porta 5434.
- `sslmode=disable`; portanto, esta rodada não valida TLS.

**Permissões efetivas verificadas:**

| Verificação | Resultado |
|---|---|
| SELECT direto em `elion.user_identities` | Negado |
| SELECT em `elion.memories` | Permitido |
| EXECUTE em `resolve_telegram_identity(text)` | Permitido |

**Testes funcionais:**
- Identificador Telegram inexistente (`123456789`) retornou NULL.
- Identificador fictício existente (`987654321`) retornou o UUID correto do usuário associado.
- Consulta direta à tabela `elion.user_identities` resultou em `permission denied for table user_identities`.

**Limpeza:**
- Registro fictício removido de `elion.user_identities`.
- Usuário fictício removido de `elion.elion_users`.
- Transação confirmada com COMMIT.
- Consulta posterior confirmou zero registros restantes nas duas tabelas.

**Resultado:** validação operacional complementar aprovada no escopo dos testes realizados.

Esta rodada não substitui a validação TLS realizada no banco `elion_identity_resolver_replay`, nem comprova a segurança integral da função SECURITY DEFINER ou do ambiente remoto.

### 4.9 Comparação de associação de roles e validação de menor privilégio

Em 05/12/2026, foi realizada uma análise complementar da associação de roles, comparando o login operacional `elion_app_login_probe` com o login utilizado no laboratório `elion_audit`.

**Configuração do login operacional `elion_app_login_probe`:**

| Propriedade | Resultado |
|---|---|
| Role concedida | `elion_backend` |
| `inherit_option` | true |
| `set_option` | false |
| `admin_option` | false |

Essa configuração foi consultada no banco `elion_memory_integration`. O mesmo login é utilizado nos testes operacionais do Identity Resolver, direcionados ao banco `elion_identity_resolver_replay`, no ambiente correspondente.

**Evidências operacionais:**
- O teste operacional do Memory Repository utiliza a fábrica padrão de conexão, sem executar `SET ROLE`.
- Foram validados salvamento, recuperação, isolamento entre proprietários, versionamento e histórico de memórias.
- O teste operacional do Identity Resolver também utiliza a conexão padrão, sem executar `SET ROLE`.
- Foram validados TLS, resolução de identidade existente e inexistente e bloqueio de SELECT direto em `elion.user_identities`.
- Os testes operacionais registrados foram aprovados.

**Comparação com o laboratório `elion_audit`:**

O login `elion_audit_login`, pertencente a outro ambiente PostgreSQL, apresentou `inherit_option=true`, `set_option=true` e `admin_option=false`.

Nesse laboratório, o `SET ROLE elion_backend` foi aceito. Os privilégios testados durante a troca permaneceram: SELECT em `elion.memories` permitido, SELECT em `elion.user_identities` negado e EXECUTE do Identity Resolver permitido.

Os resultados dos dois ambientes não devem ser confundidos: são logins e instâncias PostgreSQL distintas.

**Conclusão delimitada:**

Os testes fornecem evidência de que os fluxos operacionais exercitados do Memory Repository e do Identity Resolver funcionam com um login que herda os privilégios de `elion_backend` sem possuir a opção `SET ROLE`.

Não foi demonstrada necessidade de `SET ROLE` nesses fluxos. Isso não comprova equivalência de todos os privilégios ou comportamentos possíveis, nem justifica alterar automaticamente a configuração do outro laboratório.

Permanece pendente revisar a necessidade de `set_option=true` no login `elion_audit_login`. Nenhuma role, associação ou permissão foi alterada nesta investigação.

**Finalidade e referências de `elion_audit_login`:**

- A conta foi utilizada na validação operacional complementar do laboratório `elion_audit`.
- A pesquisa no repositório não encontrou referências à conta em `src/`, `tests/` ou `supabase/`.
- Sua única associação encontrada foi com `elion_backend`, com `inherit_option=true`, `set_option=true` e `admin_option=false`.
- Não foi demonstrada necessidade de `SET ROLE` nos fluxos operacionais testados.
- Não há evidência de que essa conta seja necessária à execução da aplicação.
- A configuração foi preservada. Nenhuma permissão ou associação foi alterada.

### 4.8 Revisão comparativa de privilégios e propriedade

Em 05/12/2026, foi realizada uma revisão complementar dos dois
bancos locais PostgreSQL 17.12:

- `elion_memory_integration`.
- `elion_identity_resolver_replay`.

**Propriedade dos objetos:**

- Os schemas `elion` e `elion_private` pertencem a `elion_admin`
  nos dois bancos.
- As seis tabelas examinadas também pertencem a `elion_admin`
  nos dois bancos.
- `elion_admin` possui atributo SUPERUSER no laboratório.
- No banco de integração, a função
  `elion_private.resolve_telegram_identity(text)` pertence a
  `elion_admin`.
- No replay, a mesma função pertence a
  `elion_identity_resolver`, que não possui poderes administrativos.

**Privilégios da role dedicada no replay:**

- SELECT em `user_id`, `provider` e `external_id`.
- Sem SELECT nas demais colunas examinadas.
- Sem SELECT na tabela inteira.
- Sem SELECT na tabela `elion.memories`.
- O teste operacional confirmou a execução da função pelo login `elion_app_login_probe` no banco de replay.

**Diferenças do banco de integração:**

- A função continua pertencendo ao superusuário `elion_admin`.
- O login operacional possui SELECT efetivo em
  `elion.user_identities`, por meio dos privilégios de
  `elion_backend`.
- A role `elion_identity_resolver` não possui SELECT por coluna
  nesse banco.
- Essa configuração não deve ser confundida com a configuração
  produzida pela quinta migração no replay.

**Privilégios de PUBLIC:**

- Não foram encontradas ACLs explícitas de `PUBLIC` nos schemas,
  tabelas, colunas e funções examinados.
- `has_function_privilege` confirmou que `PUBLIC` não pode executar
  o Identity Resolver em nenhum dos dois bancos.
- Não foram encontradas ACLs padrão personalizadas nos escopos
  consultados em `pg_default_acl`.

Esses resultados são limitados aos objetos e privilégios
efetivamente examinados. Não representam uma auditoria exaustiva
de todas as permissões possíveis do PostgreSQL.

**Resultado:** a configuração do Identity Resolver no replay
apresenta separação de privilégios superior à configuração
observada no banco de integração.

## 5. Limitações e riscos residuais

A auditoria possui escopo delimitado.

Permanecem pendentes:

1. Validação equivalente no Supabase remoto.
2. Validação com as credenciais definitivas da aplicação.
3. Revisão independente de todas as propriedades da função
   SECURITY DEFINER e de seus objetos dependentes.
4. Avaliação de segurança do processo completo de associação entre
   identidade externa e usuário interno.
5. Teste de integração real com a API do Telegram.

Os testes realizados não comprovam a segurança de toda a arquitetura
de autenticação do ELION.

A validação local também não substitui uma auditoria formal de
segurança.

## 6. Conclusão

As verificações realizadas no PostgreSQL local apresentaram
resultados coerentes com o desenho de segurança da quinta migração.

Não foi identificada, neste escopo, uma falha que justifique
imediatamente uma nova migração.

A role dedicada possui privilégios restritos, a função utiliza
SECURITY DEFINER com search_path vazio, o backend não possui leitura
direta da tabela de identidades e o acesso operacional pela função
foi confirmado.

**Conclusão:** auditoria técnica local favorável dentro do escopo
das verificações realizadas. Não equivale a uma certificação de
segurança, análise exaustiva de exploração ou validação remota.

## 7. Histórico

- 05/12/2026: análise das migrações, implementação Python,
  catálogos PostgreSQL, roles, RLS, ACL e teste operacional.
- 05/12/2026: conclusão favorável no escopo do laboratório local.
- 05/12/2026: validação operacional complementar no banco `elion_audit`, incluindo autenticação, permissões efetivas, resolução de identidade existente e inexistente, bloqueio de SELECT direto e limpeza dos dados fictícios.
