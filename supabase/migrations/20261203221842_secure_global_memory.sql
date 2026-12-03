-- ELION: segurança da memória global.
-- Acesso restrito ao backend operacional e isolamento por proprietário.

-- 1. Acesso ao schema interno.
REVOKE ALL ON SCHEMA elion
    FROM PUBLIC, anon, authenticated, service_role;

GRANT USAGE ON SCHEMA elion TO elion_backend;

-- 2. Remover privilégios anteriores das quatro tabelas.
REVOKE ALL ON TABLE
    elion.memories,
    elion.memory_versions,
    elion.memory_sources,
    elion.memory_version_sources
    FROM PUBLIC, anon, authenticated, service_role, elion_backend;

-- 3. Conceder somente as operações necessárias.
GRANT SELECT, INSERT, UPDATE ON TABLE
    elion.memories
    TO elion_backend;

GRANT SELECT, INSERT ON TABLE
    elion.memory_versions,
    elion.memory_sources,
    elion.memory_version_sources
    TO elion_backend;

-- 4. Forçar RLS nas quatro tabelas.
ALTER TABLE elion.memories
    FORCE ROW LEVEL SECURITY;

ALTER TABLE elion.memory_versions
    FORCE ROW LEVEL SECURITY;

ALTER TABLE elion.memory_sources
    FORCE ROW LEVEL SECURITY;

ALTER TABLE elion.memory_version_sources
    FORCE ROW LEVEL SECURITY;

-- 5. Memórias: leitura, criação e atualização somente do próprio usuário.
CREATE POLICY backend_select_own_memories
    ON elion.memories
    FOR SELECT
    TO elion_backend
    USING (
        owner_id =
        NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

CREATE POLICY backend_insert_own_memories
    ON elion.memories
    FOR INSERT
    TO elion_backend
    WITH CHECK (
        owner_id =
        NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

CREATE POLICY backend_update_own_memories
    ON elion.memories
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

-- 6. Versões: leitura e criação, sem alteração ou exclusão.
CREATE POLICY backend_select_own_memory_versions
    ON elion.memory_versions
    FOR SELECT
    TO elion_backend
    USING (
        owner_id =
        NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

CREATE POLICY backend_insert_own_memory_versions
    ON elion.memory_versions
    FOR INSERT
    TO elion_backend
    WITH CHECK (
        owner_id =
        NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

-- 7. Fontes: leitura e criação, sem alteração ou exclusão.
CREATE POLICY backend_select_own_memory_sources
    ON elion.memory_sources
    FOR SELECT
    TO elion_backend
    USING (
        owner_id =
        NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

CREATE POLICY backend_insert_own_memory_sources
    ON elion.memory_sources
    FOR INSERT
    TO elion_backend
    WITH CHECK (
        owner_id =
        NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

-- 8. Associações: leitura e criação somente no contexto do proprietário.
CREATE POLICY backend_select_own_memory_version_sources
    ON elion.memory_version_sources
    FOR SELECT
    TO elion_backend
    USING (
        owner_id =
        NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

CREATE POLICY backend_insert_own_memory_version_sources
    ON elion.memory_version_sources
    FOR INSERT
    TO elion_backend
    WITH CHECK (
        owner_id =
        NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

-- 9. Documentação das regras de acesso.
COMMENT ON POLICY backend_select_own_memories ON elion.memories IS
    'O backend só consulta memórias do proprietário definido no contexto transacional.';

COMMENT ON POLICY backend_update_own_memories ON elion.memories IS
    'O backend só atualiza memórias do proprietário definido no contexto transacional.';

COMMENT ON POLICY backend_insert_own_memory_versions ON elion.memory_versions IS
    'Versões são criadas pelo backend e pertencem ao proprietário do contexto.';

COMMENT ON POLICY backend_insert_own_memory_sources ON elion.memory_sources IS
    'Fontes são criadas pelo backend e pertencem ao proprietário do contexto.';

COMMENT ON POLICY backend_insert_own_memory_version_sources ON elion.memory_version_sources IS
    'Associações de fontes respeitam o proprietário do contexto transacional.';
