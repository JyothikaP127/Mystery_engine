-- Mystery Engine: one-time local PostgreSQL setup.
--
-- Run from the backend/ folder as the PostgreSQL admin user:
--     psql -h localhost -U postgres -d postgres -f scripts/setup_local_db.sql
--
-- psql asks for the admin password first, then asks you to choose a password
-- for the application role. Passwords are typed into psql's own prompt; they
-- never appear in this file, the terminal output, or shell history.
--
-- Safe to re-run: existing objects are left alone (only the role password is
-- set again). Nothing is dropped, and no other database or role is touched.

\set ON_ERROR_STOP on

-- 1. Application role: can log in, nothing more. Not a superuser.
SELECT 'CREATE ROLE mystery_engine_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mystery_engine_app')
\gexec

\echo
\echo 'Choose a password for the mystery_engine_app role (you will put it in backend/.env):'
\password mystery_engine_app

-- 2. Databases owned by the app role, so it can run migrations in them.
--    mystery_engine       - local development data
--    mystery_engine_test  - disposable database for integration tests
SELECT 'CREATE DATABASE mystery_engine OWNER mystery_engine_app ENCODING ''UTF8'''
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'mystery_engine')
\gexec

SELECT 'CREATE DATABASE mystery_engine_test OWNER mystery_engine_app ENCODING ''UTF8'''
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'mystery_engine_test')
\gexec

-- 3. Only the app role (and admins) may connect to these databases.
REVOKE ALL ON DATABASE mystery_engine FROM PUBLIC;
REVOKE ALL ON DATABASE mystery_engine_test FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE mystery_engine TO mystery_engine_app;
GRANT CONNECT, TEMPORARY ON DATABASE mystery_engine_test TO mystery_engine_app;

\echo
\echo 'Done. Summary:'
SELECT rolname, rolsuper, rolcreatedb, rolcreaterole
FROM pg_roles WHERE rolname = 'mystery_engine_app';
SELECT datname, pg_get_userbyid(datdba) AS owner
FROM pg_database WHERE datname IN ('mystery_engine', 'mystery_engine_test');
