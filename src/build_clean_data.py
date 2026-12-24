"""Build the local cleaned tables and data-quality report from the source ZIP."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.data_cleaning import clean_dataset
from src.data_loader import load_dataset


def render_quality_report(quality: dict) -> str:
    checks = [
        ("Exact duplicate rows", quality["exact_duplicate_rows_detected"], "Detected exact repeats; included in order_id deduplication", 0),
        ("Duplicate business order rows", quality["duplicate_order_rows_removed"], "Kept one record per order_id after confirming normalized payloads match", quality["remaining_duplicate_order_ids"]),
        ("Inconsistent city values", quality["city_rows_normalized"], "Mapped observed spelling/case variants to canonical city names", 0),
        ("UTC timestamps", quality["utc_timestamp_rows"], "Converted legacy_pos UTC timestamps to Asia/Kolkata; app timestamps localized as IST", 0),
        ("Test order rows", quality["raw_test_rows_flagged"], f"Removed is_test=true events after de-duplication ({quality['test_rows_removed']:,} unique events)", 0),
        ("Invalid required fields", quality["invalid_required_rows"], "None found; pipeline stops if required fields are missing", quality["invalid_required_rows"]),
        ("Unknown city values", quality["unknown_city_rows"], "None found; pipeline stops on unrecognized city values", quality["unknown_city_rows"]),
        ("Unknown statuses", quality["unknown_status_rows"], "None found; pipeline stops on unrecognized statuses", quality["unknown_status_rows"]),
        ("Unmatched refund rows", quality["unmatched_refund_rows"], "Refund -R IDs linked to delivered base order IDs; all matched", quality["unmatched_refund_rows"]),
    ]
    lines = [
        "# Data quality report",
        "",
        "Generated from the supplied v1.1 archive by `python -m src.build_clean_data`.",
        "Raw source files are read directly from the ZIP and are not modified.",
        "",
        f"- Raw order rows: **{quality['raw_rows']:,}**",
        f"- Clean order-event rows after de-duplication and test removal: **{quality['rows_after_dedup_and_test_removal']:,}**",
        f"- Raw rows flagged as tests: **{quality['raw_test_rows_flagged']:,}** ({quality['test_rows_removed']:,} unique test events removed after de-duplication)",
        f"- Clean delivered rows: **{quality['cleaned_delivered_rows']:,}**",
        f"- Refund rows retained for financial calculations: **{quality['cleaned_refund_rows']:,}**",
        f"- Cancelled rows retained for audit: **{quality['cleaned_cancelled_rows']:,}**",
        "",
        "| Issue | Rows affected | Fix applied | Rows remaining |",
        "|---|---:|---|---:|",
    ]
    for issue, affected, fix, remaining in checks:
        lines.append(f"| {issue} | {affected:,} | {fix} | {remaining:,} |")
    lines.extend([
        "",
        "## Cleaning decisions",
        "",
        "- Timestamps from `app` are naive local IST values. Timestamps from `legacy_pos` carry a `Z` suffix and are converted from UTC to IST.",
        "- City aliases are normalized with an explicit mapping based on the observed dataset values.",
        "- Duplicate resolution uses `order_id` after verifying that all normalized business fields agree within each ID. Conflicting IDs stop the pipeline for review.",
        "- Test rows are removed. Refund rows remain as negative financial events and are linked to delivered orders by removing the terminal `-R` suffix.",
        "- Cancelled rows remain in the cleaned audit table but are excluded from delivered-order analyses.",
        "",
        "The cleaned outputs are local files under `data/processed/` and are excluded from Git.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", dest="archive", default="data/raw/zippto_night_owl_v1.1.zip", help="Path to supplied dataset ZIP")
    parser.add_argument("--output-dir", default="data/processed", help="Directory for local cleaned CSV outputs")
    args = parser.parse_args()

    result = clean_dataset(load_dataset(args.archive))
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    result.orders.to_csv(output_dir / "orders_clean.csv", index=False)
    for name in ["customers", "stores", "riders", "assignments", "cost_rider_by_hour"]:
        getattr(result, name).to_csv(output_dir / f"{name}_clean.csv", index=False)
    report_path = Path("reports/data_quality_report.md")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_quality_report(result.quality), encoding="utf-8")
    print(f"Built cleaned tables in {output_dir}")
    for key, value in result.quality.items():
        print(f"{key}: {value}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
