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
