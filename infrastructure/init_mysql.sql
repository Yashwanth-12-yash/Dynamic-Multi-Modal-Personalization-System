-- ==============================================================================
-- Dynamic Multi-Modal Personalization System - MySQL 8 Initialization Script
-- ==============================================================================
-- Before executing, replace 'REPLACE_WITH_STRONG_PASSWORD' with your chosen password
-- and set the identical password in backend/.env -> DATABASE_URL.
--
-- Example execution on Windows PowerShell:
--   & "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p < infrastructure\init_mysql.sql
-- ==============================================================================

CREATE DATABASE IF NOT EXISTS dmps_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'dmps_user'@'localhost' IDENTIFIED BY 'REPLACE_WITH_STRONG_PASSWORD';
CREATE USER IF NOT EXISTS 'dmps_user'@'127.0.0.1' IDENTIFIED BY 'REPLACE_WITH_STRONG_PASSWORD';

GRANT ALL PRIVILEGES ON dmps_db.* TO 'dmps_user'@'localhost';
GRANT ALL PRIVILEGES ON dmps_db.* TO 'dmps_user'@'127.0.0.1';

FLUSH PRIVILEGES;
