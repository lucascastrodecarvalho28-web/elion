
import os
import secrets
import psycopg
from psycopg.conninfo import conninfo_to_dict

url = os.getenv("ELION_TEST_DATABASE_URL")

if not url:
    raise SystemExit("ELION_TEST_DATABASE_URL não configurada.")

# Esta auditoria só pode ser executada no laboratório local dedicado.
try:
    connection_info = conninfo_to_dict(url)
except Exception as error:
    raise SystemExit("Configuração de conexão inválida.") from error

allowed_hosts = {"localhost", "127.0.0.1", "::1"}

if connection_info.get("host") not in allowed_hosts:
    raise SystemExit("Auditoria bloqueada: somente conexões locais são permitidas.")

if connection_info.get("dbname") != "elion_identity_audit":
    raise SystemExit(
        "Auditoria bloqueada: o banco precisa se chamar elion_identity_audit."
    )

if connection_info.get("port") != "5436":
    raise SystemExit(
        "Auditoria bloqueada: a porta precisa ser 5436."
    )

migration_path = (
    "supabase/migrations/"
    "20261204100000_secure_identity_resolver_role.sql"
)

with open(migration_path, encoding="utf-8") as file:
    migration_sql = file.read()

conn = psycopg.connect(url, autocommit=False)

with conn.cursor() as cur:
    actual_database = cur.execute(
        "SELECT current_database()"
    ).fetchone()[0]

    server_version = int(
        cur.execute("SHOW server_version_num").fetchone()[0]
    )

if actual_database != "elion_identity_audit":
    conn.close()
    raise SystemExit("Auditoria bloqueada: banco conectado inesperado.")

if not 170000 <= server_version < 180000:
    conn.close()
    raise SystemExit("Auditoria bloqueada: é necessário PostgreSQL 17.")


def check(description, condition):
    status = "APROVADO" if condition else "FALHOU"
    print(f"[{status}] {description}")

    if not condition:
        raise AssertionError(description)


try:
    with conn.cursor() as cur:

        # 0. Preparar o executor equivalente ao postgres do Supabase.
        postgres_exists = cur.execute("""
            SELECT EXISTS (
                SELECT 1
                FROM pg_roles
                WHERE rolname = 'postgres'
            )
        """).fetchone()[0]

        check(
            "Papel postgres ainda não existe no banco de teste",
            not postgres_exists
        )

        cur.execute("""
            CREATE ROLE postgres
                WITH
                LOGIN
                INHERIT
                NOSUPERUSER
                CREATEDB
                CREATEROLE
                REPLICATION
                BYPASSRLS
        """)

        # Reproduzir a propriedade dos objetos no Supabase.
        cur.execute("ALTER SCHEMA elion OWNER TO postgres")
        cur.execute("ALTER SCHEMA elion_private OWNER TO postgres")

        for table in (
            "elion_users",
            "user_identities",
            "memories",
            "memory_versions",
            "memory_sources",
            "memory_version_sources",
        ):
            cur.execute(
                f"ALTER TABLE elion.{table} OWNER TO postgres"
            )

        cur.execute("""
            ALTER FUNCTION
                elion_private.resolve_telegram_identity(TEXT)
                OWNER TO postgres
        """)

        # Simular o executor real da migração.
        cur.execute("SET LOCAL ROLE postgres")

        # 1. Confirmar que o papel ainda não existe.
        exists = cur.execute("""
            SELECT EXISTS (
                SELECT 1
                FROM pg_roles
                WHERE rolname = 'elion_identity_resolver'
            )
        """).fetchone()[0]

        check(
            "Papel não existe antes da simulação",
            not exists
        )

        # 2. Aplicar a migração dentro da transação.
        cur.execute(migration_sql, prepare=False)

        # A migração mantém o papel postgres ativo.
        # Não é necessário redefinir o papel após sua execução.

        # 3. Criar usuário fictício.
        user_id = cur.execute("""
            INSERT INTO elion.elion_users
            DEFAULT VALUES
            RETURNING user_id
        """).fetchone()[0]

        external_id = str(
            secrets.randbelow(900000000000000000)
            + 100000000000000000
        )

        email_external_id = str(
            secrets.randbelow(900000000000000000)
            + 100000000000000000
        )

        # 4. Criar identidades de teste.
        cur.execute("""
            INSERT INTO elion.user_identities
                (user_id, provider, external_id)
            VALUES
                (%s, 'telegram', %s),
                (%s, 'email', %s)
        """, (
            user_id,
            external_id,
            user_id,
            email_external_id
        ))

        # 5. Verificar privilégios administrativos.
        role = cur.execute("""
            SELECT
                rolcanlogin,
                rolinherit,
                rolsuper,
                rolcreatedb,
                rolcreaterole,
                rolreplication,
                rolbypassrls
            FROM pg_roles
            WHERE rolname = 'elion_identity_resolver'
        """).fetchone()

        check(
            "Papel sem login, herança ou privilégios administrativos",
            role == (
                False,
                False,
                False,
                False,
                False,
                False,
                False
            )
        )

        # 6. Verificar permissões por coluna.
        allowed_columns = (
            "user_id",
            "provider",
            "external_id"
        )

        denied_columns = (
            "identity_id",
            "created_at",
            "last_seen_at"
        )

        for column in allowed_columns:
            allowed = cur.execute("""
                SELECT has_column_privilege(
                    'elion_identity_resolver',
                    'elion.user_identities',
                    %s,
                    'SELECT'
                )
            """, (column,)).fetchone()[0]

            check(
                f"SELECT permitido: {column}",
                allowed
            )

        for column in denied_columns:
            allowed = cur.execute("""
                SELECT has_column_privilege(
                    'elion_identity_resolver',
                    'elion.user_identities',
                    %s,
                    'SELECT'
                )
            """, (column,)).fetchone()[0]

            check(
                f"SELECT negado: {column}",
                not allowed
            )

        # 7. Verificar que não acessa outras tabelas.
        can_read_memories = cur.execute("""
            SELECT has_table_privilege(
                'elion_identity_resolver',
                'elion.memories',
                'SELECT'
            )
        """).fetchone()[0]

        check(
            "Sem SELECT em elion.memories",
            not can_read_memories
        )

        can_create_in_private = cur.execute("""
            SELECT has_schema_privilege(
                'elion_identity_resolver',
                'elion_private',
                'CREATE'
            )
        """).fetchone()[0]

        check(
            "Papel não conserva CREATE em elion_private",
            not can_create_in_private
        )

        # 8. Testar o acesso real sob o papel dedicado.
        cur.execute(
            "SET LOCAL ROLE elion_identity_resolver"
        )

        visible = cur.execute("""
            SELECT provider, external_id
            FROM elion.user_identities
            WHERE user_id = %s
            ORDER BY provider
        """, (user_id,)).fetchall()

        check(
            "RLS permite somente identidade Telegram",
            visible == [("telegram", external_id)]
        )

        # 9. Tentar acessar uma coluna proibida.
        cur.execute("SAVEPOINT denied_column_test")

        denied = False

        try:
            cur.execute("""
                SELECT last_seen_at
                FROM elion.user_identities
                LIMIT 1
            """)
        except psycopg.errors.InsufficientPrivilege:
            denied = True

        cur.execute(
            "ROLLBACK TO SAVEPOINT denied_column_test"
        )

        cur.execute(
            "RELEASE SAVEPOINT denied_column_test"
        )

        check(
            "Leitura de last_seen_at bloqueada",
            denied
        )

        cur.execute("RESET ROLE")

        # 10. Verificar propriedade e segurança da função.
        function = cur.execute("""
            SELECT
                r.rolname,
                p.prosecdef,
                p.proconfig
            FROM pg_proc p
            JOIN pg_namespace n
                ON n.oid = p.pronamespace
            JOIN pg_roles r
                ON r.oid = p.proowner
            WHERE n.nspname = 'elion_private'
              AND p.proname = 'resolve_telegram_identity'
        """).fetchone()

        check(
            "Função pertence ao papel dedicado",
            function is not None
            and function[0] == "elion_identity_resolver"
        )

        check(
            "Função continua SECURITY DEFINER",
            function is not None
            and function[1] is True
        )

        check(
            "search_path permanece vazio",
            function is not None
            and function[2] is not None
            and 'search_path=""' in function[2]
        )

        # 11. Testar bloqueio de acesso direto pelo backend.
        cur.execute("SET LOCAL ROLE elion_backend")
        cur.execute("SAVEPOINT backend_direct_select_test")

        direct_access_denied = False

        try:
            cur.execute("""
                SELECT count(*)
                FROM elion.user_identities
                WHERE external_id = %s
            """, (external_id,))
        except psycopg.errors.InsufficientPrivilege:
            direct_access_denied = True

        cur.execute(
            "ROLLBACK TO SAVEPOINT backend_direct_select_test"
        )
        cur.execute(
            "RELEASE SAVEPOINT backend_direct_select_test"
        )

        check(
            "Backend não pode consultar identidades diretamente",
            direct_access_denied
        )

        # 12. Testar resolução da identidade Telegram.
        resolved = cur.execute("""
            SELECT elion_private.resolve_telegram_identity(%s)
        """, (external_id,)).fetchone()[0]

        check(
            "Backend resolve identidade Telegram",
            resolved == user_id
        )

        # 13. Testar identidade de outro provedor.
        other_provider = cur.execute("""
            SELECT elion_private.resolve_telegram_identity(%s)
        """, (email_external_id,)).fetchone()[0]

        check(
            "Identidade de outro provedor não é resolvida",
            other_provider is None
        )

        # 14. Testar identificador inválido.
        invalid = cur.execute("""
            SELECT elion_private.resolve_telegram_identity(%s)
        """, ("identificador_invalido",)).fetchone()[0]

        check(
            "Identificador inválido é rejeitado",
            invalid is None
        )

        cur.execute("RESET ROLE")

    print("\nTodas as verificações foram concluídas.")

    conn.rollback()
    print("ROLLBACK executado. Nenhuma alteração foi mantida.")

except Exception as error:
    conn.rollback()

    print("\nSIMULAÇÃO INTERROMPIDA.")
    print("ROLLBACK executado.")
    print(
        f"Motivo: {type(error).__name__}: {error}"
    )

    raise

finally:
    conn.close()
