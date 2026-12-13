"""
Automated 30-item Canadian/Quebec benchmark basket price-gap report generator.
Reads deals from the local database (or a provided JSON fixture) and outputs
Markdown and JSON summaries comparing chain basket totals.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parents[1]
for p in (str(BACKEND_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

BENCHMARK_BASKET_30: List[str] = [
    "milk 2%",
    "eggs",
    "butter",
    "cheddar cheese",
    "greek yogurt",
    "chicken breast",
    "ground beef",
    "pork chops",
    "salmon",
    "bacon",
    "apples",
    "bananas",
    "oranges",
    "tomatoes",
    "lettuce",
    "broccoli",
    "carrots",
    "onions",
    "potatoes",
    "garlic",
    "bread",
    "pasta",
    "rice",
    "flour",
    "sugar",
    "olive oil",
    "tomato sauce",
    "coffee",
    "orange juice",
    "black beans",
]


def compute_basket_report(
    deals_by_chain: Dict[str, List[Dict[str, Any]]],
    basket_items: List[str] = BENCHMARK_BASKET_30,
) -> Dict[str, Any]:
    from app.services.ingredient_matching_service import ingredient_matching_service

    chain_results: List[Dict[str, Any]] = []
    for chain, chain_deals in sorted(deals_by_chain.items()):
        total = 0.0
        matched = 0
        missing: List[str] = []
        breakdown: List[Dict[str, Any]] = []
        for item in basket_items:
            ranked = ingredient_matching_service.rank_candidate_skus(item, chain_deals, top_k=1)
            if ranked:
                best = ranked[0]
                price = float(best["price"])
                total += price
                matched += 1
                breakdown.append({"item": item, "matched": best["name"], "price": round(price, 2)})
            else:
                missing.append(item)

        chain_results.append({
            "chain": chain,
            "total": round(total, 2),
            "matched_count": matched,
            "missing_count": len(missing),
            "coverage_pct": round((matched / len(basket_items)) * 100.0, 1) if basket_items else 0.0,
            "breakdown": breakdown,
        })

    chain_results.sort(key=lambda c: (-c["matched_count"], c["total"]))
    cheapest = chain_results[0] if chain_results else None
    priciest = max(chain_results, key=lambda c: c["total"]) if chain_results else None
    price_gap = round((priciest["total"] - cheapest["total"]), 2) if cheapest and priciest else 0.0

    return {
        "benchmark_item_count": len(basket_items),
        "cheapest_chain": cheapest["chain"] if cheapest else None,
        "priciest_chain": priciest["chain"] if priciest else None,
        "max_price_gap": price_gap,
        "chains": chain_results,
    }


def format_markdown_report(report: Dict[str, Any]) -> str:
    lines = [
        f"# Fresh Deal — {report['benchmark_item_count']}-Item Benchmark Basket Report",
        "",
        f"- **Cheapest Chain:** {report.get('cheapest_chain') or 'N/A'}",
        f"- **Highest Chain:** {report.get('priciest_chain') or 'N/A'}",
        f"- **Max Price Gap:** ${report.get('max_price_gap', 0.0):.2f}",
        "",
        "| Chain | Basket Total | Matched Items | Coverage |",
        "|---|---:|---:|---:|",
    ]
    for c in report.get("chains", []):
        lines.append(
            f"| {c['chain']} | ${c['total']:.2f} | {c['matched_count']}/{report['benchmark_item_count']} | {c['coverage_pct']}% |"
        )
    return "\n".join(lines)


def load_deals_from_db() -> Dict[str, List[Dict[str, Any]]]:
    from sqlmodel import Session, select
    from app.core.db import engine
    from app.models.all_models import Deal, Product, Store

    by_chain: Dict[str, List[Dict[str, Any]]] = {}
    with Session(engine) as session:
        rows = session.exec(
            select(Deal, Product, Store)
            .join(Product, Deal.product_id == Product.id)
            .join(Store, Deal.store_id == Store.id)
        ).all()
        for deal, product, store in rows:
            by_chain.setdefault(store.chain, []).append({
                "deal_id": deal.id,
                "product_id": product.id,
                "store_id": store.id,
                "name": product.name,
                "price": deal.price,
                "brand": deal.brand or product.brand,
                "unit_price_per_100": deal.unit_price_per_100,
                "price_type": deal.price_type,
                "category": product.category,
            })
    return by_chain


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate 30-item grocery basket price-gap report.")
    parser.add_argument("--input-json", default=None, help="Optional JSON file mapping chain -> deals list")
    parser.add_argument("--output-md", default=None, help="Optional output path for Markdown report")
    parser.add_argument("--output-json", default=None, help="Optional output path for JSON report")
    args = parser.parse_args()

    if args.input_json:
        deals_by_chain = json.loads(Path(args.input_json).read_text(encoding="utf-8"))
    else:
        deals_by_chain = load_deals_from_db()

    report = compute_basket_report(deals_by_chain)
    md = format_markdown_report(report)

    if args.output_md:
        Path(args.output_md).write_text(md, encoding="utf-8")
    if args.output_json:
        Path(args.output_json).write_text(json.dumps(report, indent=2), encoding="utf-8")
    if not args.output_md and not args.output_json:
        print(md)


if __name__ == "__main__":
    main()
