-- ELION: segurança das autorizações de memória.

-- 1. Remover privilégios anteriores.
REVOKE ALL ON TABLE
    elion.memory_authorizations
    FROM PUBLIC, anon, authenticated, service_role, elion_backend;

-- 2. Conceder somente as operações necessárias.
GRANT SELECT, INSERT, UPDATE ON TABLE
    elion.memory_authorizations
    TO elion_backend;

-- 3. Forçar RLS.
ALTER TABLE elion.memory_authorizations
    ENABLE ROW LEVEL SECURITY;

ALTER TABLE elion.memory_authorizations
    FORCE ROW LEVEL SECURITY;

-- 4. Leitura somente das próprias autorizações.
CREATE POLICY backend_select_own_memory_authorizations
    ON elion.memory_authorizations
    FOR SELECT
    TO elion_backend
    USING (
        owner_id =
        NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

-- 5. Criação somente no contexto do proprietário.
CREATE POLICY backend_insert_own_memory_authorizations
    ON elion.memory_authorizations
    FOR INSERT
    TO elion_backend
    WITH CHECK (
        owner_id =
        NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

-- 6. Atualização somente das próprias autorizações.
CREATE POLICY backend_update_own_memory_authorizations
    ON elion.memory_authorizations
    FOR UPDATE
    TO elion_backend
    USING (
        owner_id =
        NULLIF(current_setting('app.current_user_id', true), '')::UUID
    )
    WITH CHECK (
        owner_id =
        NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

COMMENT ON POLICY backend_select_own_memory_authorizations
    ON elion.memory_authorizations IS
    'O backend só consulta autorizações do proprietário definido no contexto transacional.';

COMMENT ON POLICY backend_update_own_memory_authorizations
    ON elion.memory_authorizations IS
    'O backend só atualiza autorizações do proprietário definido no contexto transacional.';
