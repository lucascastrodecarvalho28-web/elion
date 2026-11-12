CREATE SCHEMA IF NOT EXISTS elion;

CREATE TABLE elion.elion_users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE elion.user_identities (
    identity_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    user_id UUID NOT NULL
        REFERENCES elion.elion_users(user_id)
        ON DELETE CASCADE,

    provider TEXT NOT NULL
        CHECK (
            provider = lower(trim(provider))
            AND length(provider) > 0
        ),

    external_id TEXT NOT NULL
        CHECK (
            length(trim(external_id)) > 0
            AND external_id = trim(external_id)
        ),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ,

    CONSTRAINT uq_user_identity_provider_external
        UNIQUE (provider, external_id)
);

CREATE INDEX idx_user_identities_user_id
    ON elion.user_identities(user_id);

ALTER TABLE elion.elion_users
    ENABLE ROW LEVEL SECURITY;

ALTER TABLE elion.user_identities
    ENABLE ROW LEVEL SECURITY;

COMMENT ON SCHEMA elion IS
    'Schema interno do ELION.';

COMMENT ON TABLE elion.elion_users IS
    'Identidades internas dos usuários do ELION.';

COMMENT ON TABLE elion.user_identities IS
    'Associação entre usuários internos e contas de provedores externos.';
