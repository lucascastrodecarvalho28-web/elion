# ELION | Plano de Evolução Técnica

**Versão:** 1.0
**Data:** 10 de dezembro de 2026
**Status:** Planejamento

## 1. Objetivo

Transformar o diagnóstico da auditoria técnica em tarefas verificáveis, com critérios de conclusão e testes de aceitação.

Nenhuma implementação deve começar sem compreender as dependências e os riscos envolvidos.

## 2. Ordem de execução

1. Segurança e integridade.
2. Governança e autorizações.
3. Integração com o Assistant.
4. Inteligência semântica.
5. Rastreabilidade e operação.

## 3. Etapa 1: Segurança e integridade

| ID | Tarefa | Critério de conclusão |
|---|---|---|
| SEC-01 | Auditar permissões efetivas | Backend acessa somente o necessário |
| SEC-02 | Revisar funções SECURITY DEFINER | Dono, search_path e EXECUTE validados |
| SEC-03 | Validar isolamento entre usuários | Nenhum usuário acessa memória alheia |
| SEC-04 | Revisar integridade transacional | Falhas não deixam dados parciais |
| SEC-05 | Revisar credenciais e conexões | Segredos protegidos e TLS adequado |

## 4. Etapa 2: Governança e autorizações

| ID | Tarefa | Critério de conclusão |
|---|---|---|
| GOV-01 | Definir fluxo de extração | Candidatos produzidos com origem identificada |
| GOV-02 | Completar regras de promoção | Natureza e sensibilidade respeitadas |
| GOV-03 | Implementar confirmação | Memórias pendentes exigem autorização válida |
| GOV-04 | Completar ciclo de autorização | Conceder, negar, revogar e expirar |
| GOV-05 | Implementar expiração operacional | Registros vencidos não são tratados como válidos |
| GOV-06 | Validar propriedade dos recursos | Proprietário da autorização e recurso conferidos |

## 5. Etapa 3: Integração com Assistant

| ID | Tarefa | Critério de conclusão |
|---|---|---|
| INT-01 | Definir contrato de integração | Assistant recebe serviços de memória |
| INT-02 | Recuperar memórias relevantes | Informações autorizadas chegam ao contexto |
| INT-03 | Separar histórico e memória | SQLite e Global Memory têm responsabilidades claras |
| INT-04 | Integrar governança | Novas memórias passam pelas regras |
| INT-05 | Integrar autorizações | Operações sensíveis respeitam consentimento |
| INT-06 | Testar isolamento | Contexto nunca mistura usuários |

## 6. Etapa 4: Inteligência semântica

| ID | Tarefa | Critério de conclusão |
|---|---|---|
| SEM-01 | Definir contrato dos provedores | Provedores intercambiáveis |
| SEM-02 | Selecionar provedor inicial | Custo, qualidade e dimensões avaliados |
| SEM-03 | Preparar pgvector | Extensão e índices validados |
| SEM-04 | Implementar indexação | Memórias geram vetores persistentes |
| SEM-05 | Implementar busca semântica | Recuperação por similaridade funcional |
| SEM-06 | Avaliar busca híbrida | Combinação de busca textual e vetorial |

## 7. Etapa 5: Rastreabilidade

| ID | Tarefa | Critério de conclusão |
|---|---|---|
| OBS-01 | Definir eventos de auditoria | Ações sensíveis registradas |
| OBS-02 | Persistir execuções | Histórico de execução consultável |
| OBS-03 | Registrar custos | Consumo por provedor e execução |
| OBS-04 | Monitorar falhas | Erros e indisponibilidade identificáveis |

## 8. Regras de aprovação

Cada tarefa deverá passar por:

1. Implementação revisada.
2. Testes unitários aprovados.
3. Testes de integração aprovados quando aplicáveis.
4. Documentação atualizada.

Código escrito não significa tarefa concluída.

## 9. Primeira missão

Começar pela SEC-01: auditoria das permissões efetivas do banco.

A revisão deverá considerar migrations, grants, policies e papéis PostgreSQL.

Nenhuma operação no banco remoto será realizada sem autorização explícita.

## 10. Princípio de continuidade

Primeiro integridade e segurança; depois governança; em seguida integração; por último, expansão inteligente.

**ELION: inteligência conectada. Ações com propósito. Controle nas mãos do usuário.**
