import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd

from src.sql_audit import _named_queries, run_sql_audit


def _write_csv(archive, name, frame):
    archive.writestr(name, frame.to_csv(index=False))


def _mini_dataset(path):
    orders = pd.DataFrame([
        {"order_id": "O1", "customer_id": "C1", "store_id": "S1", "rider_id": "R1", "city": "Mumbai", "created_at": "2026-09-28 01:00:00", "source_system": "app", "status": "DELIVERED", "gmv": 100.0, "discount": 0.0, "delivery_fee": 15.0, "promo_code": "", "promised_minutes": 10, "delivered_minutes": 9.0, "is_test": False},
        {"order_id": "O1", "customer_id": "C1", "store_id": "S1", "rider_id": "R1", "city": "Mumbai", "created_at": "2026-09-28 01:00:00", "source_system": "app", "status": "DELIVERED", "gmv": 100.0, "discount": 0.0, "delivery_fee": 15.0, "promo_code": "", "promised_minutes": 10, "delivered_minutes": 9.0, "is_test": False},
        {"order_id": "O1-R", "customer_id": "C1", "store_id": "S1", "rider_id": "R1", "city": "Mumbai", "created_at": "2026-09-28 01:00:00", "source_system": "app", "status": "REFUNDED", "gmv": -20.0, "discount": 0.0, "delivery_fee": 0.0, "promo_code": "", "promised_minutes": 10, "delivered_minutes": None, "is_test": False},
        {"order_id": "D1", "customer_id": "C2", "store_id": "S1", "rider_id": "R1", "city": "Mumbai", "created_at": "2026-09-29 12:00:00", "source_system": "app", "status": "DELIVERED", "gmv": 200.0, "discount": 10.0, "delivery_fee": 15.0, "promo_code": "", "promised_minutes": 10, "delivered_minutes": 12.0, "is_test": False},
        {"order_id": "T1", "customer_id": "C2", "store_id": "S1", "rider_id": "R1", "city": "Mumbai", "created_at": "2026-09-29 13:00:00", "source_system": "app", "status": "DELIVERED", "gmv": 1.0, "discount": 0.0, "delivery_fee": 0.0, "promo_code": "", "promised_minutes": 10, "delivered_minutes": 10.0, "is_test": True},
    ])
    customers = pd.DataFrame([
        {"customer_id": "C1", "city": "Mumbai", "signup_date": "2026-01-01"},
        {"customer_id": "C2", "city": "Mumbai", "signup_date": "2026-01-01"},
    ])
    stores = pd.DataFrame([{"store_id": "S1", "city": "Mumbai", "night_enabled": True}])
    riders = pd.DataFrame([{"rider_id": "R1", "city": "Mumbai"}])
    assignments = pd.DataFrame([
        {"customer_id": "C1", "experiment_group": "free_delivery", "assigned_at": "2026-09-28"},
        {"customer_id": "C2", "experiment_group": "control", "assigned_at": "2026-09-28"},
    ])
    rider_costs = pd.DataFrame([{"hour": h, "rider_cost_per_order": 58.0 if h < 4 else 34.0} for h in range(24)])
    with ZipFile(path, "w") as archive:
        _write_csv(archive, "orders.csv", orders)
        _write_csv(archive, "customers.csv", customers)
        _write_csv(archive, "stores.csv", stores)
        _write_csv(archive, "riders.csv", riders)
        _write_csv(archive, "experiment_assignment.csv", assignments)
        _write_csv(archive, "cost_rider_by_hour.csv", rider_costs)
        archive.writestr("cost_sheet.json", json.dumps({"gross_margin_on_goods": 0.22, "packaging_cost_per_order": 7.0, "night_store_cost_per_store_per_night_inr": 2300.0}))
        archive.writestr("questions.md", "# Mini test\n")


def test_named_query_parser_finds_all_twelve_business_questions():
    queries = _named_queries(Path("sql/business_questions.sql").read_text(encoding="utf-8"))
    assert len(queries) == 12
    assert "q12_experiment_orders_per_assigned_user" in queries


def test_duckdb_queries_reconcile_to_python_on_small_archive(tmp_path):
    archive = tmp_path / "mini.zip"
    _mini_dataset(archive)
    checks, results = run_sql_audit(archive)
    assert checks.passed.all()
    assert len(results["q12_experiment_orders_per_assigned_user"]) == 2
    q6 = results["q6_contribution_margin_by_daypart"].set_index("day_night")
    assert q6.loc["Night", "store_cost_inr"] == 4600.0
    assert q6.loc["Day", "store_cost_inr"] == 0.0
