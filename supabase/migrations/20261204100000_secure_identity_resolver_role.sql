-- ELION: papel dedicado à resolução de identidade.
-- Redução de privilégios da função resolve_telegram_identity.

-- 1. Criar papel sem capacidade de login ou administração.
CREATE ROLE elion_identity_resolver
    WITH
    NOLOGIN
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOINHERIT
    NOREPLICATION
    NOBYPASSRLS;

-- PostgreSQL 17: quando um executor não-superuser com CREATEROLE cria
-- uma role, recebe automaticamente uma associação com ADMIN OPTION,
-- INHERIT FALSE e SET FALSE. Essa associação automática é distinta da
-- associação explícita abaixo e não pode ser removida pelo criador.
-- Ela não concede herança de privilégios nem permite SET ROLE.

COMMENT ON ROLE elion_identity_resolver IS
    'Papel interno sem login, utilizado exclusivamente pela função de resolução de identidades do ELION.';

-- 2. Permitir ao executor assumir temporariamente o papel.
GRANT elion_identity_resolver TO CURRENT_USER
    WITH INHERIT FALSE, SET TRUE;

-- 3. Conceder acesso mínimo à identidade.
GRANT USAGE ON SCHEMA elion
    TO elion_identity_resolver;

GRANT SELECT (
    user_id,
    provider,
    external_id
) ON TABLE elion.user_identities
    TO elion_identity_resolver;

-- 4. Permitir somente a leitura de identidades Telegram.
CREATE POLICY identity_resolver_allow_telegram
    ON elion.user_identities
    AS PERMISSIVE
    FOR SELECT
    TO elion_identity_resolver
    USING (provider = 'telegram');

CREATE POLICY identity_resolver_restrict_telegram
    ON elion.user_identities
    AS RESTRICTIVE
    FOR SELECT
    TO elion_identity_resolver
    USING (provider = 'telegram');

COMMENT ON POLICY identity_resolver_allow_telegram
    ON elion.user_identities IS
    'Permite ao papel dedicado consultar identidades do provedor Telegram.';

COMMENT ON POLICY identity_resolver_restrict_telegram
    ON elion.user_identities IS
    'Restringe o papel de resolução ao provedor Telegram.';

-- 5. Preparar a transferência da função.
GRANT USAGE ON SCHEMA elion_private
    TO elion_identity_resolver;

GRANT CREATE ON SCHEMA elion_private
    TO elion_identity_resolver;

-- 6. Restringir a ACL antes da transferência.
REVOKE ALL ON FUNCTION
    elion_private.resolve_telegram_identity(TEXT)
    FROM PUBLIC, anon, authenticated, service_role, elion_backend;

GRANT EXECUTE ON FUNCTION
    elion_private.resolve_telegram_identity(TEXT)
    TO elion_backend;

-- 7. Transferir a propriedade da função.
ALTER FUNCTION
    elion_private.resolve_telegram_identity(TEXT)
    OWNER TO elion_identity_resolver;

-- 8. Remover privilégios temporários.
REVOKE CREATE ON SCHEMA elion_private
    FROM elion_identity_resolver;

-- Remove a associação explícita temporária, criada com SET TRUE.
-- A associação automática com ADMIN OPTION descrita acima permanece.
REVOKE elion_identity_resolver FROM CURRENT_USER;

-- 9. Remover acesso direto do backend às identidades.
REVOKE SELECT ON TABLE elion.user_identities
    FROM elion_backend;

DROP POLICY backend_select_own_user_identities
    ON elion.user_identities;
