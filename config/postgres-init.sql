-- Init script: cree la base articles en plus de la base airflow.
-- Monte dans /docker-entrypoint-initdb.d/ du conteneur postgres.

SELECT 'CREATE DATABASE articles'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'articles')\gexec

GRANT ALL PRIVILEGES ON DATABASE articles TO airflow;
