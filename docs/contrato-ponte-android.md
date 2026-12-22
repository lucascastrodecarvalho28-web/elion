# Contrato da ponte Android (elion-v1)

**Versão:** 1.0
**Data:** 22/12/2026
**Status:** Contrato implementado no servidor e validado localmente na A.6. Este documento descreve o protocolo para o cliente Android; não representa validação com aparelho real nem com serviço externo.

## 1. Escopo e transporte

- O servidor local escuta em `127.0.0.1:8000`, sem TLS. No teste pessoal por USB, o celular usa `adb reverse tcp:8000 tcp:8000` e acessa `http://127.0.0.1:8000`.
- Todas as rotas são `POST`, exceto `GET /health`.
- Corpos e respostas usam JSON em UTF-8. O corpo assinado é sempre o conjunto de bytes exatamente enviado ou recebido; o cliente deve serializar uma única vez e reutilizar os mesmos bytes.
- Erros do servidor retornam `{"detail":"..."}` com mensagem genérica e `Cache-Control: no-store`. O app não deve exibir nem registrar o `detail` cru; usa mensagens estáticas por categoria.
- Limite de corpo: 8192 bytes (8 KiB) por requisição em `/auth/*` e `/chat`. Corpo maior é recusado com `413`.
- O servidor não aceita campos extras, tipos errados, campos faltando nem bytes extras depois do JSON. `expires_in` é obrigatório no desafio, inteiro positivo.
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

Resposta `200 {"status":"ok"}`.

### 4.2 `POST /auth/challenge`

Pareamento: corpo `{"purpose":"pair","public_key":"04<128 hex>"}` (sem campos extras).
Autenticação: corpo `{"purpose":"authenticate","device_id":"<UUID>"}`.

Resposta `200`:

```json
{"device_id":"<UUID>","challenge":"<64 hex>","expires_in":60}
```

Erros: `400`/`422` inválido, `401` aparelho desconhecido ou revogado, `429` limite de 60 desafios por minuto.

### 4.3 `POST /auth/pair`

- Corpo: bytes UTF-8 do código de pareamento (formato `XXXX-XXXX-XXXX-XXXX`, até 19 caracteres).
- Cabeçalhos: os três de prova mais `X-Elion-Public-Key`.
- `purpose` assinado: `pair`; método `POST`; caminho `/auth/pair`.
- Sucesso: `201 {"paired":true,"device_id":"<UUID>"}`.
- Erros: `400`/`422` inválido, `401` código ou prova recusada, `429` limite de 5 tentativas por minuto.
- O código vale 5 minutos e permite até 5 tentativas.

### 4.4 `POST /auth/check`

- Cabeçalhos de prova com `purpose` assinado `authenticate`, método `POST`, caminho `/auth/check` e corpo vazio.
- Sucesso: `200 {"authenticated":true}`.
- Erros: `400`, `401`, `429`.

### 4.5 `POST /chat`

- Corpo: `{"request_id":"<UUID>","message":"<texto>"}` sem campos extras. Mensagem não vazia e com até 4000 caracteres.
- Cabeçalhos de prova com `purpose` assinado `authenticate`, método `POST`, caminho `/chat` e o hash dos bytes exatos do corpo.
- Sucesso: `200 {"response":"<texto>"}`.
- Erros: `400`/`422` corpo inválido, `401` prova ou aparelho recusado, `413` corpo maior que 8 KiB, `429` limite de 20 chats por minuto por proprietário, `502` falha de provedor ou ausência de modelo, `503` autenticação indisponível, `500` erro interno.

## 5. Idempotência

- O cliente gera um `request_id` por mensagem e mantém o mesmo `request_id` e os mesmos bytes em caso de reenvio.
- Cada tentativa, inclusive o reenvio idempotente, precisa de um novo desafio (`/auth/challenge`) e de uma nova assinatura. O desafio anterior é consumido e não pode ser reutilizado; o reenvio preserva o corpo exato e o mesmo `request_id` e assina o mesmo hash com o novo nonce.
- Mesmo proprietário, mesmo `request_id` e mesmo corpo: replay retorna o resultado guardado (`200` com a mesma resposta ou `502`), sem executar outro turno.
- Mesmo `request_id` com corpo diferente, requisição em andamento ou resultado desconhecido: `409`.
- Resultados concluídos ficam guardados por 24 horas.
- O app não deve criar outro `request_id` para reenviar a mesma mensagem; mensagem nova recebe `request_id` novo.

## 6. Classificação de erros no app

| HTTP | Categoria | Mensagem estática sugerida |
|---|---|---|
| 400, 422 | requisição inválida | Requisição inválida. |
| 401 | não autorizado | Autenticação recusada. Pareie o aparelho novamente. |
| 409 | conflito | Requisição em conflito. Tente novamente com outra mensagem. |
| 413 | corpo grande | Mensagem muito grande. |
| 429 | limite | Limite de tentativas atingido. Aguarde um pouco. |
| 502 | provedor indisponível | Não foi possível obter resposta do servidor. |
| 503 | serviço indisponível | Serviço indisponível. |
| 500 ou outro 5xx | erro interno | Erro inesperado do servidor. |

Resposta fora do formato ou campo inválido vira "Resposta inválida do servidor.", sem reproduzir o conteúdo recebido. Nenhuma chave de API, código de pareamento, nonce ou assinatura deve aparecer em log ou tela.

## 7. Revogação

A revogação é feita no servidor, por aparelho, com `main_pairing.py revoke <device_id>`. Depois de revogado, o aparelho recebe `401` em `/auth/challenge` e `/chat`. O app deve apagar o `device_id` local e voltar ao pareamento.
