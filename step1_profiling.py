from pathlib import Path
import shutil
import great_expectations as gx

BASE_DIR = Path(__file__).resolve().parent
HISTORICAL_CSV = BASE_DIR / "historical_sales.csv"
DB_PATH = BASE_DIR / "sales_warehouse.db"
REPORTS_DIR = BASE_DIR / "reports"
ONBOARDING_SUITE_NAME = "reference_onboarding_suite"


def main():
    if not HISTORICAL_CSV.exists() or not DB_PATH.exists():
        raise FileNotFoundError(
            "Сначала запустите generate_data.py для создания historical_sales.csv и sales_warehouse.db."
        )

    # 1. Инициализация файлового контекста данных (создаёт/загружает папку gx/)
    context = gx.get_context(mode="file", project_root_dir=str(BASE_DIR))

    # 2. Подключение Pandas Datasource для historical_sales.csv (актив reference_data)
    pandas_source = context.sources.add_or_update_pandas(name="pandas_csv_source")
    reference_asset = pandas_source.add_csv_asset(
        name="reference_data",
        filepath_or_buffer=str(HISTORICAL_CSV),
    )

    # 3. Подключение SQL Datasource к SQLite sales_warehouse.db (таблица daily_sales)
    sql_source = context.sources.add_or_update_sqlite(
        name="sqlite_warehouse",
        connection_string=f"sqlite:///{DB_PATH.as_posix()}",
    )
    sql_source.add_table_asset(name="daily_sales", table_name="daily_sales")

    # 4. Запуск Onboarding Data Assistant на активе reference_data
    print("Запуск Onboarding Data Assistant на reference_data...")
    ref_batch_request = reference_asset.build_batch_request()
    onboarding_result = context.assistants.onboarding.run(
        batch_request=ref_batch_request,
    )

    # 5. Сохранение полученного набора ожиданий
    onboarding_suite = onboarding_result.get_expectation_suite(
        expectation_suite_name=ONBOARDING_SUITE_NAME
    )
    context.add_or_update_expectation_suite(expectation_suite=onboarding_suite)

    print(
        f"Сохранено ожиданий от Data Assistant ({ONBOARDING_SUITE_NAME}): "
        f"{len(onboarding_suite.expectations)}"
    )

    # 6. Генерация Data Docs (файл №1 — правила от Data Assistant)
    context.build_data_docs()

    docs_site_dir = BASE_DIR / "gx" / "uncommitted" / "data_docs" / "local_site"
    suite_html = docs_site_dir / "expectations" / f"{ONBOARDING_SUITE_NAME}.html"

    REPORTS_DIR.mkdir(exist_ok=True)
    exported_suite_html = REPORTS_DIR / "1_data_assistant_suite.html"
    if suite_html.exists():
        shutil.copy2(suite_html, exported_suite_html)
        print(f"Data Docs №1 (Data Assistant) сохранён: {exported_suite_html}")

    # Открываем Data Docs в браузере
    context.open_data_docs()


if __name__ == "__main__":
    main()
