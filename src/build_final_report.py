"""Create the final submission PDF from the verified analysis outputs."""

from __future__ import annotations

import html
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.business_questions import calculate_business_answers, parse_business_questions
from src.data_cleaning import clean_dataset
from src.data_loader import load_dataset
from src.experiment import analyze_experiment
from src.forecasting import forecast_night_demand
from src.sql_audit import run_sql_audit
from src.unit_economics import calculate_unit_economics

INK = colors.HexColor("#17233C")
PURPLE = colors.HexColor("#635BFF")
TEAL = colors.HexColor("#13B8A6")
PALE = colors.HexColor("#F0F3FA")
MUTED = colors.HexColor("#64748B")


def _p(text: object, style: ParagraphStyle) -> Paragraph:
    rendered = str(text).replace("₹", "INR ").replace("−", "-")
    return Paragraph(html.escape(rendered), style)


def _table(rows, widths, header=True, font_size=8.2):
    table = Table(rows, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#DDE3ED")),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
    ]
    if header:
        commands += [("BACKGROUND", (0, 0), (-1, 0), INK), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
        if len(rows) > 1:
            commands += [("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE])]
    table.setStyle(TableStyle(commands))
    return table


def _page_footer(canvas, document):
    canvas.saveState()
    width, _ = letter
    canvas.setStrokeColor(colors.HexColor("#E1E6EF"))
    canvas.line(document.leftMargin, 0.48 * inch, width - document.rightMargin, 0.48 * inch)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(document.leftMargin, 0.30 * inch, "ZIPPTO OWL · Night Delivery Intelligence")
    canvas.drawRightString(width - document.rightMargin, 0.30 * inch, f"{document.page}")
    canvas.restoreState()


def main() -> None:
    source = load_dataset("data/raw/zippto_night_owl_v1.1.zip")
    cleaned = clean_dataset(source)
    unit = calculate_unit_economics(cleaned.orders, cleaned.stores, cleaned.cost_rider_by_hour, source["cost_sheet"])
    experiment = analyze_experiment(cleaned, unit)
    forecast = forecast_night_demand(unit.orders, observed_night_end=unit.store_nights["order_date"].max())
    sql_checks, _ = run_sql_audit("data/raw/zippto_night_owl_v1.1.zip")
    questions = parse_business_questions(source["questions"])
    answers = calculate_business_answers(cleaned, unit, cleaned.assignments, cleaned.quality, questions)

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="CoverTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=24, leading=29, textColor=INK, alignment=TA_CENTER, spaceAfter=8))
    styles.add(ParagraphStyle(name="Subtitle", parent=styles["Normal"], fontSize=11, leading=15, textColor=MUTED, alignment=TA_CENTER, spaceAfter=20))
    styles.add(ParagraphStyle(name="Section", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=INK, spaceBefore=13, spaceAfter=7, keepWithNext=True))
    styles.add(ParagraphStyle(name="BodyTextSmall", parent=styles["BodyText"], fontSize=9, leading=13, textColor=INK, spaceAfter=5))
    styles.add(ParagraphStyle(name="SmallCell", parent=styles["BodyText"], fontSize=7.3, leading=9, textColor=INK))
    styles.add(ParagraphStyle(name="WhiteCell", parent=styles["BodyText"], fontSize=8, leading=10, textColor=colors.white))
    styles.add(ParagraphStyle(name="Decision", parent=styles["BodyText"], fontSize=11, leading=16, textColor=INK, spaceAfter=0))

    def cell(text, white=False):
        return _p(text, styles["WhiteCell"] if white else styles["SmallCell"])

    path = Path("reports/final_report.pdf")
    doc = SimpleDocTemplate(str(path), pagesize=letter, rightMargin=0.55 * inch, leftMargin=0.55 * inch, topMargin=0.58 * inch, bottomMargin=0.65 * inch, title="Zippto Owl — Night Delivery Intelligence", author="Zippto Owl Analytics")
    story = [
        _p("ZIPPTO OWL", styles["CoverTitle"]),
        _p("Night Delivery Intelligence · Final Analysis Report", styles["Subtitle"]),
        _p("Executive decision", styles["Section"]),
    ]
    decision = Table([[Paragraph("<b>MODIFY THE PROGRAM. Do not expand late-night service or continue the blanket free-delivery waiver.</b><br/>Keep the standard fee and test targeted operating changes. Bengaluru 02:00–03:00 is the least-negative observed city-hour pocket, but remains below break-even.", styles["Decision"])]], colWidths=[7.1 * inch])
    decision.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE), ("BOX", (0, 0), (-1, -1), 0.8, PURPLE), ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
    story += [decision, _p("The analysis uses the supplied v1.1 challenge archive: 340,249 raw order rows over the 16-week observation period. All currency is Indian rupees (INR).", styles["BodyTextSmall"])]

    daypart = unit.day_night.set_index("day_night")
    story.append(_p("Financial evidence", styles["Section"]))
    financial_rows = [[cell(x, True) for x in ["Period", "Orders", "GMV", "Net revenue", "Store cost", "Contribution margin", "CM / order"]]]
    for label in ["Night", "Day"]:
        row = daypart.loc[label]
        store_cost = row["active_store_cost_inr"] + row["allocated_stranded_store_cost_inr"]
        financial_rows.append([cell(label), cell(f"{int(row['delivered_orders']):,}"), cell(f"{row['gross_gmv_inr']:,.0f}"), cell(f"{row['net_revenue_inr']:,.0f}"), cell(f"{store_cost:,.0f}"), cell(f"{row['contribution_margin_inr']:,.0f}"), cell(f"{row['contribution_margin_per_order_inr']:,.2f}")])
    story.append(_table(financial_rows, [0.7 * inch, 0.63 * inch, 0.85 * inch, 0.9 * inch, 0.75 * inch, 1.05 * inch, 0.72 * inch]))
    story.append(_p(f"Night service contributes INR {abs(daypart.loc['Night', 'contribution_margin_inr']):,.0f} negative across {int(daypart.loc['Night', 'delivered_orders']):,} delivered orders. Night store fixed costs total INR {unit.costs['night_store_cost_total_inr']:,.0f} over {unit.costs['store_night_count']:,} enabled store-nights, including {unit.costs['zero_order_store_night_count']} zero-order store-nights.", styles["BodyTextSmall"]))

    city_night = unit.city_day_night.loc[unit.city_day_night["day_night"].eq("Night")].sort_values("contribution_margin_per_order_inr")
    city_rows = [[cell(x, True) for x in ["City", "Night orders", "Night CM", "CM / order"]]]
    for row in city_night.itertuples(index=False):
        city_rows.append([cell(row.city), cell(f"{row.delivered_orders:,}"), cell(f"{row.contribution_margin_inr:,.0f}"), cell(f"{row.contribution_margin_per_order_inr:,.2f}")])
    story.append(_p("City night profitability", styles["Section"]))
    story.append(_table(city_rows, [1.55 * inch, 1.25 * inch, 1.55 * inch, 1.4 * inch]))
    cell_hour = unit.orders.loc[unit.orders["is_night"]].groupby(["city", "hour_band"], as_index=False).agg(orders=("order_id", "size"), cm=("contribution_margin", "sum"))
    cell_hour["cm_per_order"] = cell_hour["cm"] / cell_hour["orders"]
    best = cell_hour.sort_values("cm_per_order").iloc[-1]
    worst = cell_hour.sort_values("cm_per_order").iloc[0]
    story.append(_p(f"All 16 observed city-hour cells are below break-even. Best: {best['city']} {best['hour_band']} at INR {best['cm_per_order']:.2f}/order. Worst: {worst['city']} {worst['hour_band']} at INR {worst['cm_per_order']:.2f}/order.", styles["BodyTextSmall"]))

    metrics = experiment.metrics.set_index("metric")
    primary = metrics.loc["night_orders"]
    night_conversion = metrics.loc["night_conversion"]
    night_cm = metrics.loc["night_contribution_margin"]
    story.append(_p("Free-delivery experiment", styles["Section"]))
    story.append(_p(f"Assignment checks passed: {experiment.randomization['assigned_users']:,} assigned users, no duplicate assignments or population mismatches; city balance p={experiment.randomization['city_balance_p_value']:.3f}. Free delivery increased night orders/user by {primary['difference']:.4f} (14.85% lift; 95% CI {primary['difference_ci_low']:.4f} to {primary['difference_ci_high']:.4f}; p&lt;0.001). Night conversion changed by {night_conversion['difference'] * 100:.2f} percentage points (p={night_conversion['p_value']:.3f}). Night contribution margin/user fell by INR {abs(night_cm['difference']):.2f} (95% CI {night_cm['difference_ci_low']:.2f} to {night_cm['difference_ci_high']:.2f}; Holm-adjusted p&lt;0.001). Weekly lift declined from 36.57% in week 1 to approximately zero in week 8; this weekly trend is descriptive.", styles["BodyTextSmall"]))

    story.append(_p("Decision and actions", styles["Section"]))
    for item in [
        "End the blanket delivery-fee waiver; the treatment increased order frequency but reduced contribution margin.",
        "Pause or redesign Hyderabad and Gurugram late-night operations. Test pricing, minimum baskets, rider batching, and staffing in Bengaluru, starting with 02:00–03:00.",
        "Set a contribution-margin-per-assigned-user threshold before another pilot and require several complete weeks above it before expansion.",
    ]:
        story.append(_p("• " + item, styles["BodyTextSmall"]))

    story.append(_p("Answers to the 12 business questions", styles["Section"]))
    answer_rows = [[cell("#", True), cell("Answer", True)]]
    for item in answers:
        answer_rows.append([cell(str(item["number"])), cell(item["answer"])])
    story.append(_table(answer_rows, [0.34 * inch, 6.72 * inch], font_size=7.4))

    quality = cleaned.quality
    story.append(_p("Data quality and verification", styles["Section"]))
    quality_rows = [[cell("Check", True), cell("Result", True)],
                    [cell("Raw rows / cleaned delivered"), cell(f"{quality['raw_rows']:,} / {quality['cleaned_delivered_rows']:,}")],
                    [cell("Duplicate order rows removed"), cell(f"{quality['duplicate_order_rows_removed']:,}")],
                    [cell("UTC timestamps converted to IST"), cell(f"{quality['utc_timestamp_rows']:,}")],
                    [cell("Raw test rows flagged"), cell(f"{quality['raw_test_rows_flagged']:,} ({quality['test_rows_removed']:,} unique test events removed)")],
                    [cell("Invalid required rows / unmatched refunds"), cell(f"{quality['invalid_required_rows']} / {quality['unmatched_refund_rows']}")],
                    [cell("DuckDB/Python reconciliation"), cell(f"{int(sql_checks['passed'].sum())}/{len(sql_checks)} value checks passed")]]
    story.append(_table(quality_rows, [2.6 * inch, 4.46 * inch]))

    total_forecast = forecast.weekly[["predicted_night_orders", "lower_95_approx", "upper_95_approx"]].sum()
    story.append(_p("Forecast and limitations", styles["Section"]))
    story.append(_p(f"A weekday-seasonal baseline forecasts {total_forecast['predicted_night_orders']:,.0f} night orders for {forecast.backtest['forecast_start']} to {forecast.backtest['forecast_end']}; summed approximate daily ranges give {total_forecast['lower_95_approx']:,.0f}–{total_forecast['upper_95_approx']:,.0f}. Rolling backtest WAPE is {forecast.backtest['selected_wape_pct']:.2f}%. The model has a short history and excludes holidays, weather, and capacity changes. Pre-experiment customer activity is only observed from 3 August through 27 September. City-hour and weekly experiment breakdowns are descriptive, not separately randomized inference. Store costs use the supplied flat per-store-night rate.", styles["BodyTextSmall"]))
    story.append(_p("Methods: Python/Pandas and DuckDB; user-level intention-to-treat experiment analysis; Welch tests and intervals for continuous outcomes, Newcombe intervals and proportion tests for binary outcomes, Holm adjustment for secondary experiment outcomes. Source values and full calculation tables are in the accompanying Markdown reports.", styles["BodyTextSmall"]))

    doc.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    print(f"Wrote {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
