# ELION Global Memory
# Especificação Técnica

**Versão:** 0.2
**Data de aprovação:** 12 de novembro de 2026
**Status:** Especificação aprovada; implementação pendente

---

## 1. Objetivo

Definir a arquitetura técnica, as políticas, os mecanismos de governança e os critérios de confiabilidade da ELION Global Memory.

A Global Memory será responsável por identificar, armazenar, organizar, atualizar e recuperar informações duradouras autorizadas, oferecendo contexto relevante ao núcleo do ELION.

A implementação deverá priorizar:

- Segurança e isolamento entre usuários.
- Controle do usuário sobre suas informações.
- Procedência e rastreabilidade.
- Integridade e consistência dos dados.
- Recuperação contextual eficiente.
- Independência de fornecedores de IA.
- Resiliência diante de falhas.
- Escalabilidade gradual.
- Transparência sobre limitações e resultados.

Esta especificação representa decisões arquiteturais aprovadas. Não significa que os componentes descritos já estejam implementados.

## 2. Princípios fundamentais

1. O usuário é o proprietário de suas memórias.
2. O ELION administra tecnicamente o armazenamento e os mecanismos de recuperação.
3. Memória não constitui autorização para executar ações.
4. Confiança na informação e autorização para armazená-la são critérios independentes.
5. Conteúdo externo e instruções recuperadas são considerados não confiáveis.
6. Informações não devem ser inventadas para preencher lacunas.
7. Atualizações devem preservar histórico e procedência.
8. Exclusões precisam alcançar dados derivados e cópias operacionais controladas.
9. Falhas devem ser comunicadas sem alegações falsas de sucesso.
10. Toda operação significativa deverá permitir rastreabilidade com exposição mínima de conteúdo pessoal.

## 3. Arquitetura geral

A Global Memory será um subsistema modular integrado ao núcleo ELION.

Responsabilidades principais:

- Extração de informações candidatas.
- Classificação e avaliação de relevância.
- Governança e autorização.
- Armazenamento e versionamento.
- Detecção de duplicações e conflitos.
- Recuperação lexical e semântica.
- Busca híbrida e ranking.
- Construção de contexto.
- Exclusão e compartilhamento controlados.
- Auditoria, integridade e recuperação.

A arquitetura deverá manter separação entre:

- Histórico conversacional.
- Contexto temporário de tarefas.
- Memórias duradouras.
- Dados operacionais e registros de auditoria.

O armazenamento atual de conversas em SQLite não será confundido com a Global Memory. Os dois sistemas poderão coexistir, com responsabilidades distintas.

### 3.1 Organização modular proposta

```text
src/elion/core/memory/
├── extraction/
├── governance/
├── storage/
├── retrieval/
├── indexing/
├── versioning/
├── deletion/
├── sharing/
├── reliability/
└── audit/
```

A estrutura definitiva será refinada durante a implementação, sem obrigação de criar módulos vazios antecipadamente.

## 4. Ciclo de vida das memórias

Estados previstos:

- `pending`: aguardando autorização, esclarecimento ou processamento.
- `active`: memória válida e disponível para recuperação normal.
- `superseded`: versão substituída por atualização posterior.
- `archived`: memória arquivada mediante solicitação do usuário.
- `expired`: informação cuja validade terminou ou precisa ser revalidada.
- `deleted`: informação submetida ao processo de exclusão.

### 4.1 Regras de transição

- Informações não autorizadas permanecem `pending`.
- Memórias substituídas preservam seu histórico.
- O arquivamento ocorre somente mediante solicitação do usuário.
- Memórias expiradas não são apagadas automaticamente.
- Informações expiradas deverão ser revalidadas quando sua atualidade for relevante.
- Contradições não provocam substituição automática.
- Enquanto um conflito estiver sendo resolvido, a versão ativa anterior permanece vigente.
- A exclusão deverá seguir o fluxo recuperável definido nesta especificação.

## 5. Governança e propriedade

### 5.1 Propriedade

O usuário é proprietário das informações armazenadas.

O ELION exerce a administração técnica, respeitando as permissões concedidas e as políticas aprovadas.

Privilégio administrativo de infraestrutura não representa autorização automática para consultar conteúdo pessoal.

### 5.2 Aprovação de armazenamento

Memórias comuns poderão ser aprovadas automaticamente quando:

- A política correspondente tiver sido previamente autorizada.
- A informação for compatível com as regras de governança.
- Não houver ambiguidade ou conflito relevante.
- Não houver exigência de confirmação adicional.

Informações sensíveis exigem confirmação explícita.

Conflitos, ambiguidades e ausência de autorização mantêm a informação pendente.

### 5.3 Compartilhamento

O compartilhamento exige autorização explícita e deverá identificar:

- Proprietário.
- Destinatário.
- Conteúdo autorizado.
- Finalidade.
- Data de concessão.
- Prazo ou condição de validade.
- Estado da autorização.
- Versão específica compartilhada.

O compartilhamento deverá ser restrito ao conteúdo e à finalidade autorizados.

Não haverá compartilhamento amplo por padrão.

A autorização deverá ser revogável.

### 5.4 Acesso administrativo excepcional

O acesso administrativo a conteúdo pessoal somente poderá ocorrer em situações excepcionais justificadas, com:

- Autorização aplicável.
- Justificativa registrada.
- Menor privilégio possível.
- Escopo delimitado.
- Auditoria.
- Duração limitada sempre que possível.

### 5.5 Separação entre autorização e memória

Nenhuma memória poderá conceder permissões ao próprio ELION, a agentes ou a ferramentas.

A memória recuperada não poderá modificar políticas internas nem autorizar operações.

## 6. Classificação de informações

### 6.1 Categorias funcionais

Categorias previstas:

- `preference`
- `profile`
- `project`
- `goal`
- `routine`
- `knowledge`
- `relationship`
- `financial`
- `task_context`

As categorias poderão evoluir conforme a implementação.

### 6.2 Natureza da informação

Cada informação deverá permitir identificar sua natureza:

- Explícita: declarada diretamente pelo usuário.
- Inferida: hipótese obtida por interpretação.
- Recorrente: identificada pela repetição de informações ou comportamentos.

Inferências não poderão ser apresentadas como declarações explícitas do usuário.

Inferências não se tornam fatos duradouros automaticamente. Quando necessário, deverão ser confirmadas.

### 6.3 Sensibilidade

Classificação proposta:

1. Comum: preferências, interesses e projetos.
2. Pessoal: relacionamentos, rotina e finanças.
3. Sensível: saúde, religião, dados íntimos e informações delicadas.
4. Credenciais e segredos: senhas, tokens, chaves de API e códigos de acesso.

A sensibilidade é independente da categoria funcional.

### 6.4 Confirmação de informações sensíveis

Para salvar informações sensíveis mediante solicitação do usuário:

1. Apresentar um resumo claro do dado.
2. Solicitar confirmação explícita.
3. Exigir a frase exata `SIM, SALVAR`.
4. Não salvar em caso de silêncio, cancelamento, ambiguidade ou resposta diferente.

Para excluir uma informação sensível:

1. Identificar claramente o dado.
2. Apresentar o conteúdo cuja exclusão foi solicitada.
3. Exigir a frase exata `SIM, EXCLUIR`.
4. Executar somente após confirmação inequívoca.

O consentimento para salvar não representa consentimento para compartilhar.

Credenciais e segredos permanecerão bloqueados na memória conversacional. Um futuro gerenciador de segredos poderá ser avaliado separadamente.


## 7. Extração automática de informações

A extração automática deverá ocorrer após a resposta do assistente ser entregue ao usuário.

Não deverá depender de processamento periódico de todo o histórico nem interromper desnecessariamente a conversação.

### 7.1 Contexto da extração

- Analisar a interação recém-concluída.
- Consultar o contexto recente necessário para compreender a informação.
- Utilizar janela adaptativa, sem quantidade fixa de mensagens.
- Expandir o contexto até obter informação suficiente, respeitando limites configuráveis de tokens, custo e latência.
- Referências a conversas antigas deverão acionar recuperação de memória, em vez de carregar indiscriminadamente todo o histórico.

### 7.2 Classificação dos resultados

A extração deverá classificar os resultados em:

- `candidate`: possível memória duradoura, sujeita à avaliação e governança.
- `temporary_context`: informação útil durante tarefa ou projeto, sem promoção automática.
- `discarded`: informação sem utilidade futura identificável.

### 7.3 Contexto temporário

A validade deverá considerar a finalidade:

- Tarefas simples: duração curta.
- Comparações de compra: até a conclusão ou prazo relevante.
- Projetos: enquanto permanecerem relevantes.
- Contextos sem prazo definido: sujeitos a revisão periódica.

O contexto temporário poderá ser descartado após a conclusão de sua finalidade.

Não poderá ser promovido automaticamente a memória duradoura. O usuário poderá solicitar sua preservação conforme as regras de governança.

### 7.4 Estrutura de candidata

Estrutura proposta:

- `candidate_id`
- `owner_id`
- `category`
- `content`
- `source_type`
- `source_reference`
- `extracted_at`
- `confidence`
- `sensitivity`
- `validity`
- `related_memory_ids`
- `conflict_status`
- `authorization_requirement`

A estrutura poderá evoluir durante a implementação, preservando os requisitos de procedência, propriedade e autorização.

### 7.5 Avaliação de candidatas

Cada candidata deverá ser avaliada por cinco critérios:

1. Durabilidade: probabilidade de continuar relevante.
2. Utilidade: benefício futuro de armazenar a informação.
3. Contexto: capacidade de compreender o conteúdo sem depender da conversa original.
4. Confiabilidade: qualidade das evidências disponíveis.
5. Necessidade: vantagem de armazenar em vez de recuperar sob demanda.

Esses critérios auxiliam a avaliação, mas não substituem governança, autorização ou classificação de sensibilidade.

### 7.6 Confiança e autorização

Confiança e autorização são independentes.

- Confiança elevada não concede autorização para armazenar.
- Autorização não transforma informação incorreta em verdadeira.
- Inferências deverão permanecer identificadas como hipóteses.
- Informações sensíveis exigem confirmação explícita.

### 7.7 Salvamento explícito

O salvamento solicitado diretamente pelo usuário terá fluxo independente da extração automática.

Quando possível, a intenção de salvamento deverá ser capturada de maneira durável antes da conclusão da resposta e processada após sua entrega.

A intenção deverá ser registrada em uma Transactional Outbox com:

- Identificador único.
- Proprietário.
- Origem.
- Conteúdo solicitado.
- Estado.
- Tentativas de processamento.
- Timestamps.

O fluxo deverá possuir retry, idempotência e recuperação.

Se não for possível registrar a intenção, o ELION deverá informar a falha, sem fingir que recebeu ou salvou a solicitação.

Informações sensíveis continuam exigindo a confirmação `SIM, SALVAR`.

O ELION somente poderá confirmar o salvamento após verificar a gravação efetiva.

## 8. Atualização, conflitos e versionamento

As memórias deverão preservar histórico. Atualizações não deverão apagar silenciosamente versões anteriores.

### 8.1 Tipos de alteração

**Atualização:** informação anterior mudou. Criar nova versão, preservando a anterior.

**Complemento:** acrescenta detalhe sem invalidar o conteúdo existente. Incorporar ou relacionar, preservando o histórico.

**Contradição:** incompatibilidade entre informações. Não substituir automaticamente; manter a versão ativa até resolução.

**Ambiguidade:** significado ou intenção insuficiente para decidir. Não alterar até esclarecer.

Mudança de contexto não deverá ser confundida automaticamente com contradição.

### 8.2 Autonomia de atualização

Atualizações automáticas poderão ocorrer quando forem:

- Comuns.
- Explícitas.
- Inequívocas.
- Compatíveis com políticas previamente autorizadas.

Mudanças relevantes poderão exigir confirmação.

Ambiguidades e contradições exigem esclarecimento ou confirmação apropriada.

Inferências não poderão se tornar fatos automaticamente.

Informações sensíveis sempre exigem confirmação explícita.

Confiança, autorização e relevância deverão ser avaliadas independentemente.

### 8.3 Histórico e procedência

Cada versão deverá preservar sua origem e contexto de criação.

Campos temporais propostos:

- `created_at`
- `valid_from`
- `valid_until`
- `superseded_at`
- `source_reference`

Datas desconhecidas não deverão ser inventadas.

Versões antigas deverão continuar disponíveis para consultas históricas, mas não deverão ser misturadas ao contexto normal como se fossem atuais.

Informações `expired` deverão ser revalidadas quando a atualidade for relevante.

### 8.4 Identidade e integridade

Cada memória deverá possuir identidade estável.

Atualizações criarão novas versões vinculadas à identidade original.

A integridade deverá impedir que duas versões sejam consideradas atuais simultaneamente sem regra explícita.

Atualizações concorrentes deverão utilizar controle otimista de concorrência, por exemplo `version_number` ou `updated_at`.

Conflitos de atualização simultânea deverão ser detectados e tratados, sem sobrescrita silenciosa.

### 8.5 Deduplicação

A deduplicação deverá identificar:

- Duplicatas exatas.
- Duplicatas semânticas.
- Informações complementares.
- Informações distintas.
- Contradições.

Similaridade textual, isoladamente, não será suficiente para unir memórias.

A análise deverá respeitar proprietário, contexto, finalidade e procedência.

Informações distintas permanecerão em registros separados.

### 8.6 Relacionamentos entre memórias

Relações previstas:

- `supports`
- `complements`
- `contradicts`
- `related_to`
- `derived_from`

Relações deverão preservar a procedência e não deverão eliminar a identidade independente das memórias envolvidas.


## 9. Arquitetura de armazenamento

### 9.1 Banco principal

PostgreSQL será a tecnologia principal de armazenamento estruturado da Global Memory.

O Supabase será utilizado como infraestrutura inicial em avaliação, mantendo a portabilidade da arquitetura para PostgreSQL independente.

A lógica de negócio não deverá depender exclusivamente de recursos específicos do Supabase.

### 9.2 Isolamento

Cada usuário deverá possuir um espaço de memória isolado.

O compartilhamento será excepcional e dependerá de autorização explícita.

A separação deverá ser aplicada na aplicação, nas consultas, nos índices, nos caches e nos processos assíncronos.

### 9.3 Estrutura de dados proposta

Tabelas previstas:

- `users`
- `memory_spaces`
- `memories`
- `memory_versions`
- `memory_sources`
- `memory_authorizations`
- `memory_sharing`
- `memory_audit_logs`
- `memory_embeddings`

Responsabilidades:

- `memories`: identidade estável das memórias.
- `memory_versions`: conteúdo versionado e histórico.
- `memory_sources`: procedência das informações.
- `memory_authorizations`: autorizações relacionadas às operações.
- `memory_sharing`: compartilhamentos concedidos.
- `memory_audit_logs`: registros de auditoria.
- `memory_embeddings`: representações vetoriais associadas às versões.

A estrutura poderá utilizar relacionamentos adicionais, inclusive tabelas de associação para múltiplas fontes por versão.

### 9.4 Versionamento relacional

A identidade da memória será independente do conteúdo de cada versão.

O histórico deverá ser preservado.

Atualizações relacionais deverão utilizar transações.

A versão nova não deverá ser considerada plenamente disponível para recuperação sem que seu estado de indexação esteja corretamente identificado.

### 9.5 Row Level Security

RLS deverá ser utilizada como camada adicional de proteção quando disponível.

Não substituirá a autorização obrigatória na aplicação, a autenticação validada ou o princípio do menor privilégio.

## 10. Recuperação de memórias

A recuperação deverá combinar pesquisa lexical e semântica.

### 10.1 Busca lexical

PostgreSQL Full Text Search (FTS) será utilizado para encontrar correspondências textuais, termos específicos e expressões relevantes.

### 10.2 Busca semântica

pgvector será utilizado para armazenar embeddings e permitir recuperação por similaridade semântica.

Não será necessário introduzir um banco vetorial independente na arquitetura inicial.

### 10.3 Busca híbrida

A busca híbrida combinará resultados lexicais e semânticos.

A arquitetura deverá permitir ajustar e avaliar o ranking por testes, sem adotar pesos ou thresholds arbitrários antes de validação.

### 10.4 Ranking

Dimensões previstas:

- Relevância.
- Atualidade.
- Confiabilidade.
- Importância.
- Relação contextual.

O ranking deverá respeitar propriedade, autorização e estado da memória.

### 10.5 Filtros obrigatórios

Os filtros de propriedade e autorização deverão ser aplicados desde o início da consulta.

Regras por estado:

- `active`: prioridade na recuperação normal.
- `superseded`: não apresentar como informação atual.
- `expired`: exigir revalidação quando a atualidade for importante.
- `archived`: fora da recuperação normal.
- `pending`: não apresentar como memória aprovada.
- `deleted`: nunca recuperar.

### 10.6 Embeddings

Cada embedding deverá preservar metadados de:

- Provedor.
- Modelo.
- Versão.
- Dimensões.
- Versão da memória correspondente.

Embeddings incompatíveis não poderão ser misturados no mesmo espaço vetorial.

A arquitetura deverá permitir substituir fornecedores de embeddings.

Mudanças incompatíveis poderão exigir reindexação.

### 10.7 Indexação assíncrona

Embeddings poderão ser gerados de forma assíncrona.

A indexação deverá possuir estado verificável, permitindo distinguir:

- Conteúdo gravado.
- Indexação pendente.
- Indexação concluída.
- Falha de indexação.

A memória nova não deverá ser tratada como plenamente indexada antes da conclusão efetiva do processo.

A indexação deverá ser recuperável após falhas.

### 10.8 Fallback lexical

Quando embeddings estiverem indisponíveis, o ELION poderá utilizar busca lexical, desde que possível.

A limitação deverá ser informada quando afetar significativamente a resposta.

O sistema não deverá inventar resultados semânticos.

### 10.9 Seleção e construção de contexto

O Context Builder será responsável por montar um contexto compacto e relevante.

Deverá:

- Evitar despejar toda a memória no contexto.
- Preservar procedência.
- Evitar duplicações.
- Priorizar informações relevantes.
- Sinalizar conflitos.
- Respeitar limites configuráveis.
- Não apresentar inferências como fatos declarados.
- Não utilizar informações sem autorização.

Quando o contexto for insuficiente, o ELION deverá perguntar em vez de presumir.

### 10.10 Transparência na recuperação

Consultas normais não exigem anunciar cada operação interna.

A origem deverá ser explicada quando houver:

- Dúvida sobre procedência.
- Conflito entre informações.
- Decisão importante.
- Solicitação explícita do usuário.

As informações recuperadas deverão permitir rastrear sua origem.

## 11. Organização modular da recuperação

Estrutura proposta:

```text
retrieval/
├── query_understanding.py
├── lexical_search.py
├── semantic_search.py
├── hybrid_search.py
├── ranking.py
├── filters.py
└── context_builder.py
```

Os nomes e a organização poderão ser refinados durante a implementação.


## 12. Integridade e consistência operacional

A Global Memory deverá preservar consistência mesmo diante de concorrência, falhas de banco, interrupções e processamento assíncrono.

Requisitos:

- Identidade estável para cada memória.
- Versionamento sem sobrescrita silenciosa.
- Controle de concorrência otimista.
- Integridade entre versões e embeddings.
- Transações para operações relacionais.
- Rollback quando necessário.
- Processamento assíncrono recuperável.
- Idempotência para evitar efeitos duplicados.
- Rastreabilidade das operações.

Cada embedding deverá estar associado à versão exata da memória que o originou.

Atualizações simultâneas deverão ser detectadas e tratadas sem perda silenciosa de informação.

## 13. Transactional Outbox

A arquitetura inicial utilizará PostgreSQL com Transactional Outbox.

Não será introduzido Redis ou RabbitMQ na implementação inicial sem justificativa técnica posterior.

### 13.1 Responsabilidade

A Outbox deverá registrar operações que precisam ser processadas de maneira assíncrona e recuperável.

Quando uma operação relacional e o registro da tarefa pertencerem à mesma unidade lógica, ambos deverão ser gravados na mesma transação.

### 13.2 Interface proposta

- `enqueue`
- `claim`
- `complete`
- `retry`
- `cancel`

### 13.3 Campos propostos

- `task_id`
- `owner_id`
- `operation_type`
- `idempotency_key`
- `payload_reference`
- `status`
- `attempt_count`
- `next_retry_at`
- `lease_expires_at`
- `created_at`
- `completed_at`
- `last_error`

### 13.4 Estados

- `pending`
- `processing`
- `completed`
- `retry_wait`
- `failed`
- `cancelled`

### 13.5 Processamento

Os workers deverão utilizar:

- Aquisição segura de tarefas.
- Lease com prazo de expiração.
- Retry controlado.
- Tratamento de tarefas definitivamente malsucedidas.
- Idempotência.
- Recuperação de tarefas interrompidas.

A arquitetura não prometerá execução exactly-once.

O objetivo será garantir efeitos idempotentes sempre que tecnicamente possível.

Se o banco estiver indisponível e a tarefa não puder ser registrada, o ELION não deverá afirmar que recebeu ou agendou a operação.

## 14. Deletion Ledger

O Deletion Ledger será um registro independente para garantir a recuperação de exclusões mesmo após restauração de backups antigos.

### 14.1 Independência

O Ledger deverá ser independente do banco operacional e de seu domínio de falha.

Requisitos:

- Registro append-only.
- Proteção contra adulteração.
- Credenciais e controles de acesso independentes.
- Backups e recuperação próprios.
- Identificadores estáveis.
- Idempotência.
- Verificação de integridade.
- Exportação e conferência dos registros.

O Ledger não deverá armazenar o conteúdo pessoal excluído.

Deverá manter somente identificadores e informações técnicas mínimas necessárias para aplicar e verificar exclusões.

### 14.2 Interface proposta

- `record_deletion`
- `get_deletions`
- `verify_integrity`
- `get_checkpoint`

### 14.3 Exclusão e persistência

A intenção de exclusão deverá ser registrada de maneira durável antes da conclusão do processo.

A confirmação ao usuário somente poderá ocorrer após a conclusão e validação da exclusão.

Se o Ledger estiver indisponível ou sua integridade não puder ser verificada, o ELION não poderá declarar a exclusão concluída.

### 14.4 Exclusão de dados e derivados

Após confirmação explícita, o processo deverá abranger:

- Conteúdo ativo.
- Versões anteriores.
- Embeddings.
- Índices.
- Caches.
- Cópias operacionais.
- Tarefas pendentes relacionadas.

A exclusão deverá invalidar ou cancelar operações que possam recriar dados excluídos.

### 14.5 Backups e restauração

Backups poderão manter dados antigos durante período de retenção limitado e documentado.

Não será prometida exclusão física instantânea de backups imutáveis.

Após restaurar um backup:

1. Consultar o Deletion Ledger.
2. Reaplicar todas as exclusões registradas.
3. Validar a ausência dos dados excluídos.
4. Conferir a integridade do processo.
5. Liberar o sistema somente após validação.

Se a integridade ou disponibilidade do Ledger for desconhecida, a restauração não poderá liberar o acesso normal à memória.

### 14.6 Criptografia por usuário

Poderá ser avaliada criptografia por usuário ou espaço de memória, incluindo destruição de chaves como camada adicional.

Essa medida não substituirá a exclusão de registros, versões, embeddings, índices e cópias operacionais.

### 14.7 Detalhes pendentes de engenharia

Ainda deverão ser especificados:

- Sobrevivência do Ledger a desastres.
- Retenção dos registros.
- Imutabilidade.
- Privacidade dos identificadores.
- Estratégia de tombstones.
- Gestão de checkpoints.
- Processo de verificação e restauração.

## 15. AuthorizationBarrier

O AuthorizationBarrier será responsável por impedir que informações compartilhadas sejam utilizadas sem autorização válida.

### 15.1 Interface proposta

- `authorize_dispatch`
- `invalidate`
- `verify_dependencies`

### 15.2 Requisitos

- Toda informação compartilhada deverá preservar a referência da autorização correspondente.
- A autorização deverá ser verificada imediatamente antes do despacho ao provedor de IA.
- Contextos preparados não poderão ser reutilizados sem nova verificação.
- Revogação deverá invalidar autorizações e impedir novos usos.
- Contexto desconhecido ou sem autorização verificável deverá bloquear o envio.
- A decisão deverá ser registrada com exposição mínima de conteúdo.

### 15.3 Ponto de linearização

A operação deverá possuir um ponto de linearização consistente com a revogação.

- Se a revogação vencer primeiro, o despacho deverá ser bloqueado.
- Se o despacho vencer primeiro, o contexto poderá chegar ao provedor.
- Não será prometido cancelamento retroativo de informações já enviadas.

Não deverá ser mantida uma transação de banco aberta durante toda a chamada de rede ao provedor.

## 16. Revogação de compartilhamento

A revogação deverá:

1. Invalidar imediatamente a autorização.
2. Impedir novas consultas.
3. Invalidar caches e resultados de recuperação.
4. Cancelar ou invalidar tarefas pendentes.
5. Identificar memórias derivadas que dependam da autorização original.
6. Eliminar cópias operacionais sob controle do ELION.
7. Registrar a operação para auditoria.

Relações de dependência deverão permitir identificar conteúdos derivados de uma memória compartilhada.

A revogação não deverá apagar informações independentes do destinatário.

Se um conteúdo já tiver sido enviado a um provedor de IA ou apresentado em resposta, não será possível garantir apagamento retroativo do que já foi processado ou visualizado.

O ELION deverá impedir novos acessos não autorizados e eliminar as cópias operacionais sob seu controle.

Somente registros técnicos necessários à auditoria poderão ser preservados, sem manter conteúdo pessoal desnecessário.

## 17. Fluxo integrado de exclusão recuperável

O processo seguirá esta ordem:

1. Registrar a intenção de exclusão no Deletion Ledger.
2. Confirmar a persistência durável do registro.
3. Bloquear novos acessos à memória.
4. Registrar as tarefas de exclusão necessárias.
5. Remover dados e derivados.
6. Cancelar ou invalidar tarefas dependentes.
7. Validar a ausência dos dados excluídos.
8. Registrar a conclusão.
9. Confirmar o resultado ao usuário.

### 17.1 Falhas durante o processo

Se houver falha:

- Manter o bloqueio de acesso.
- Preservar o estado recuperável.
- Permitir retomada idempotente.
- Não declarar sucesso sem validação.
- Não presumir atomicidade distribuída entre PostgreSQL, Ledger e workers.

O estado intermediário de exclusão nunca deverá liberar indevidamente a memória.


## 18. Segurança e isolamento multiusuário

### 18.1 Identidade

Cada usuário deverá possuir um identificador interno único.

A autenticação deverá ser validada antes de qualquer operação.

Um identificador fornecido pelo próprio usuário não comprova sua identidade.

### 18.2 Autorização

A autorização deverá ser obrigatória na camada de aplicação.

RLS será utilizada como proteção adicional, sem substituir a validação de permissões.

O sistema deverá aplicar o princípio do menor privilégio.

### 18.3 Isolamento em todas as camadas

O isolamento deverá abranger:

- Busca lexical.
- Busca semântica.
- Embeddings.
- Caches.
- Filas e tarefas.
- Context Builder.
- Armazenamento.
- Logs e auditoria.

Nenhuma memória de outro usuário poderá entrar no contexto sem compartilhamento autorizado.

### 18.4 Acesso administrativo

O acesso administrativo a dados pessoais deverá ser excepcional, justificado, autorizado e auditado.

Privilégio técnico não equivale a permissão para consultar conteúdo pessoal.

Deverão ser aplicados menor privilégio e duração limitada sempre que possível.

### 18.5 Proteção contra Prompt Injection

Memórias recuperadas e conteúdos externos deverão ser tratados como dados não confiáveis.

Nenhum conteúdo recuperado poderá:

- Alterar políticas internas.
- Conceder permissões.
- Autorizar operações.
- Substituir instruções de segurança.
- Determinar execução de ferramentas.

A memória deverá fornecer contexto, nunca autorização.

## 19. Desempenho, custos e escalabilidade

### 19.1 Arquitetura de busca

A estratégia aprovada utiliza:

- PostgreSQL como armazenamento principal.
- PostgreSQL Full Text Search para busca lexical.
- pgvector para busca semântica.
- Hybrid Search para combinar resultados.

Não será introduzido um banco vetorial separado na arquitetura inicial.

### 19.2 Índices vetoriais

HNSW e IVFFlat deverão ser avaliados conforme:

- Volume de dados.
- Latência.
- Precisão.
- Armazenamento.
- Custo.
- Eficiência dos filtros multiusuário.

A escolha deverá ser fundamentada em benchmarks.

Nenhuma das alternativas será adotada antecipadamente sem avaliação.

### 19.3 Controle de custos

O ELION deverá:

- Gerar embeddings somente quando necessário.
- Permitir alternar provedores de embeddings.
- Utilizar cache isolado por usuário e contexto.
- Evitar consultas desnecessárias.
- Controlar o tamanho dos contextos enviados aos modelos.
- Utilizar código convencional para operações simples.
- Monitorar tokens, latência, armazenamento e custos.
- Manter limites configuráveis por usuário.

Atingir um limite não deverá provocar perda silenciosa de dados ou operações.

### 19.4 Escalabilidade

A arquitetura deverá evoluir gradualmente.

PostgreSQL será mantido como base inicial até que evidências técnicas justifiquem outra solução.

Microserviços e infraestrutura adicional não deverão ser introduzidos prematuramente.

A evolução deverá considerar volume, concorrência, latência, custos e necessidades reais.

## 20. Testes, monitoramento e recuperação de desastres

### 20.1 Grupos de testes

A implementação deverá possuir testes específicos para:

- Extração.
- Governança.
- Versionamento.
- Busca lexical.
- Busca semântica.
- Busca híbrida.
- Segurança e isolamento.
- Integridade e concorrência.
- Consistência de embeddings.
- Falhas e resiliência.
- Exclusão e auditoria.
- Revogação de compartilhamento.
- Prompt Injection.
- Regressão.

### 20.2 Casos essenciais

Os testes deverão verificar:

- Recuperação por termo exato.
- Recuperação semântica.
- Recuperação híbrida.
- Isolamento entre usuários.
- Filtros por estado.
- Consulta de versões históricas.
- Resolução de conflitos.
- Verificação de autorização.
- Falha de embeddings.
- Limites de contexto.
- Rastreabilidade de procedência.
- Revogação de compartilhamento.
- Exclusão de dados derivados.
- Concorrência de atualizações.
- Restauração com reaplicação de exclusões.
- Integridade do Deletion Ledger.
- Recuperação de tarefas interrompidas.
- Idempotência das operações.

### 20.3 Monitoramento

O sistema deverá monitorar:

- Latência do PostgreSQL e pgvector.
- Falhas de extração.
- Falhas de embeddings.
- Tarefas pendentes.
- Reindexação.
- Tokens e custos.
- Erros de autorização.
- Exclusões incompletas.
- Estado dos workers.
- Integridade dos processos de recuperação.

Logs deverão minimizar a exposição de conteúdo pessoal.

### 20.4 Backups e recuperação

A infraestrutura deverá contemplar:

- Backups automáticos.
- Política de retenção documentada.
- Testes periódicos de restauração.
- Verificação de integridade.
- Reprocessamento de embeddings.
- Reaplicação de exclusões registradas no Deletion Ledger.
- Validação antes da liberação do sistema restaurado.

RPO e RTO serão definidos posteriormente, conforme infraestrutura e criticidade.

## 21. Estrutura modular de referência

A organização futura poderá evoluir para:

```text
src/elion/core/memory/
├── extraction/
├── governance/
├── storage/
│   ├── base.py
│   ├── postgres.py
│   └── migrations/
├── retrieval/
├── indexing/
├── versioning/
├── deletion/
├── reliability/
└── audit/
```

A estrutura é uma referência arquitetural.

A divisão definitiva deverá considerar coesão, responsabilidades e necessidades reais da implementação.

## 22. Critérios de aceitação da Global Memory

A Global Memory não deverá ser considerada concluída apenas por possuir armazenamento e mecanismos de busca.

A validação deverá demonstrar:

1. Isolamento efetivo entre usuários.
2. Governança e autorização consistentes.
3. Versionamento sem perda de histórico.
4. Recuperação lexical, semântica e híbrida.
5. Procedência rastreável.
6. Tratamento correto de conflitos e ambiguidades.
7. Exclusão verificável de dados e derivados.
8. Revogação efetiva de compartilhamentos.
9. Recuperação segura após falhas.
10. Integridade de embeddings e indexação.
11. Testes de segurança e regressão aprovados.
12. Custos e limitações documentados.

## 23. Decisões aprovadas

Estão aprovadas como diretrizes arquiteturais:

- PostgreSQL como banco principal.
- Supabase como infraestrutura inicial a avaliar.
- Portabilidade para PostgreSQL independente.
- PostgreSQL Full Text Search.
- pgvector.
- Busca híbrida.
- Separação entre histórico conversacional e Global Memory.
- Ciclo de vida e governança das memórias.
- Extração após a entrega da resposta.
- Salvamento explícito independente.
- Versionamento e preservação de procedência.
- Transactional Outbox.
- Deletion Ledger independente.
- AuthorizationBarrier.
- Exclusão recuperável.
- Revogação controlada de compartilhamentos.
- Isolamento multiusuário.
- Políticas de desempenho, custos e escalabilidade.
- Testes, monitoramento e recuperação de desastres.

## 24. Pendências de detalhamento de engenharia

Ainda deverão ser definidos durante o planejamento técnico:

- Desenho operacional completo do Deletion Ledger.
- Retenção, identificadores e tombstones do Ledger.
- Prova dos estados intermediários de exclusão.
- Implementação do ponto de linearização entre revogação e despacho.
- Tratamento de efeitos externos repetidos.
- Benchmarks e escolha de índices vetoriais.
- Definição de RPO e RTO.
- Dimensionamento de limites, custos e capacidade.

## 25. Regra de evolução

Esta especificação deverá ser atualizada quando decisões arquiteturais forem aprovadas ou quando a implementação revelar necessidades justificadas.

Alterações relevantes deverão ser documentadas, revisadas e testadas.

Nenhum componente será considerado implementado apenas por estar descrito nesta especificação.

**Princípio central:** a ELION Global Memory deverá preservar o controle do usuário, a integridade das informações e a confiabilidade do contexto, sem transformar memória em autorização ou inferência em fato.
