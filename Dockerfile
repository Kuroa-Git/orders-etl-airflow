FROM apache/airflow:3.4.1

USER airflow
RUN pip install --no-cache-dir "pandas>=2.2,<4" "psycopg[binary]>=3.2,<4"
