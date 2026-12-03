CREATE TABLE elion.memories (
    memory_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL
        REFERENCES elion.elion_users(user_id) ON DELETE RESTRICT,

    category TEXT NOT NULL CHECK (category IN (
        'preference', 'profile', 'project', 'goal', 'routine',
        'knowledge', 'relationship', 'financial', 'task_context'
    )),

    nature TEXT NOT NULL CHECK (nature IN (
        'explicit', 'inferred', 'recurring'
    )),

    sensitivity TEXT NOT NULL CHECK (sensitivity IN (
        'common', 'personal', 'sensitive', 'credentials'
    )),

    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN (
        'pending', 'active', 'superseded', 'archived', 'expired', 'deleted'
    )),

    current_version_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    valid_from TIMESTAMPTZ,
    valid_until TIMESTAMPTZ,

    CONSTRAINT uq_memories_owner_memory UNIQUE (owner_id, memory_id),
    CONSTRAINT chk_memory_validity CHECK (
        valid_until IS NULL
        OR valid_from IS NULL
        OR valid_until > valid_from
    ),
    CONSTRAINT chk_memory_updated_at CHECK (updated_at >= created_at)
);

CREATE TABLE elion.memory_versions (
    version_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    memory_id UUID NOT NULL,
    owner_id UUID NOT NULL,
    version_number INTEGER NOT NULL CHECK (version_number >= 1),
    content TEXT NOT NULL CHECK (length(trim(content)) > 0),
    confidence DOUBLE PRECISION NOT NULL
        CHECK (confidence >= 0 AND confidence <= 1),
    previous_version_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_memory_version_number
        UNIQUE (memory_id, version_number),

    CONSTRAINT uq_memory_version_pair
        UNIQUE (memory_id, version_id),

    CONSTRAINT fk_memory_version_owner
        FOREIGN KEY (owner_id, memory_id)
        REFERENCES elion.memories(owner_id, memory_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_previous_memory_version
        FOREIGN KEY (memory_id, previous_version_id)
        REFERENCES elion.memory_versions(memory_id, version_id)
        ON DELETE RESTRICT
);

ALTER TABLE elion.memories
    ADD CONSTRAINT fk_memory_current_version
    FOREIGN KEY (memory_id, current_version_id)
    REFERENCES elion.memory_versions(memory_id, version_id)
    DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE elion.memory_sources (
    source_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL
        REFERENCES elion.elion_users(user_id) ON DELETE RESTRICT,

    source_type TEXT NOT NULL CHECK (source_type IN (
        'conversation', 'user_instruction',
        'external_content', 'system_event'
    )),

    source_reference TEXT NOT NULL
        CHECK (length(trim(source_reference)) > 0),

    description TEXT CHECK (
        description IS NULL OR length(trim(description)) > 0
    ),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_memory_source_owner
        UNIQUE (owner_id, source_id)
);

CREATE TABLE elion.memory_version_sources (
    owner_id UUID NOT NULL,
    memory_id UUID NOT NULL,
    version_id UUID NOT NULL,
    source_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (version_id, source_id),

    CONSTRAINT fk_version_source_memory
        FOREIGN KEY (owner_id, memory_id)
        REFERENCES elion.memories(owner_id, memory_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_version_source_version
        FOREIGN KEY (memory_id, version_id)
        REFERENCES elion.memory_versions(memory_id, version_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_version_source_source
        FOREIGN KEY (owner_id, source_id)
        REFERENCES elion.memory_sources(owner_id, source_id)
        ON DELETE RESTRICT
);

CREATE INDEX idx_memories_owner_status
    ON elion.memories(owner_id, status);

CREATE INDEX idx_memories_owner_category
    ON elion.memories(owner_id, category);

CREATE INDEX idx_memory_versions_memory
    ON elion.memory_versions(memory_id, version_number DESC);

CREATE INDEX idx_memory_sources_owner
    ON elion.memory_sources(owner_id);

CREATE INDEX idx_memory_version_sources_source
    ON elion.memory_version_sources(owner_id, source_id);

ALTER TABLE elion.memories ENABLE ROW LEVEL SECURITY;
ALTER TABLE elion.memory_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE elion.memory_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE elion.memory_version_sources ENABLE ROW LEVEL SECURITY;

COMMENT ON TABLE elion.memories IS
    'Identidade estável das memórias do ELION.';

COMMENT ON TABLE elion.memory_versions IS
    'Conteúdo imutável e histórico versionado das memórias.';

COMMENT ON TABLE elion.memory_sources IS
    'Procedência das informações armazenadas.';

COMMENT ON TABLE elion.memory_version_sources IS
    'Associação entre versões de memória e suas múltiplas fontes.';
