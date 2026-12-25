-- Create the read-only application role (local development only).
-- Run inside the chinook database as the postgres superuser:
--   docker exec -i pg psql -U postgres -d chinook -v ON_ERROR_STOP=1 < db/create_reader.sql

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'reader') THEN
        CREATE ROLE reader LOGIN PASSWORD 'reader';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE chinook TO reader;
GRANT USAGE ON SCHEMA public TO reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO reader;

ALTER ROLE reader SET default_transaction_read_only = on;
ALTER ROLE reader SET statement_timeout = '5s';
ALTER ROLE reader SET temp_file_limit = '100MB';
ALTER ROLE reader CONNECTION LIMIT 10;
REVOKE TEMPORARY ON DATABASE chinook FROM PUBLIC;
