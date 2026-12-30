-- ELION: vincula autorizações de memória à versão exata autorizada (target_version_id).
--
-- Migration SOMENTE EM ARQUIVO nesta etapa (NÃO aplicada no Supabase remoto).
-- Pré-requisitos para aplicação remota: ensaio local do zero em PostgreSQL 17
-- (migrations 1 a 9), checklist somente leitura e backup prévio.
--
-- Objetivo:
-- 1. Garantir unicidade composta (owner_id, memory_id, version_id) em elion.memory_versions.
-- 2. Adicionar coluna nullable target_version_id em elion.memory_authorizations
--    (compatível com linhas legadas para leitura, auditoria e revogação).
-- 3. Criar FK composta MATCH SIMPLE (owner_id, resource_id, target_version_id)
--    -> elion.memory_versions(owner_id, memory_id, version_id) ON DELETE RESTRICT.
-- 4. Atualizar elion_private.enforce_memory_invariants() para exigir, na ativação
--    (pending -> active ou troca de owner_id/memory_id em active), autorização
--    save/granted válida, confirmada, não expirada e com target_version_id NÃO NULO
--    igual a NEW.current_version_id.
--
-- Tratamento de legado:
-- - Memórias já 'active' não acionam o ramo de ativação do trigger enquanto
--   mantiverem status='active', owner_id e memory_id inalterados.
-- - Autorizações antigas com target_version_id IS NULL permanecem válidas no
--   armazenamento para leitura, auditoria e revogação (FK MATCH SIMPLE permite NULL).
-- - Novas ativações 'pending -> active' exigem obrigatoriamente target_version_id
--   não nulo e igual a NEW.current_version_id, fechando a janela grant -> activate
--   também no banco.

-- 1. Chave única composta com owner_id em elion.memory_versions.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_constraint
        WHERE conname = 'uq_memory_versions_owner_memory_version'
          AND conrelid = 'elion.memory_versions'::regclass
    ) THEN
        ALTER TABLE elion.memory_versions
            ADD CONSTRAINT uq_memory_versions_owner_memory_version
            UNIQUE (owner_id, memory_id, version_id);
    END IF;
END
$$;

-- 2. As duas colunas aceitam NULL em autorizações legadas.
ALTER TABLE elion.memory_authorizations
    ADD COLUMN IF NOT EXISTS revocation_confirmation_reference TEXT
    CHECK (revocation_confirmation_reference IS NULL OR (
        status = 'revoked' AND pg_catalog.btrim(revocation_confirmation_reference) <> ''
    ));

COMMENT ON COLUMN elion.memory_authorizations.revocation_confirmation_reference IS
    'Confirmação da revogação pelo proprietário. confirmation_reference preserva a concessão.';

ALTER TABLE elion.memory_authorizations
    ADD COLUMN IF NOT EXISTS target_version_id UUID;

COMMENT ON COLUMN elion.memory_authorizations.target_version_id IS
    'Versão exata da memória autorizada (obrigatória na ativação pending -> active; NULL apenas em registros legados).';

-- 3. Integridade referencial composta (MATCH SIMPLE permite NULL em legado).
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_constraint
        WHERE conname = 'fk_memory_auth_target_version'
          AND conrelid = 'elion.memory_authorizations'::regclass
    ) THEN
        ALTER TABLE elion.memory_authorizations
            ADD CONSTRAINT fk_memory_auth_target_version
            FOREIGN KEY (owner_id, resource_id, target_version_id)
            REFERENCES elion.memory_versions(owner_id, memory_id, version_id)
            ON DELETE RESTRICT;
    END IF;
END
$$;

-- 4. Atualizar trigger estrito para exigir target_version_id = NEW.current_version_id.
CREATE OR REPLACE FUNCTION elion_private.enforce_memory_invariants()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
BEGIN
    IF TG_OP = 'INSERT' AND NEW.status = 'active' THEN
        RAISE EXCEPTION
            'Não é permitido inserir memória diretamente com status active; ela deve nascer pending.';
    END IF;

    IF TG_OP = 'UPDATE' THEN
        IF OLD.status <> 'pending' AND NEW.status = 'pending' THEN
            RAISE EXCEPTION
                'Não é permitido retornar memória fora de pending para o status pending.';
        END IF;

        IF (OLD.status <> 'pending' OR NEW.status = 'active')
           AND NEW.current_version_id IS DISTINCT FROM OLD.current_version_id
        THEN
            RAISE EXCEPTION
                'Não é permitido alterar current_version_id fora do status pending ou durante a ativação.';
        END IF;

        IF NEW.status = 'active' AND (
            OLD.status IS DISTINCT FROM 'active'
            OR OLD.owner_id IS DISTINCT FROM NEW.owner_id
            OR OLD.memory_id IS DISTINCT FROM NEW.memory_id
        ) THEN
            IF OLD.status IS DISTINCT FROM 'active'
               AND OLD.status <> 'pending'
            THEN
                RAISE EXCEPTION
                    'A memória só pode ser ativada a partir do status pending.';
            END IF;

            IF NOT EXISTS (
                SELECT 1
                FROM elion.memory_authorizations AS a
                WHERE a.owner_id = NEW.owner_id
                  AND a.resource_id = NEW.memory_id
                  AND a.operation = 'save'
                  AND a.status = 'granted'
                  AND a.target_version_id IS NOT NULL
                  AND a.target_version_id = NEW.current_version_id
                  AND a.granted_at IS NOT NULL
                  AND a.confirmation_reference IS NOT NULL
                  AND pg_catalog.length(
                      pg_catalog.btrim(a.confirmation_reference, E' \t\n\r\f\x0b')
                  ) > 0
                  AND (a.expires_at IS NULL OR a.expires_at > pg_catalog.now())
            ) THEN
                RAISE EXCEPTION
                    'A memória só pode ser ativada com autorização save concedida, confirmada, não expirada e vinculada à versão atual.';
            END IF;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION elion_private.enforce_memory_invariants()
    FROM PUBLIC, anon, authenticated, service_role;

COMMENT ON FUNCTION elion_private.enforce_memory_invariants() IS
    'Bloqueia INSERT direto active, retorno para pending, troca de current_version_id fora de pending ou na ativação, e exige autorização save granted válida vinculada à versão atual.';


-- 5. O grant pode fixar a versão. Depois dele, nem a revogação pode trocá-la.
CREATE OR REPLACE FUNCTION elion_private.protect_granted_memory_version()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
BEGIN
    IF OLD.status = 'granted'
       AND NEW.target_version_id IS DISTINCT FROM OLD.target_version_id THEN
        RAISE EXCEPTION 'A versão de uma autorização concedida é imutável.';
    END IF;
    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION elion_private.protect_granted_memory_version()
    FROM PUBLIC, anon, authenticated, service_role;

CREATE OR REPLACE TRIGGER protect_granted_memory_version
BEFORE UPDATE ON elion.memory_authorizations
FOR EACH ROW EXECUTE FUNCTION elion_private.protect_granted_memory_version();
