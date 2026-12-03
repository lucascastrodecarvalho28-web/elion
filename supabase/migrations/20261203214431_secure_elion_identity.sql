-- ELION: segurança da identidade inicial
-- Telegram como primeiro provedor externo.

-- 1. Schema privado para funções internas.
CREATE SCHEMA elion_private;

REVOKE ALL ON SCHEMA elion_private FROM PUBLIC;
REVOKE ALL ON SCHEMA elion_private
    FROM anon, authenticated, service_role;

GRANT USAGE ON SCHEMA elion_private TO elion_backend;

COMMENT ON SCHEMA elion_private IS
    'Funções internas de autenticação e resolução de identidade do ELION.';

-- 2. Função restrita de resolução da identidade Telegram.
CREATE FUNCTION elion_private.resolve_telegram_identity(
    p_external_id TEXT
)
RETURNS UUID
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_user_id UUID;
BEGIN
    -- IDs do Telegram devem conter somente dígitos.
    IF p_external_id IS NULL
       OR btrim(p_external_id) = ''
       OR p_external_id !~ '^[0-9]+$'
    THEN
        RETURN NULL;
    END IF;

    SELECT ui.user_id
      INTO v_user_id
      FROM elion.user_identities AS ui
     WHERE ui.provider = 'telegram'
       AND ui.external_id = p_external_id;

    RETURN v_user_id;
END;
$$;

-- Somente o backend pode executar a função.
REVOKE ALL ON FUNCTION
    elion_private.resolve_telegram_identity(TEXT)
    FROM PUBLIC, anon, authenticated, service_role;

GRANT EXECUTE ON FUNCTION
    elion_private.resolve_telegram_identity(TEXT)
    TO elion_backend;

-- 3. Acesso mínimo às tabelas de identidade.
GRANT USAGE ON SCHEMA elion TO elion_backend;

REVOKE ALL ON TABLE
    elion.elion_users,
    elion.user_identities
    FROM PUBLIC, anon, authenticated, service_role, elion_backend;

GRANT SELECT ON TABLE
    elion.elion_users,
    elion.user_identities
    TO elion_backend;

-- 4. Reforço da aplicação de RLS.
ALTER TABLE elion.elion_users
    FORCE ROW LEVEL SECURITY;

ALTER TABLE elion.user_identities
    FORCE ROW LEVEL SECURITY;

-- 5. O backend só pode consultar o usuário do contexto atual.
CREATE POLICY backend_select_own_elion_user
    ON elion.elion_users
    FOR SELECT
    TO elion_backend
    USING (
        user_id =
        NULLIF(
            current_setting('app.current_user_id', true),
            ''
        )::UUID
    );

CREATE POLICY backend_select_own_user_identities
    ON elion.user_identities
    FOR SELECT
    TO elion_backend
    USING (
        user_id =
        NULLIF(
            current_setting('app.current_user_id', true),
            ''
        )::UUID
    );
