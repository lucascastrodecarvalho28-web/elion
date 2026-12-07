-- ELION: persistência de autorizações explícitas de memória.

CREATE TABLE elion.memory_authorizations (
    authorization_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    owner_id UUID NOT NULL
        REFERENCES elion.elion_users(user_id) ON DELETE RESTRICT,

    resource_id UUID NOT NULL,

    operation TEXT NOT NULL CHECK (operation IN (
        'save', 'delete', 'share'
    )),

    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN (
        'pending', 'granted', 'denied', 'revoked', 'expired'
    )),

    confirmation_reference TEXT CHECK (
        confirmation_reference IS NULL
        OR length(trim(confirmation_reference)) > 0
    ),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    granted_at TIMESTAMPTZ,
    denied_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ,

    CONSTRAINT chk_authorization_expiration CHECK (
        expires_at IS NULL OR expires_at > created_at
    ),

    CONSTRAINT chk_authorization_granted_time CHECK (
        granted_at IS NULL
        OR granted_at >= created_at
    ),

    CONSTRAINT chk_authorization_denied_time CHECK (
        denied_at IS NULL
        OR denied_at >= created_at
    ),

    CONSTRAINT chk_authorization_revoked_time CHECK (
        revoked_at IS NULL
        OR (
            granted_at IS NOT NULL
            AND revoked_at >= granted_at
        )
    ),

    CONSTRAINT chk_authorization_granted_expiration CHECK (
        granted_at IS NULL
        OR expires_at IS NULL
        OR expires_at > granted_at
    ),

    CONSTRAINT chk_authorization_status_lifecycle CHECK (
        (
            status = 'pending'
            AND granted_at IS NULL
            AND denied_at IS NULL
            AND revoked_at IS NULL
            AND confirmation_reference IS NULL
        )
        OR
        (
            status = 'granted'
            AND granted_at IS NOT NULL
            AND confirmation_reference IS NOT NULL
            AND denied_at IS NULL
            AND revoked_at IS NULL
        )
        OR
        (
            status = 'denied'
            AND denied_at IS NOT NULL
            AND granted_at IS NULL
            AND revoked_at IS NULL
        )
        OR
        (
            status = 'revoked'
            AND granted_at IS NOT NULL
            AND revoked_at IS NOT NULL
            AND confirmation_reference IS NOT NULL
            AND denied_at IS NULL
        )
        OR
        (
            status = 'expired'
            AND expires_at IS NOT NULL
            AND denied_at IS NULL
            AND revoked_at IS NULL
            AND (
                granted_at IS NULL
                OR confirmation_reference IS NOT NULL
            )
        )
    )
);

CREATE INDEX idx_memory_authorizations_owner_status
    ON elion.memory_authorizations(owner_id, status);

CREATE INDEX idx_memory_authorizations_resource
    ON elion.memory_authorizations(owner_id, resource_id);

ALTER TABLE elion.memory_authorizations
    ENABLE ROW LEVEL SECURITY;

COMMENT ON TABLE elion.memory_authorizations IS
    'Registro de autorizações explícitas para operações sobre memórias do ELION.';

COMMENT ON COLUMN elion.memory_authorizations.confirmation_reference IS
    'Referência da evidência de confirmação explícita do usuário.';
