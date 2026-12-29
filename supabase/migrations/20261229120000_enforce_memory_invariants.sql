-- ELION: invariantes de integridade da memória global no PostgreSQL.
--
-- Esta migration reforça no banco as barreiras já aplicadas pela camada de
-- aplicação (achados da auditoria focada de 29/12/2026 e da auditoria
-- independente do PR 3):
-- 1. Proíbe sensitivity = 'credentials' em elion.memories por CHECK.
-- 2. Proíbe INSERT direto em elion.memories com status = 'active' (toda
--    memória deve nascer 'pending').
-- 3. Proíbe retornar memória fora de 'pending' para 'pending' em UPDATE
--    (bloqueia bypass de reativação/troca de versão em múltiplas etapas).
-- 4. Impede alterar current_version_id fora de 'pending' ou na mesma
--    instrução de ativação (status = 'active').
-- 5. Exige autorização save/granted válida, confirmada (btrim de espaços
--    alinhado ao .strip() do Python via E' \t\n\r\f\x0b') e não expirada do
--    mesmo dono e recurso para transicionar memória de 'pending' para 'active'
--    (ou trocar owner_id/memory_id em memória ativa).
--
-- Limitações conhecidas (fora do escopo desta migration):
-- - Enquanto o papel elion_backend mantiver escrita em elion.memories e
--   elion.memory_authorizations e confirmation_reference for texto livre, esta
--   migration não impede um processo backend já comprometido de forjar uma
--   autorização 'granted'. Ela protege contra bugs de aplicação, SQL direto ou
--   acidental e exige trilha auditável obrigatória.
-- - Janela residual em 2 passos enquanto 'pending' (entre grant_authorization e
--   activate_memory): memory_authorizations ainda não referencia version_id.
-- - Colunas não vigiadas em memória ativa (valid_from, valid_until, category,
--   nature e sensitivity entre valores não-'credentials') e eventual UPDATE
--   direto em elion.memory_versions.content por papel com privilégio. Conferir
--   na auditoria pré-aplicação remota que elion_backend não possui UPDATE nem
--   DELETE em elion.memory_versions.

-- 1. Proibir sensibilidade credentials diretamente em elion.memories.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_constraint
        WHERE conname = 'chk_memories_no_credentials'
          AND conrelid = 'elion.memories'::regclass
    ) THEN
        ALTER TABLE elion.memories
            ADD CONSTRAINT chk_memories_no_credentials
            CHECK (sensitivity <> 'credentials');
    END IF;
END
$$;

COMMENT ON CONSTRAINT chk_memories_no_credentials ON elion.memories IS
    'Impede persistir memórias com sensibilidade credentials no banco.';

-- 2. Impor ciclo pending-first, transição autorizada e imutabilidade de versão.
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
                  AND a.granted_at IS NOT NULL
                  AND a.confirmation_reference IS NOT NULL
                  AND pg_catalog.length(
                      pg_catalog.btrim(a.confirmation_reference, E' \t\n\r\f\x0b')
                  ) > 0
                  AND (a.expires_at IS NULL OR a.expires_at > pg_catalog.now())
            ) THEN
                RAISE EXCEPTION
                    'A memória só pode ser ativada com autorização save concedida, confirmada e não expirada.';
            END IF;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION elion_private.enforce_memory_invariants()
    FROM PUBLIC, anon, authenticated, service_role;

CREATE OR REPLACE TRIGGER trg_memories_enforce_invariants
    BEFORE INSERT OR UPDATE ON elion.memories
    FOR EACH ROW
    EXECUTE FUNCTION elion_private.enforce_memory_invariants();

COMMENT ON FUNCTION elion_private.enforce_memory_invariants() IS
    'Bloqueia INSERT direto active, retorno para pending, troca de current_version_id fora de pending ou na ativação, e exige autorização save granted válida.';

COMMENT ON TRIGGER trg_memories_enforce_invariants ON elion.memories IS
    'Impõe as invariantes de ciclo de vida, ativação e versionamento em INSERT e UPDATE de elion.memories.';
