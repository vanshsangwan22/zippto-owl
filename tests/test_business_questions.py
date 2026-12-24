import pandas as pd

from src.business_questions import parse_business_questions, user_level_night_orders


def test_question_parser_requires_and_reads_all_twelve():
    markdown = "\n".join(f"{number}. Question {number}?" for number in range(1, 13))
    parsed = parse_business_questions(markdown)
    assert len(parsed) == 12
    assert parsed[1] == "Question 1?"
    assert parsed[12] == "Question 12?"


def test_user_level_experiment_denominator_keeps_zero_order_users():
    assignments = pd.DataFrame([
        {"customer_id": "F1", "experiment_group": "free_delivery"},
        {"customer_id": "F2", "experiment_group": "free_delivery"},
        {"customer_id": "C1", "experiment_group": "control"},
        {"customer_id": "C2", "experiment_group": "control"},
    ])
    night_orders = pd.DataFrame([
        {"customer_id": "F1"},
        {"customer_id": "F1"},
        {"customer_id": "C1"},
    ])
    result = user_level_night_orders(assignments, night_orders)
    means = result.groupby("experiment_group").night_orders.mean()
    assert means["free_delivery"] == 1.0
    assert means["control"] == 0.5
    assert len(result) == 4
