# Contrato da ponte Android (elion-v1)

**Versão:** 1.1
**Data:** 30/12/2026
**Status:** Contrato implementado no servidor e validado localmente na A.6 e por testes automatizados. Este documento descreve o protocolo para o cliente Android; não representa validação com aparelho físico nem com serviço externo real.

## 1. Escopo e transporte

- O servidor local escuta em `127.0.0.1:8000`, `workers=1`, sem TLS, e `main_server.py` usa o provedor `mock` nesta etapa. No teste pessoal por USB, o celular usa `adb reverse tcp:8000 tcp:8000` e acessa `http://127.0.0.1:8000`.
- Todas as rotas são `POST`, exceto `GET /health`.
- Corpos e respostas usam JSON em UTF-8. O corpo assinado é sempre o conjunto de bytes exatamente enviado ou recebido; o cliente deve serializar uma única vez e reutilizar os mesmos bytes.
- Erros do servidor retornam o schema único `{"code":"<codigo>","detail":"<mensagem>"}` com `Cache-Control: no-store`. Todas as respostas de `/auth/*` e `/chat` enviam `Cache-Control: no-store`; `GET /health` em `200` não envia `Cache-Control: no-store`.
- Em `/auth/*` e `/chat`, query string não vazia ou divergência entre `raw_path` e `path` é recusada com `400` (`invalid_request`).
- Limite de corpo: 8192 bytes (8 KiB) por requisição em `/auth/*` e `/chat` (inclusive envio em blocos/`chunked`). Corpo maior é recusado com `413` (`payload_too_large`). `GET /health` não lê corpo.
- O servidor não aceita campos extras (`extra="forbid"`), tipos errados, campos faltando nem bytes extras depois do JSON. `expires_in` é obrigatório no desafio, inteiro positivo.
- Chaves JSON duplicadas não são rejeitadas pelo servidor: ele aceita a última ocorrência. O parser do cliente é mais estrito e recusa duplicatas antes de usar a resposta.

## 2. Identidade e sessão

- O pareamento vincula a chave pública do aparelho ao UUID do proprietário configurado no servidor (`ELION_PAIRING_OWNER_ID`).
- O chat usa esse UUID como `user_id` da sessão principal. Com o mesmo proprietário e o mesmo banco de conversas, aparelho e Telegram compartilham identidade e histórico; o app não guarda histórico local.
- A chave privada ECDSA P-256 fica no `AndroidKeyStore` do aparelho, sem exportação. O app guarda apenas o `device_id` pareado e o apaga ao desvincular.

## 3. Mensagem assinada

Formato: array JSON compacto UTF-8, sem espaços, com sete strings:

```json
["elion-v1","<device_id>","<nonce_hex>","<purpose>","<method>","<path>","<sha256_hex_do_corpo>"]
```

- `device_id`: UUID em minúsculas, 36 caracteres.
- `nonce_hex`: 64 caracteres hexadecimais minúsculos (32 bytes) recebidos do desafio.
- `purpose`: `pair` ou `authenticate`.
- `method` e `path`: método HTTP e caminho assinados, por exemplo `POST` e `/auth/pair` ou `/chat`.
- Último campo: SHA-256 em hexadecimal minúsculo dos bytes exatos do corpo.
- Assinatura: ECDSA P-256 com SHA-256, em DER (8 a 72 bytes; 16 a 144 caracteres hexadecimais minúsculos). O comprimento varia.
- Cabeçalhos da prova: `X-Elion-Device-Id`, `X-Elion-Challenge`, `X-Elion-Signature`. No pareamento também `X-Elion-Public-Key`: ponto não comprimido `04||X||Y` (65 bytes, 130 caracteres hexadecimais minúsculos).
- Cada desafio vale 60 segundos e é consumido uma única vez. Replay é recusado com `401`.

## 4. Rotas

### 4.1 `GET /health`

- Resposta `200 {"status":"ok"}` (sem `Cache-Control: no-store`).
- Erros possíveis: `405` (`method_not_allowed`), `500` (`internal_error`), `503` (`service_unavailable`, quando `AdmissionMiddleware` está fora de admissão no modo `--joint`).

### 4.2 `POST /auth/challenge`

- Pareamento: corpo `{"purpose":"pair","public_key":"04<128 hex>"}` (sem campos extras).
- Autenticação: corpo `{"purpose":"authenticate","device_id":"<UUID>"}`.
- Resposta `200`:

```json
{"device_id":"<UUID>","challenge":"<64 hex>","expires_in":60}
```

- Erros: `400` (`invalid_request`: JSON/schema inválido, query string ou `raw_path` divergente), `401` (`unauthorized`: aparelho desconhecido/revogado ou ponto P-256 fora da curva), `405` (`method_not_allowed`), `413` (`payload_too_large`), `422` (`invalid_request`, rede defensiva do FastAPI), `429` (`rate_limited`: limite de 60 desafios por minuto), `500` (`internal_error`), `503` (`service_unavailable`).

### 4.3 `POST /auth/pair`

- Corpo: bytes UTF-8 do código de pareamento (formato `XXXX-XXXX-XXXX-XXXX`, até 19 caracteres imprimíveis, sem iniciar com `{` ou `[`).
- Cabeçalhos: os três de prova mais `X-Elion-Public-Key`.
- `purpose` assinado: `pair`; método `POST`; caminho `/auth/pair`.
- Sucesso: `201 {"paired":true,"device_id":"<UUID>"}`.
- Erros: `400` (`invalid_request`: corpo inválido, query string/`raw_path` divergente ou cabeçalhos `X-Elion-*` ausentes/duplicados/malformados), `401` (`unauthorized`: código ou prova recusada), `405` (`method_not_allowed`), `413` (`payload_too_large`), `422` (`invalid_request`, rede defensiva), `429` (`rate_limited`: limite de 5 tentativas por minuto), `500` (`internal_error`), `503` (`service_unavailable`).
- O código vale 5 minutos (300 s) e permite até 5 tentativas.

### 4.4 `POST /auth/check`

- Cabeçalhos de prova com `purpose` assinado `authenticate`, método `POST`, caminho `/auth/check`.
- Corpo: vazio **ou** `{}` (`CheckBody`, sem campos extras).
- Sucesso: `200 {"authenticated":true}`.
- Erros: `400` (`invalid_request`: corpo diferente de vazio/`{}`, query string/`raw_path` divergente ou cabeçalhos `X-Elion-*` ausentes/duplicados/malformados), `401` (`unauthorized`: prova ou aparelho recusado), `405` (`method_not_allowed`), `413` (`payload_too_large`), `422` (`invalid_request`, rede defensiva), `429` (`rate_limited`: limite de 5 tentativas por minuto), `500` (`internal_error`), `503` (`service_unavailable`).

### 4.5 `POST /chat`

- Corpo: `{"request_id":"<UUID>","message":"<texto>"}` sem campos extras. Mensagem não vazia (após `strip()`) e com até 4000 caracteres.
- Cabeçalhos de prova com `purpose` assinado `authenticate`, método `POST`, caminho `/chat` e o hash dos bytes exatos do corpo.
- Sucesso: `200 {"response":"<texto>"}`.
- Erros:
  - `400` (`invalid_request`): corpo/JSON/`request_id`/`message` inválido ou query string/`raw_path` divergente.
  - `401` (`unauthorized`): prova/aparelho recusado **ou** cabeçalhos `X-Elion-*` ausentes/duplicados/malformados. *(Diferença intencional em relação a `/auth/pair` e `/auth/check`, onde cabeçalhos `X-Elion-*` ausentes/duplicados/malformados retornam `400`.)*
  - `405` (`method_not_allowed`): método diferente de `POST`.
  - `409` (`conflict`): conflito de idempotência (ver seção 5).
  - `413` (`payload_too_large`): corpo maior que 8 KiB.
  - `422` (`invalid_request`): rede defensiva do FastAPI.
  - `429` (`rate_limited`): limite de 20 chats por minuto por proprietário.
  - `500` (`internal_error`): erro interno ou resposta inválida do assistente.
  - `502` (`provider_unavailable`): falha de provedor (inclui timeout), ausência de modelo ou replay em cache de `502`.
  - `503` (`service_unavailable`): registro de pareamento ausente, falha de `OSError`/`sqlite3.Error`, cancelamento antes do trabalho iniciar ou servidor fora de admissão no modo `--joint`.

## 5. Idempotência

- A chave de idempotência é `(owner_id, request_id)` vinculada ao `SHA-256` dos **bytes exatos** do corpo (`body_hash`), isolada por proprietário e compartilhada entre aparelhos do mesmo proprietário.
- O cliente gera um `request_id` por mensagem e mantém o mesmo `request_id` e os mesmos bytes em caso de reenvio.
- **Desafio e cota:** cada tentativa, inclusive o reenvio idempotente, precisa de um novo desafio (`/auth/challenge`) e de uma nova assinatura (o desafio anterior é consumido e não pode ser reutilizado) e consome a cota de 20 req/min de `/chat` (inclusive replay e `409`).
- **Replay (`status = 'done'` dentro de 24 h / `86400` s):** mesmo proprietário, mesmo `request_id` e mesmo `body_hash` devolvem o resultado guardado (`200` com a mesma resposta ou `502` `provider_unavailable`), sem reexecutar o provedor nem duplicar o histórico.
- **Conflito (`409 conflict`):** ocorre quando há (1) mesmo `request_id` com corpo diferente, (2) requisição ainda em andamento (`in_progress`) ativa neste processo, ou (3) reserva em estado terminal `unknown` (gerada quando o processo reinicia durante `in_progress`, ou quando uma exceção ocorre sem prova de que o histórico permaneceu intacto, incluindo falha em `finish_chat`).
- **Expiração:** somente registros `done` expiram (24 h). Registros `in_progress` e `unknown` **nunca expiram por tempo** — a limpeza filtra exclusivamente `WHERE status = 'done'`, mesmo havendo `IDEMPOTENCY_IN_PROGRESS_TTL = 120` gravado na coluna `expires_at`.
- **Liberação em `500`:** a chave só é liberada (`release_chat`) quando o assistente devolve resultado inválido ou quando a exceção é seguida de prova de que o histórico permaneceu inalterado (`_history_state`). Sem essa prova, a reserva é preservada e reenvios recebem `409` sem reexecutar o turno.

| Cenário observado pelo cliente | Ação esperada do cliente |
|---|---|
| Falha de rede / timeout local sem resposta HTTP | Reenviar com o **mesmo `request_id` e mesmos bytes**, solicitando novo desafio. |
| `200` (original ou replay) | Concluir o turno com a resposta recebida. |
| `502` (`provider_unavailable`) | Resultado terminal em cache por 24 h (inclui timeout do provedor). Para tentar novamente, gerar **novo `request_id`**. |
| `500` (`internal_error`) | Pode reenviar com o **mesmo `request_id` e mesmos bytes**: reexecuta se a chave foi liberada ou retorna `409` se o estado ficou indeterminado. |
| `409` (`conflict`) | Não repetir em loop automático e nunca reutilizar o mesmo `request_id` com outro texto. Para nova tentativa/mensagem, gerar **novo `request_id`**. |

## 6. Limites

| Limite | Valor atual | Escopo | Quando estoura |
|---|---|---|---|
| Corpo HTTP (`/auth/*`, `/chat`) | `8192` bytes (8 KiB) | Por requisição (inclui `chunked`) | `413` (`payload_too_large`); em `/auth/*`, conta na janela da rota |
| Mensagem (`/chat`) | `1` a `4000` caracteres (não só espaços) | Por requisição | `400` (`invalid_request`); conta na cota de `/chat` |
| Código de pareamento (`/auth/pair`) | Até `19` chars UTF-8 imprimíveis (não inicia com `{`/`[`); TTL `300` s; `5` tentativas | Por código emitido | Formato bruto inválido: `400` (`invalid_request`); errado/expirado/esgotado: `401` (`unauthorized`) |
| Validade do desafio | `60` s, uso único | Por desafio emitido | `401` (`unauthorized`) |
| Rate limit `/auth/challenge` | `60` req / `60` s | Global no processo (memória, `workers=1`); conta pendentes + **todas** as respostas | `429` (`rate_limited`) |
| Rate limit `/auth/pair` | `5` req / `60` s | Global no processo (memória, `workers=1`); conta pendentes + respostas `>= 400` (`201` não entra) | `429` (`rate_limited`) |
| Rate limit `/auth/check` | `5` req / `60` s | Global no processo (memória, `workers=1`); conta pendentes + respostas `>= 400` (`200` não entra) | `429` (`rate_limited`) |
| Rate limit `/chat` | `20` req / `60` s | Por `owner_id` em memória no processo (`workers=1`, compartilhada entre aparelhos); pós-autenticação (`401` anônimo não conta; `200`, `400`, `409`, `500`, `502` e replay contam) | `429` (`rate_limited`) |
| Timeout do provedor de IA (servidor) | `30.0` s padrão (`ELION_PROVIDER_TIMEOUT_SECONDS`) | Por turno em `ElionAssistant` *(hoje `main_server.py` usa `mock`)* | `502` (`provider_unavailable`) em cache por 24 h, sem gravar histórico |
| Retenção de idempotência (`/chat`) | `24` h (`86400` s) para `done`; sem expiração para `in_progress`/`unknown` | Por `(owner_id, request_id)` em SQLite | Após 24 h, `done` expira; `in_progress`/`unknown` seguem devolvendo `409` (`conflict`) |
| Limites do cliente Android *(informativo)* | Connect `5` s, Read `30` s, resposta máx. `65536` bytes (64 KiB) | Lado cliente (`ElionHttpClient.kt`) | Falha local `SERVICE_UNAVAILABLE` *(o servidor não impõe teto de saída)* |

## 7. Schema de erro único e classificação no app

Todas as respostas de erro HTTP da ponte (rotas, middlewares e handlers globais) retornam `Cache-Control: no-store` e o objeto JSON:

```json
{"code":"<codigo_estavel>","detail":"<mensagem_generica>"}
```

| HTTP | `code` | `detail` do servidor | Categoria no app | Mensagem estática sugerida |
|---|---|---|---|---|
| 400 | `invalid_request` | `Requisição inválida.` | requisição inválida | Requisição inválida. |
| 401 | `unauthorized` | `Autenticação recusada.` | não autorizado | Autenticação recusada. Pareie o aparelho novamente. |
| 404 | `not_found` | `Rota inexistente.` | resposta inválida | Resposta inválida do servidor. |
| 405 | `method_not_allowed` | `Método inválido.` | resposta inválida | Resposta inválida do servidor. |
| 409 | `conflict` | `Requisição em conflito.` | conflito | Requisição em conflito. Tente novamente com outra mensagem. |
| 413 | `payload_too_large` | `Corpo muito grande.` | corpo grande | Mensagem muito grande. |
| 422 | `invalid_request` | `Requisição inválida.` | requisição inválida | Requisição inválida. |
| 429 | `rate_limited` | `Limite de tentativas atingido.` | limite | Limite de tentativas atingido. Aguarde um pouco. |
| 500 | `internal_error` | `Erro interno.` | erro interno | Erro inesperado do servidor. |
| 502 | `provider_unavailable` | `Não foi possível obter resposta do provedor de IA.` | provedor indisponível | Não foi possível obter resposta do servidor. |
| 503 | `service_unavailable` | `Serviço indisponível.` | serviço indisponível | Serviço indisponível. |
| Outro `HTTPException` *(fallback)* | `request_rejected` | `Requisição recusada.` | — | Conforme faixa HTTP (`errorForStatus`). |

- **Segurança:** todo `401` usa sempre o mesmo `code` (`unauthorized`) e o mesmo `detail`, sem subcódigos, para não criar oráculo de enumeração entre aparelho desconhecido, revogado, código incorreto ou assinatura inválida.
- O app Android atual classifica erros pelo status HTTP e **ignora** o corpo JSON da resposta de erro; ele não deve exibir nem registrar `detail` cru.
- Resposta fora do formato ou campo inválido vira `"Resposta inválida do servidor."`, sem reproduzir o conteúdo recebido. Nenhuma chave de API, código de pareamento, nonce ou assinatura deve aparecer em log ou tela.

## 8. Versionamento e compatibilidade (`elion-v1`)

- **O que define `elion-v1`:** o literal `"elion-v1"` na mensagem assinada, as 5 rotas existentes (`/health`, `/auth/challenge`, `/auth/pair`, `/auth/check`, `/chat`), os cabeçalhos `X-Elion-*`, a prova ECDSA P-256 em DER com SHA-256 e os formatos de requisição, sucesso e erro descritos neste documento.
- **Pode mudar sem virar `elion-v2`:**
  - Adicionar campo novo opcional em respostas de erro (como `code`, preservando `detail` e o status HTTP).
  - Adicionar nova rota independente sem alterar as 5 existentes.
  - Ajustar parâmetros operacionais (timeouts, janelas de limite) e o texto descritivo de `detail`, preservando o status HTTP e o `code` *(observação: hoje `scripts/validar_ponte_a6.py` compara o `detail` literal do `409`)*.
- **Restrição atual de evolução em `elion-v1`:** o servidor atual rejeita campos extras em todas as requisições (`extra="forbid"`) e o app Android atual exige chaves exatas em todas as respostas de sucesso (`hasOnlyKeys` e igualdade literal em `/health` e `/auth/check`). Por isso, adicionar campo opcional em requisição ou em resposta `200`/`201` **quebra** a implementação atual enquanto ambos os lados não ignorarem campos desconhecidos — exige coordenação prévia ou `elion-v2`.
- **Exige `elion-v2`:**
  - Alterar o formato da mensagem assinada, a criptografia ou os cabeçalhos `X-Elion-*`.
  - Remover ou renomear campos existentes (inclusive `code` ou `detail`).
  - Alterar tipos ou formatos validados.
  - Mudar o status HTTP ou a semântica de um `code` existente.
  - Remover ou alterar método/caminho de qualquer uma das 5 rotas.

## 9. Revogação

A revogação é feita no servidor, por aparelho, com `main_pairing.py revoke <device_id>`. Depois de revogado, o aparelho recebe `401` (`unauthorized`) em `/auth/challenge` e `/chat`. O app deve apagar o `device_id` local e voltar ao pareamento.
