# ELION
# Documento Mestre do Projeto

**Versão:** 0.3  
**Última atualização:** 10 de novembro de 2026  
**Status:** Em desenvolvimento  
**Nome oficial de trabalho:** ELION

---

## 1. Visão geral

ELION será um assistente pessoal inteligente, desenvolvido para conectar inteligência artificial, memória, ferramentas, automações, serviços digitais e dispositivos.

Seu propósito é compreender solicitações, manter contexto, auxiliar nas decisões, executar tarefas autorizadas e interagir com o usuário por texto e voz.

O projeto terá duas finalidades:

- **Pessoal:** construir um assistente completo para produtividade, organização, informação e tarefas cotidianas.
- **Comercial:** desenvolver uma arquitetura que futuramente permita oferecer o sistema a outras pessoas ou empresas.

## 2. Identidade e decisões oficiais

| Elemento | Decisão |
|---|---|
| Nome | ELION |
| Identidade visual | Minimalista |
| Linguagem principal | Python |
| Desenvolvimento | Assistido por equipe de IAs |
| Ambiente inicial | GitHub Codespaces |
| Repositório | GitHub privado |
| Interface inicial | Telegram |
| Inteligência artificial | Modelos em nuvem intercambiáveis |
| Banco de dados | Supabase/PostgreSQL, em avaliação |
| Automações | n8n, em avaliação |
| Investimento inicial | Prioridade para ferramentas gratuitas |

O ELION deverá evitar dependência permanente de um único fornecedor de inteligência artificial.

A disponibilidade de marca, domínio e redes sociais deverá ser investigada antes de um lançamento público.

## 3. Missão

Criar um assistente inteligente, confiável, expansível e seguro, capaz de transformar solicitações em informações úteis, decisões organizadas e ações concretas.

## 4. Equipe de desenvolvimento com IA

O desenvolvimento será realizado com ferramentas de IA complementares.

### ChatGPT: professor e arquiteto

- Planejamento do projeto.
- Organização da arquitetura.
- Explicação de conceitos e código.
- Documentação.
- Orientação de programação.
- Análise de problemas e acompanhamento do desenvolvimento.

### Sol: especialista de apoio

- Análise de problemas complexos.
- Revisão de decisões técnicas.
- Raciocínio sobre arquitetura.
- Segunda opinião em depuração e implementação.
- Avaliação crítica de soluções.

### Codex: engenheiro de software

- Implementação de funcionalidades.
- Edição e organização de arquivos.
- Execução de testes.
- Revisão de código.
- Identificação e correção de problemas.
- Trabalho integrado ao repositório, conforme os recursos disponíveis.

**Regra de colaboração:** nenhuma ferramenta será considerada infalível. Alterações relevantes deverão ser testadas, revisadas e documentadas. O usuário continuará participando das decisões e aprendendo durante o processo.

## 5. Arquitetura inicial

### 5.1 Interface

- Telegram como primeira interface.
- Comunicação por texto.
- Recebimento e envio de áudio.
- Notificações e comandos.
- Possibilidade futura de aplicativo próprio.

### 5.2 Inteligência artificial

- Integração com modelos na nuvem.
- Interpretação de solicitações.
- Seleção de ferramentas.
- Possibilidade de alternar fornecedores.
- Tratamento de erros e incertezas.

A arquitetura deverá permitir a integração de diferentes provedores por meio de suas APIs oficiais.

Provedores candidatos à avaliação:

- OpenAI.
- Anthropic.
- Google.
- DeepSeek.
- Modelos locais de código aberto.

A lista é evolutiva e não representa uma garantia de integração ou disponibilidade.

### 5.3 Memória

- Preferências autorizadas.
- Informações importantes.
- Histórico relevante.
- Contexto de tarefas e projetos.
- Possibilidade de consultar, corrigir e apagar dados.

A memória deverá ser organizada para permitir recuperação contextual e evolução futura.

### 5.4 Automação

- Integração com n8n.
- Lembretes e tarefas programadas.
- Integrações externas.
- Rotinas automatizadas com permissões.

### 5.5 Execução de tarefas

- Python como base.
- Manipulação autorizada de arquivos.
- Integração com ferramentas e serviços.
- Controle autorizado de computador.
- Registro de operações.

### 5.6 Voz

- Transcrição de áudio.
- Respostas faladas.
- Interação por voz.
- Conversação mais natural em etapas futuras.

### 5.7 Banco de dados

- Avaliação do Supabase.
- PostgreSQL para dados estruturados.
- Separação de usuários, memória, configurações e registros.
- Avaliação futura de pgvector para armazenamento e recuperação vetorial.

## 6. Ambiente de desenvolvimento

O projeto será desenvolvido inicialmente em ambiente de nuvem.

- Utilizar GitHub Codespaces ou ambiente equivalente.
- Manter o código em repositório privado.
- Utilizar computadores de terceiros somente mediante autorização.
- Não instalar programas sem permissão.
- Não deixar credenciais ou sessões abertas em equipamentos compartilhados.
- Utilizar notebook próprio futuramente para ampliar as possibilidades locais.

## 7. Segurança e permissões

- Acesso restrito a usuários autorizados.
- Credenciais protegidas e nunca publicadas no repositório.
- Ferramentas disponíveis por lista de permissões.
- Confirmação explícita para operações sensíveis.
- Registro das ações executadas.
- Mecanismo de interrupção de operações.
- Separação dos dados e das memórias de diferentes usuários.
- A memória nunca será interpretada como autorização automática.

### 7.1 Segurança contra instruções maliciosas e execução indevida

- Todo conteúdo externo deverá ser considerado não confiável até ser validado.
- Implementar defesas contra Prompt Injection direto e indireto.
- Instruções encontradas em conteúdos externos não poderão modificar políticas, permissões ou regras internas do ELION.
- Conteúdos externos não poderão conceder autorização para executar ferramentas ou operações.
- A execução de ações deverá respeitar as permissões e políticas internas.
- Operações sensíveis deverão exigir confirmação explícita quando aplicável.
- Implementar validação e tratamento de entradas e saídas das ferramentas.
- Registrar eventos relevantes de segurança para auditoria.

### 7.2 Proteção de credenciais nos registros

O ELION deverá reduzir o risco de exposição acidental de credenciais em logs.

Diretrizes:

- Redigir tokens, chaves de API, senhas e outros campos sensíveis reconhecidos.
- Aplicar proteção aos registros de logging da aplicação.
- Sanitizar campos adicionais e estruturas de dados suportadas.
- Preservar informações operacionais que não sejam sensíveis sempre que possível.
- Não considerar a redação automática uma autorização para registrar credenciais brutas.
- Documentar limitações dos mecanismos de detecção.

A proteção de logs é uma camada complementar. Não substitui o armazenamento seguro de segredos, o controle de acesso ou a revisão dos dados registrados.

## 8. Fases de desenvolvimento

### Fase 0: Fundação

- Identidade e documentação.
- Repositório.
- Arquitetura.
- Ambiente de desenvolvimento.
- Padrões de segurança e testes.

### Fase 1: ELION 1.0

- Bot no Telegram.
- Integração com IA.
- Conversação.
- Memória básica.
- Lembretes e notificações.

### Fase 2: Voz

- Recebimento de áudios.
- Transcrição.
- Respostas faladas.
- Melhoria da experiência de conversação.

### Fase 3: Ações

- Ferramentas Python.
- Manipulação de arquivos.
- Ações autorizadas no computador.
- Registros de execução.

### Fase 4: Inteligência operacional

- Agenda.
- E-mail.
- Pesquisa.
- Integrações externas.
- Tarefas recorrentes.
- Monitoramento.

### Fase 5: Produto e expansão

- Interface própria.
- Painel de controle.
- Gestão de usuários.
- Permissões individuais.
- Arquitetura multiusuário.
- Testes de segurança e escalabilidade.
- Avaliação comercial.

## 9. Estratégia financeira

O objetivo inicial é desenvolver com investimento mínimo.

- Priorizar ferramentas gratuitas.
- Avaliar cotas gratuitas de APIs e hospedagem.
- Evitar serviços pagos antes de validar sua necessidade.
- Monitorar custos de processamento, armazenamento e áudio.
- Planejar os custos de uma eventual operação comercial.

Custo zero permanente não será prometido.

## 10. Aprendizado técnico

Python será a linguagem principal.

O aprendizado acontecerá junto com a implementação de recursos reais.

A equipe de IA deverá:

- Explicar o código.
- Justificar decisões técnicas.
- Ajudar na depuração.
- Criar testes.
- Documentar soluções.
- Ensinar o usuário a compreender e avaliar o que está sendo desenvolvido.

O objetivo é construir autonomia técnica, não apenas gerar código.

## 11. Organização documental

Estrutura sugerida:

- `00-documento-mestre`
- `01-arquitetura`
- `02-desenvolvimento`
- `03-inteligencia-artificial`
- `04-memoria`
- `05-automacao`
- `06-interface`
- `07-seguranca`
- `08-custos-e-negocio`
- `09-marketing`
- `10-historico-e-versoes`

## 12. Critérios de sucesso

Cada fase deverá apresentar:

- Funcionalidades implementadas.
- Testes essenciais aprovados.
- Limitações documentadas.
- Segurança adequada ao nível de acesso.
- Documentação atualizada.
- Compreensão operacional pelo usuário.

## 13. Primeira missão oficial

Concluir a Fase 0: Fundação.

Entregáveis:

1. Identidade inicial do ELION.
2. Documento mestre.
3. Arquitetura técnica.
4. Repositório privado.
5. Ambiente de desenvolvimento.
6. Planejamento do primeiro protótipo.

Princípio central: construir um assistente que funcione de verdade, com segurança, transparência e capacidade de evolução.

---

## 14. Histórico de evolução e decisões posteriores

Esta seção registra decisões e avanços posteriores à estrutura inicial. O estado de implementação deve ser conferido na documentação técnica e nos testes do repositório.

### 14.1 Arquitetura de inteligência artificial

- A arquitetura passou a adotar os conceitos ELION Multi-Provider e ELION Intelligence Router.
- O objetivo é evitar dependência de um único fornecedor.
- A estrutura de provedores evolui de Provider Factory para Provider Manager.
- A seleção de modelos deverá considerar o perfil da tarefa, disponibilidade, custo, latência e critérios de qualidade.
- Integrações deverão utilizar APIs oficiais.

### 14.2 Memória e recuperação de conhecimento

- Planejamento de ELION Global Memory.
- Avaliação de PostgreSQL e Supabase.
- Planejamento de pgvector.
- Avaliação de recuperação semântica e híbrida, incluindo RAG.
- Separação de dados e memórias por usuário.

### 14.3 Segurança e confiabilidade

- Conteúdo externo tratado como não confiável.
- Defesas contra Prompt Injection direto e indireto.
- Proteção contra exposição acidental de credenciais nos logs.
- Humor e personalidade não poderão comprometer a confiabilidade.
- O ELION não deverá inventar comandos, instruções, resultados ou execuções.
- Não deverá declarar testes aprovados sem verificação.
- Erros e limitações deverão ser comunicados com transparência.

### 14.4 Expansões futuras em avaliação

- Sistema de agentes.
- Base de conhecimento.
- Monitoramento proativo.
- Recursos multimodais.
- Sistema de habilidades.
- Integração com casa inteligente.
- Evolução da integração com o projeto TCI-IA.

Essas possibilidades permanecem sujeitas a avaliação arquitetural, custos, segurança e necessidade real.

---

**Documento de referência:** este arquivo registra a visão, as decisões e os princípios do projeto. O estado efetivo das funcionalidades deverá ser acompanhado em `docs/estado-atual.md`, enquanto o planejamento de etapas deverá ser acompanhado em `docs/roadmap.md`.
