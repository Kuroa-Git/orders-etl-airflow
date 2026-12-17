# Orders ETL with Airflow

Учебный проект: ежедневная загрузка заказов из CSV, валидация и подготовка данных, сохранение в PostgreSQL. Используются Python, pandas, Apache Airflow, pytest, psycopg и Docker Compose.

## Макет

- `data/orders.csv` — исходные учебные заказы
- `dags/` — Airflow DAG
- `src/orders_etl/` — логика чтения, проверки и преобразования данных
- `tests/` — pytest-тесты

## Контракт данных

CSV содержит `order_id`, `created_at`, `customer_id`, `product`, `quantity`, `unit_price`, `status`. Допустимые статусы: `paid`, `shipped`, `cancelled`. Валидные заказы получат вычисляемое поле `total_amount = quantity * unit_price`.

Некорректные строки отклоняются с указанием причины, не прерывая пакет. Пустой файл и отсутствие обязательных колонок приводят к ошибке. Повторный запуск безопасен: существующий `order_id` обновляется через `INSERT ... ON CONFLICT`.

## Архитектура

- `dags/orders_etl_dag.py` — ежедневный DAG с задачами валидации и сохранения.
- `src/orders_etl/validation.py` — чтение CSV через pandas, проверка записей, подсчёт суммы через `Decimal`.
- `src/orders_etl/storage.py` — схема PostgreSQL и идемпотентный upsert.
- `tests/test_validation.py` — проверки валидных данных, отклонений, дубликатов и ошибочного входного файла.
- `docker-compose.yaml` и `Dockerfile` — Airflow и PostgreSQL в Linux-контейнерах.

Airflow передаёт между задачами небольшой JSON-совместимый payload через XCom. DataFrame и большие наборы данных не следует передавать через XCom в production.

## Результат проверки

Проверен ручной запуск DAG и pytest. В успешном прогоне обработано 5 заказов: принято 5, отклонено 0, вставлено в PostgreSQL 5, обновлено 0. Все проверки pytest прошли успешно.

Для дополнительной проверки повторного запуска триггерните DAG ещё раз. Ожидается, что строки будут обновлены по существующему `order_id`, а повторных записей в таблице не появится.

## Запуск pytest

Для самостоятельной проверки результатов тестов необходимо из папки проекта открыть PowerShell и установить pytest и pandas командой ниже:

```powershell
python -m pip install pytest pandas
```
После успешной установки, вы можете запустить проверку в этом же терминале и получить успешное выполнение всех тестов:

```powershell
python -m pytest
```

## Запуск локально в Docker

Airflow не поддерживает запуск на Windows как нативной ОС; используйте Docker Desktop с Linux containers (или WSL2). В корне проекта откройте PowerShell:

```powershell
docker compose build
docker compose up -d
docker compose logs -f airflow
```

При первом запуске `airflow standalone` инициализирует Airflow и напечатает учётные данные администратора в логах. Откройте <http://localhost:8080> и используйте логин/пароль из этих логов. Найдите DAG `orders_csv_to_postgres`, включите его тумблер и нажмите **Trigger DAG** для ручного запуска. Планировщик затем запускает его ежедневно.

Состояние DAG и его задачи смотрите в Airflow UI: выберите DAG, откройте **Grid**, затем нужный запуск и задачу. Там доступны логи, включая причины отклонения строк и счётчики вставок/обновлений.

Полезные команды:

```powershell
docker compose ps
docker compose logs -f airflow
docker compose down
```

`docker compose down` останавливает контейнеры, но оставляет данные в томах. Чтобы удалить и данные PostgreSQL/Airflow, выполните `docker compose down --volumes`.

Это локальная учебная конфигурация: пароль БД задан для разработки, а метаданные Airflow сохраняются в быстром локальном хранилище контейнера. Не используйте эти настройки в production.
