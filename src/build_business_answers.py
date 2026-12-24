"""Generate the answer table for all 12 supplied business questions."""

from pathlib import Path

from src.business_questions import calculate_business_answers, parse_business_questions
from src.data_cleaning import clean_dataset
from src.data_loader import load_dataset
from src.unit_economics import calculate_unit_economics


def main() -> None:
    data = load_dataset("data/raw/zippto_night_owl_v1.1.zip")
    cleaned = clean_dataset(data)
    unit = calculate_unit_economics(cleaned.orders, cleaned.stores, cleaned.cost_rider_by_hour, data["cost_sheet"])
    answers = calculate_business_answers(
        cleaned,
        unit,
        cleaned.assignments,
        cleaned.quality,
        parse_business_questions(data["questions"]),
    )

    lines = [
        "# Answers to the 12 business questions",
        "",
        "Generated from the supplied `questions.md`, cleaned source tables, and reproducible Python calculations.",
        "Run `python -m src.build_business_answers` to regenerate this report. Currency is INR.",
        "",
        "| # | Exact question | Final answer | Python calculation | Interpretation |",
        "|---:|---|---|---|---|",
    ]
    for item in answers:
        question = item["question"].replace("|", "\\|")
        answer = item["answer"].replace("|", "\\|")
        calc = item["calculation"].replace("|", "\\|")
        interpretation = item["interpretation"].replace("|", "\\|")
        lines.append(f"| {item['number']} | {question} | {answer} | `{calc}` | {interpretation} |")
    lines.extend([
        "",
        "## Reproducibility notes",
        "",
        "- Cleaning and source profiling are implemented in `src/data_cleaning.py`.",
        "- Contribution margin and complete store-night cost allocation are implemented in `src/unit_economics.py`.",
        "- These answers are descriptive. Question 12 does not claim statistical significance; user-level inference and uncertainty are reported in the experiment analysis phase.",
        "",
    ])
    Path("reports/business_analysis.md").write_text("\n".join(lines), encoding="utf-8")
    print("Wrote reports/business_analysis.md")
    for item in answers:
        print(f"{item['number']}. {item['answer']}")


if __name__ == "__main__":
    main()
