from pathlib import Path
import shutil
import pandas as pd
import great_expectations as gx
from great_expectations.core.expectation_configuration import ExpectationConfiguration

BASE_DIR = Path(__file__).resolve().parent
HISTORICAL_CSV = BASE_DIR / "historical_sales.csv"
REPORTS_DIR = BASE_DIR / "reports"

ONBOARDING_SUITE_NAME = "reference_onboarding_suite"
VALIDATION_SUITE_NAME = "daily_sales_dq_suite"
CHECKPOINT_NAME = "daily_sales_checkpoint"

EMAIL_REGEX = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"


def build_category_partition(csv_path: Path) -> dict:
    """Строит partition_object (гистограмму долей категорий) по историческим данным."""
    df_hist = pd.read_csv(csv_path)
    freq = df_hist["category"].dropna().value_counts(normalize=True).sort_index()
    return {
        "values": freq.index.tolist(),
        "weights": [float(w) for w in freq.values],
    }


def main():
    context = gx.get_context(mode="file", project_root_dir=str(BASE_DIR))

    # 1. Загружаем правила от Data Assistant и переносим их в набор для SQL-валидации
    onboarding_suite = context.get_expectation_suite(ONBOARDING_SUITE_NAME)
    validation_suite = context.add_or_update_expectation_suite(
        expectation_suite_name=VALIDATION_SUITE_NAME
    )

    # Копируем ожидания из Data Assistant (исключая специфичные для Pandas проверки типов
    # и квантили/stdev, которые не поддерживаются движком SQLite)
    sqlite_unsupported = {
        "expect_column_quantile_values_to_be_between",
        "expect_column_median_to_be_between",
        "expect_column_stdev_to_be_between",
    }
    for exp in onboarding_suite.expectations:
        if exp.expectation_type not in sqlite_unsupported:
            validation_suite.add_expectation(expectation_configuration=exp)

    # 2. Добавляем ручные проверки: amount != null, amount > 0, валидный email
    validation_suite.add_expectation(
        ExpectationConfiguration(
            expectation_type="expect_column_values_to_not_be_null",
            kwargs={"column": "amount"},
        )
    )
    validation_suite.add_expectation(
        ExpectationConfiguration(
            expectation_type="expect_column_values_to_be_between",
            kwargs={"column": "amount", "min_value": 0, "strict_min": True},
        )
    )
    validation_suite.add_expectation(
        ExpectationConfiguration(
            expectation_type="expect_column_values_to_match_regex",
            kwargs={"column": "user_email", "regex": EMAIL_REGEX},
        )
    )

    # 3. Проверка на дрейф данных (KL-дивергенция) по столбцу category
    partition_object = build_category_partition(HISTORICAL_CSV)
    print("Эталонное распределение category (partition_object):", partition_object)

    validation_suite.add_expectation(
        ExpectationConfiguration(
            expectation_type="expect_column_kl_divergence_to_be_less_than",
            kwargs={
                "column": "category",
                "partition_object": partition_object,
                "threshold": 0.1,
            },
        )
    )

    context.add_or_update_expectation_suite(expectation_suite=validation_suite)

    # 4. Подключаем SQL-актив daily_sales и создаём Checkpoint
    sql_source = context.get_datasource("sqlite_warehouse")
    daily_sales_asset = sql_source.get_asset("daily_sales")
    sql_batch_request = daily_sales_asset.build_batch_request()

    checkpoint = context.add_or_update_checkpoint(
        name=CHECKPOINT_NAME,
        validations=[
            {
                "batch_request": sql_batch_request,
                "expectation_suite_name": VALIDATION_SUITE_NAME,
            }
        ],
    )

    # 5. Запуск Checkpoint
    print("Запуск Checkpoint на таблице daily_sales (SQLite)...")
    result = checkpoint.run()
    print(f"Итоговый статус валидации (success): {result.success}")

    # Краткая сводка по ключевым проверкам в консоль
    val_result = next(iter(result.run_results.values()))["validation_result"]
    stats = val_result.statistics
    print(
        f"Проверено правил: {stats['evaluated_expectations']}, "
        f"успешно: {stats['successful_expectations']}, "
        f"провалено: {stats['unsuccessful_expectations']} "
        f"({stats['success_percent']:.1f}%)"
    )

    # 6. Пересборка Data Docs и экспорт файла №2 (результат SQL-валидации и дрейфа)
    context.build_data_docs()

    docs_site_dir = BASE_DIR / "gx" / "uncommitted" / "data_docs" / "local_site"
    val_html_files = sorted(
        (docs_site_dir / "validations" / VALIDATION_SUITE_NAME).rglob("*.html"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    REPORTS_DIR.mkdir(exist_ok=True)
    exported_val_html = REPORTS_DIR / "2_sql_validation_and_drift.html"
    if val_html_files:
        shutil.copy2(val_html_files[0], exported_val_html)
        print(f"Data Docs №2 (SQL-валидация + дрейф) сохранён: {exported_val_html}")

    # Открываем Data Docs в браузере
    context.open_data_docs()


if __name__ == "__main__":
    main()
