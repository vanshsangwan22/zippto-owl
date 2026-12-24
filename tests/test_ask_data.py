import pandas as pd

from src.ask_data import answer_question


def _model():
    return {"quality": {"duplicate_order_rows_removed": 37, "utc_timestamp_rows": 102_224}}


def _orders():
    return pd.DataFrame([
        {"order_id": "O1", "customer_id": "C1", "city": "Mumbai", "is_night": True, "day_night": "Night", "gmv": 100.0, "refund_gmv": -10.0, "net_gmv": 90.0, "contribution_margin": -5.0, "delivered_minutes": 9.0, "promised_minutes": 10},
        {"order_id": "O2", "customer_id": "C2", "city": "Bengaluru", "is_night": False, "day_night": "Day", "gmv": 200.0, "refund_gmv": 0.0, "net_gmv": 200.0, "contribution_margin": 30.0, "delivered_minutes": 12.0, "promised_minutes": 10},
    ])


def test_assistant_answers_supported_question_from_current_rows():
    result = answer_question("What share of orders are at night?", _orders(), _model())
    assert "50.00%" in result["answer"]
    assert "mean(is_night)" in result["calculation"]


def test_assistant_refuses_to_invent_for_unsupported_question():
    result = answer_question("Will Zippto beat every competitor next year?", _orders(), _model())
    assert "can’t answer" in result["answer"]
    assert result["table"] is None


def test_assistant_asks_for_explicit_filters_for_relative_dates():
    result = answer_question("How many orders did we get last week?", _orders(), _model())
    assert "Set the dashboard Date range" in result["answer"]
    assert "No calculation run" in result["calculation"]


def test_assistant_refuses_unvalidated_experiment_subgroups():
    result = answer_question("What was free delivery lift in Hyderabad?", _orders(), _model())
    assert "not a city-specific" in result["answer"]
    assert "No subgroup inference" in result["calculation"]

