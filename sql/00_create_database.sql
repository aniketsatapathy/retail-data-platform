-- Run once in pgAdmin, connected as postgres.
-- Select and run each statement SEPARATELY: CREATE DATABASE cannot run
-- inside a transaction, and pgAdmin wraps several statements in one.

-- 1. A limited user for the pipeline. Choose your own password.
--    Do not save your real password in this file: Git tracks it.
CREATE ROLE olist_app LOGIN PASSWORD 'choose_a_password';

-- 2. The project database, owned by that user.
CREATE DATABASE olist_analytics OWNER olist_app ENCODING 'UTF8' TEMPLATE template0;

-- 3. A separate, empty database for the automated tests.
CREATE DATABASE olist_test OWNER olist_app ENCODING 'UTF8' TEMPLATE template0;
