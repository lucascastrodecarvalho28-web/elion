# ELION
# Arquitetura Técnica

**Versão:** 0.2
**Data:** 10 de novembro de 2026
**Status:** Arquitetura inicial parcialmente implementada

## 1. Objetivo

Definir a arquitetura técnica inicial do ELION, estabelecendo seus componentes, responsabilidades, tecnologias e regras de comunicação.

A arquitetura deverá permitir expansão, manutenção, segurança e substituição de fornecedores sem reconstrução completa do sistema.

## 2. Princípios arquiteturais

- Modularidade.
- Separação de responsabilidades.
- Independência dos fornecedores de IA.
- Segurança desde o início.
- Controle das ações pelo usuário.
- Registro de operações relevantes.
- Facilidade de testes e manutenção.
- Evolução gradual da arquitetura.

## 3. Tecnologias previstas

| Componente | Tecnologia |
|---|---|
| Linguagem principal | Python |
| Interface inicial | Telegram |
| Ambiente de desenvolvimento | GitHub Codespaces |
| Controle de versão | Git e GitHub |
| Banco de dados previsto | PostgreSQL |
| Plataforma de banco em avaliação | Supabase |
| Automações futuras | n8n |
| Inteligência artificial | APIs de modelos em nuvem |
| Testes | pytest |

As tecnologias ainda não implementadas serão consideradas propostas até sua validação.

## 4. Organização dos componentes

### 4.1 Interface

Responsável pela comunicação com o usuário.

Responsabilidades:
- Receber mensagens.
- Enviar respostas.
- Receber áudios futuramente.
- Enviar notificações.
- Identificar usuários autorizados.

Interface inicial: Telegram.

### 4.2 Núcleo ELION

Responsável pela coordenação geral do assistente.

Responsabilidades:
- Interpretar solicitações.
- Organizar o contexto.
- Selecionar ferramentas.
- Coordenar os módulos.
- Aplicar regras de permissões.
- Gerenciar erros e respostas.

O núcleo não deverá depender de um fornecedor específico de IA.

### 4.3 Inteligência artificial

Responsável pelo processamento inteligente.

Responsabilidades:
- Interpretar linguagem natural.
- Gerar respostas.
- Auxiliar na tomada de decisões.
- Identificar ferramentas necessárias.
- Trabalhar com diferentes fornecedores.

A integração deverá utilizar uma camada de abstração para facilitar a substituição de modelos.

### 4.4 Memória

Responsável pelo armazenamento e recuperação de informações autorizadas.

Categorias previstas:
- Preferências.
- Informações importantes.
- Histórico relevante.
- Contexto de projetos.
- Dados de tarefas.

A memória deverá possuir mecanismos de consulta, atualização e exclusão.

### 4.5 Ferramentas

Responsáveis pela execução de operações autorizadas.

Exemplos:
- Manipulação de arquivos.
- Consultas externas.
- Integrações digitais.
- Operações Python.
- Controle autorizado de dispositivos.

Cada ferramenta deverá possuir permissões definidas.

### 4.6 Automações

Responsável por tarefas programadas e integrações recorrentes.

Tecnologia em avaliação: n8n.

Exemplos:
- Lembretes.
- Notificações.
- Rotinas programadas.
- Monitoramento de eventos.

## 5. Fluxo geral de funcionamento

1. O usuário envia uma solicitação.
2. A interface recebe a mensagem.
3. O núcleo ELION interpreta a solicitação.
4. O contexto necessário é recuperado da memória.
5. A inteligência artificial processa a solicitação.
6. O núcleo verifica se alguma ferramenta é necessária.
7. As permissões são verificadas.
8. A operação autorizada é executada.
9. O resultado é organizado.
10. A resposta é enviada ao usuário.
11. Operações relevantes são registradas.

## 6. Estrutura inicial de diretórios

```text
elion/
├── docs/
│   ├── documento-mestre.md
│   └── arquitetura.md
├── src/
│   └── elion/
│       ├── __init__.py
│       └── core/
│           └── __init__.py
├── tests/
├── main.py
├── requirements.txt
├── README.md
└── .gitignore
```

## 7. Segurança

- Autenticação de usuários.
- Proteção de credenciais.
- Variáveis de ambiente para segredos.
- Lista de ferramentas autorizadas.
- Confirmação para operações sensíveis.
- Registro de operações.
- Separação dos dados por usuário.
- Mecanismo de interrupção de operações.
- Nenhuma memória será considerada autorização automática.

## 8. Estratégia de banco de dados

PostgreSQL será a tecnologia de armazenamento estruturado prevista.

O Supabase será avaliado como plataforma de hospedagem e gerenciamento.

A estrutura deverá permitir separar:
- Usuários.
- Memórias.
- Conversas.
- Configurações.
- Tarefas.
- Registros de operações.

A implementação do banco será realizada em etapa posterior.

## 9. Estratégia de testes

Os módulos deverão possuir testes independentes.

Critérios:
- Funcionamento correto.
- Tratamento de erros.
- Validação de entradas.
- Verificação de permissões.
- Proteção de dados.
- Integração entre componentes.

Ferramenta prevista: pytest.

## 10. Estratégia de desenvolvimento

O desenvolvimento será incremental.

Ordem prevista:

1. Fundação do projeto.
2. Núcleo básico.
3. Integração com Telegram.
4. Integração com IA.
5. Memória.
6. Ferramentas.
7. Voz.
8. Automações.
9. Expansão multiusuário.

## 11. Decisões pendentes

- Escolha definitiva do fornecedor de IA.
- Definição da arquitetura de memória.
- Aprovação do Supabase.
- Escolha da biblioteca de integração com Telegram.
- Definição do mecanismo de autenticação.
- Política de retenção de dados.
- Estratégia de hospedagem de produção.

## 12. Regra de evolução

Toda alteração arquitetural relevante deverá ser analisada, testada e documentada.

As decisões aprovadas deverão ser refletidas nesta documentação.

**Princípio técnico:** o ELION deverá manter seu núcleo, memória, permissões e ferramentas independentes dos modelos de inteligência artificial utilizados.

## 13. Implementação atual da interface Telegram

A interface Telegram foi implementada como adaptador externo
ao núcleo ELION.

Componentes:
- `src/elion/interfaces/telegram.py`: adaptador.
- `main_telegram.py`: inicializador.
- `ElionAssistant`: processamento central.
- `SessionManager`: gerenciamento das sessões.
- `SQLiteConversationStorage`: memória persistente.

Fluxo:
1. Recebimento da atualização.
2. Verificação de conversa privada.
3. Verificação do ID na lista de autorizados.
4. Identificação interna `telegram:<ID>`.
5. Encaminhamento ao ElionAssistant.
6. Envio da resposta ao usuário.

As chamadas ao núcleo são serializadas no MVP devido ao estado
mutável compartilhado nos metadados de execução.

O inicializador seleciona o provedor por `ELION_PROVIDER`,
cria o SQLite e encerra o armazenamento ao finalizar.

A conexão real com Telegram e o uso de APIs reais ainda
aguardam validação operacional.

## 14. ELION Global Memory

A ELION Global Memory será o sistema responsável pelo armazenamento, organização, governança e recuperação de informações duradouras autorizadas pelo usuário.

Seu objetivo é fornecer contexto confiável ao núcleo ELION, preservando procedência, histórico, controle de acesso e integridade das informações.

### 14.1 Separação entre memória conversacional e Global Memory

A arquitetura deverá distinguir dois sistemas:

**Persistência conversacional:**
- Armazena conversas e sessões.
- Mantém o histórico necessário à continuidade das interações.
- Atualmente utiliza `SQLiteConversationStorage`.
- Não representa, por si só, a memória semântica de longo prazo.

**ELION Global Memory:**
- Armazena informações consideradas úteis para interações futuras.
- Possui extração, classificação, governança e versionamento próprios.
- Permite recuperação lexical, semântica e híbrida.
- Mantém procedência, autorização e histórico das informações.
- Será implementada em etapa posterior.

A Global Memory não substituirá automaticamente o armazenamento conversacional existente.

### 14.2 Princípios

A Global Memory deverá respeitar:

- O usuário é proprietário de suas memórias.
- A memória não concede autorização para executar ações.
- Inferências não poderão ser apresentadas como fatos declarados.
- Informações sensíveis exigem confirmação explícita.
- Contradições não poderão substituir informações automaticamente.
- Atualizações deverão preservar versões anteriores.
- Dados de usuários diferentes deverão permanecer isolados.
- Conteúdos externos e memórias recuperadas serão tratados como dados não confiáveis.
- Operações relevantes deverão possuir rastreabilidade.

### 14.3 Extração e classificação

A extração automática deverá ocorrer após a entrega da resposta ao usuário.

Os resultados serão classificados como:

- `candidate`: possível memória duradoura.
- `temporary_context`: informação útil durante uma tarefa ou projeto.
- `discarded`: informação sem utilidade futura identificável.

O salvamento explícito deverá possuir fluxo independente e persistente.

Informações sensíveis exigirão confirmação explícita, conforme a especificação da Global Memory.

### 14.4 Ciclo de vida e versionamento

As memórias utilizarão os seguintes estados:

- `pending`
- `active`
- `superseded`
- `archived`
- `expired`
- `deleted`

Atualizações deverão preservar o histórico.

Contradições, ambiguidades e mudanças de contexto deverão ser tratadas sem sobrescrita silenciosa.

A procedência deverá ser mantida por versão.

## 15. Arquitetura técnica da Global Memory

### 15.1 Armazenamento

PostgreSQL será a base principal da Global Memory.

Supabase será avaliado como infraestrutura inicial, mantendo a possibilidade de utilização de PostgreSQL independente.

A arquitetura deverá preservar portabilidade e evitar dependência desnecessária de funcionalidades proprietárias.

### 15.2 Busca lexical e semântica

A estratégia aprovada será a busca híbrida (Hybrid Search), combinando:

- PostgreSQL Full Text Search (FTS): recuperação lexical.
- pgvector: armazenamento e recuperação de embeddings.
- Ranking híbrido: combinação dos resultados lexicais e semânticos.

Não será adotado um banco vetorial separado na arquitetura inicial.

Os pesos e critérios de ranking deverão ser calibrados por testes e benchmarks.

### 15.3 Embeddings e indexação

Os embeddings deverão estar associados às versões exatas das memórias.

Seus metadados deverão identificar provedor, modelo, versão e dimensões.

A geração e indexação poderão ocorrer de forma assíncrona.

O sistema deverá identificar o estado da indexação e permitir recuperação após falhas.

Os provedores de embeddings deverão ser intercambiáveis.

### 15.4 Construção de contexto

O Context Builder será responsável por selecionar e organizar as informações recuperadas antes de encaminhá-las ao núcleo ELION.

Deverá:

- Selecionar informações relevantes.
- Respeitar propriedade e autorização.
- Preservar procedência.
- Evitar duplicações.
- Considerar estados e versões.
- Sinalizar conflitos.
- Respeitar limites configuráveis de contexto.

A memória completa não deverá ser despejada indiscriminadamente nos prompts.

### 15.5 Organização modular proposta

A estrutura poderá evoluir para:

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

Essa estrutura é uma referência arquitetural e não representa módulos já implementados.

## 16. Segurança e confiabilidade da Global Memory

### 16.1 Transactional Outbox

O PostgreSQL será utilizado inicialmente para implementar a Transactional Outbox.

Ela deverá registrar operações assíncronas de maneira persistente, com recuperação, retry e idempotência.

Não será introduzido Redis ou RabbitMQ sem necessidade técnica demonstrada.

### 16.2 Deletion Ledger

O Deletion Ledger deverá manter registros independentes e protegidos das operações de exclusão.

Sua função será permitir reaplicar exclusões após restaurações de backups.

A independência deverá abranger o banco operacional e seu domínio de falha.

A integridade do Ledger deverá ser verificada antes de declarar uma exclusão concluída ou liberar uma restauração.

### 16.3 AuthorizationBarrier

O AuthorizationBarrier será responsável por verificar autorizações antes do despacho de informações compartilhadas para provedores externos.

Revogações deverão impedir novos usos não autorizados e invalidar contextos preparados, caches e tarefas pendentes relacionados.

Não será prometido apagamento retroativo de informações já processadas por provedores externos.

### 16.4 Isolamento e autorização

A autorização deverá ser aplicada na camada de negócio.

RLS será uma camada adicional de proteção.

O isolamento deverá abranger armazenamento, buscas, embeddings, caches, filas, Context Builder e auditoria.

O acesso administrativo a dados pessoais será excepcional, justificado, autorizado e auditado.

### 16.5 Recuperação de falhas

A arquitetura deverá contemplar:

- Recuperação de tarefas interrompidas.
- Idempotência de operações.
- Reprocessamento de embeddings.
- Fallback lexical quando embeddings estiverem indisponíveis.
- Verificação de integridade.
- Backups e restauração.
- Reaplicação de exclusões após restauração.
- Monitoramento de falhas e operações pendentes.

A implementação deverá ser validada por testes de segurança, integridade, concorrência, isolamento e recuperação.

A especificação técnica detalhada está documentada em `docs/memoria-global.md`.

Nenhum componente descrito nesta seção deverá ser considerado implementado apenas por constar na arquitetura.

