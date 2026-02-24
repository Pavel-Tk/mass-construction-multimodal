"""Main data collection pipeline."""

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Optional

import yaml
from dotenv import load_dotenv

from .collectors import (
    USASpendingCollector,
    DataBostonCollector,
    BostonBidsScraper,
    MassDOTBidsScraper,
    CambridgeOpenDataCollector,
    SomervilleBidsScraper
)
from .processors import TabularProcessor, TextProcessor, ImageProcessor
from .utils.logging import setup_logging, get_logger
from .utils.storage import StorageManager


def load_config(config_path: str = "config/config.yaml") -> dict:
    """Load configuration from YAML file."""
    with open(config_path, "r") as f:
        config = yaml.safe_load(f)
    return config


def run_phase1_collection(
    storage: StorageManager,
    config: dict,
    limit: Optional[int] = None
) -> dict:
    """
    Run Phase 1 data collection (no account required).

    Collects from:
    - USAspending.gov (Federal contracts)
    - data.boston.gov (Building permits)
    - Boston.gov (Bid listings)
    - MassDOT (Bid results)
    - Cambridge Open Data (Building permits)
    - Somerville (Bid listings)
    """
    logger = get_logger("pipeline")
    logger.info("Starting Phase 1 collection")

    results = {}

    # 1. USAspending.gov
    logger.info("Collecting from USAspending.gov...")
    try:
        usa_collector = USASpendingCollector(storage)
        date_range = config.get("collection", {}).get("date_range", {})
        results["usaspending"] = usa_collector.collect(
            start_date=date_range.get("start"),
            end_date=date_range.get("end"),
            limit=limit
        )
        logger.info(f"USAspending: {results['usaspending'].records_collected} records")
    except Exception as e:
        logger.error(f"USAspending collection failed: {e}")
        results["usaspending"] = {"error": str(e)}

    # 2. data.boston.gov
    logger.info("Collecting from data.boston.gov...")
    try:
        boston_collector = DataBostonCollector(storage)
        results["data_boston"] = boston_collector.collect(limit=limit)
        logger.info(f"data.boston.gov: {results['data_boston'].records_collected} records")
    except Exception as e:
        logger.error(f"data.boston.gov collection failed: {e}")
        results["data_boston"] = {"error": str(e)}

    # 3. Boston.gov bids
    logger.info("Scraping Boston.gov bids...")
    try:
        boston_bids = BostonBidsScraper(storage)
        results["boston_bids"] = boston_bids.collect(limit=limit)
        logger.info(f"Boston.gov bids: {results['boston_bids'].records_collected} records")
    except Exception as e:
        logger.error(f"Boston.gov bid scraping failed: {e}")
        results["boston_bids"] = {"error": str(e)}

    # 4. MassDOT bids
    logger.info("Scraping MassDOT bids...")
    try:
        massdot_bids = MassDOTBidsScraper(storage)
        results["massdot_bids"] = massdot_bids.collect(limit=limit)
        logger.info(f"MassDOT bids: {results['massdot_bids'].records_collected} records")
    except Exception as e:
        logger.error(f"MassDOT bid scraping failed: {e}")
        results["massdot_bids"] = {"error": str(e)}

    # 5. Cambridge Open Data
    logger.info("Collecting from Cambridge Open Data...")
    try:
        cambridge_collector = CambridgeOpenDataCollector(storage)
        results["cambridge_opendata"] = cambridge_collector.collect(limit=limit)
        logger.info(f"Cambridge Open Data: {results['cambridge_opendata'].records_collected} records")
    except Exception as e:
        logger.error(f"Cambridge collection failed: {e}")
        results["cambridge_opendata"] = {"error": str(e)}

    # 6. Somerville Bids
    logger.info("Scraping Somerville bids...")
    try:
        somerville_bids = SomervilleBidsScraper(storage)
        results["somerville_bids"] = somerville_bids.collect(limit=limit)
        logger.info(f"Somerville bids: {results['somerville_bids'].records_collected} records")
    except Exception as e:
        logger.error(f"Somerville bid scraping failed: {e}")
        results["somerville_bids"] = {"error": str(e)}

    return results


def evaluate_data_quality(
    storage: StorageManager,
    collection_results: dict
) -> dict:
    """
    Evaluate collected data quality.

    Checks:
    1. How many projects have ≥2 modalities (tabular, text, images)?
    2. Are descriptions detailed enough?
    3. Can we get bid outcomes?
    """
    logger = get_logger("pipeline")
    logger.info("Evaluating data quality...")

    quality_report = {
        "timestamp": datetime.now().isoformat(),
        "sources": {},
        "modality_analysis": {},
        "recommendations": []
    }

    # Analyze each source
    import pandas as pd
    from pathlib import Path

    all_projects = []

    for source, result in collection_results.items():
        if isinstance(result, dict) and "error" in result:
            quality_report["sources"][source] = {"error": result["error"]}
            continue

        # Load collected data - use glob to find the file
        try:
            tabular_dir = Path(storage.raw_dir) / "tabular"
            matching_files = list(tabular_dir.glob(f"{source}_*.parquet"))

            if not matching_files:
                logger.warning(f"No parquet files found for {source}")
                quality_report["sources"][source] = {"error": "No data file found"}
                continue

            # Use the most recent file
            parquet_file = sorted(matching_files)[-1]
            df = pd.read_parquet(parquet_file)

            quality_report["sources"][source] = {
                "record_count": len(df),
                "columns": list(df.columns),
                "has_amounts": "award_amount" in df.columns or "permit_value" in df.columns,
                "has_bidders": "winning_bidder" in df.columns or "contractor" in df.columns,
                "has_dates": any("date" in c.lower() for c in df.columns),
            }

            # Add to combined dataset
            all_projects.append(df)

        except Exception as e:
            logger.warning(f"Could not load data for {source}: {e}")
            quality_report["sources"][source] = {"error": str(e)}

    # Combined analysis
    if all_projects:
        combined = pd.concat(all_projects, ignore_index=True)

        # Create unified target for regression
        combined["target_amount"] = combined.get("award_amount", pd.Series([None])).fillna(
            combined.get("permit_value", pd.Series([None]))
        )

        # Count projects with valid target (for regression)
        has_valid_target = combined["target_amount"].notna() & (combined["target_amount"] > 0)
        projects_with_target = has_valid_target.sum()

        # Count projects with text (feature)
        if "description" in combined.columns:
            with_text = (combined["description"].str.len() > 50).sum()
        else:
            with_text = 0

        quality_report["modality_analysis"] = {
            "total_projects": len(combined),
            "projects_with_target_amount": int(projects_with_target),
            "projects_with_text_features": int(with_text),
            "target_amount_stats": {
                "min": float(combined.loc[has_valid_target, "target_amount"].min()) if projects_with_target > 0 else None,
                "max": float(combined.loc[has_valid_target, "target_amount"].max()) if projects_with_target > 0 else None,
                "mean": float(combined.loc[has_valid_target, "target_amount"].mean()) if projects_with_target > 0 else None,
                "median": float(combined.loc[has_valid_target, "target_amount"].median()) if projects_with_target > 0 else None,
            }
        }

        # Recommendations for regression task
        if projects_with_target >= 100:
            quality_report["recommendations"].append(
                f"Sufficient projects ({projects_with_target}) for regression model training"
            )
        elif projects_with_target >= 50:
            quality_report["recommendations"].append(
                f"Minimum threshold met ({projects_with_target} projects) - collect more for better model"
            )
        else:
            quality_report["recommendations"].append(
                f"Insufficient projects ({projects_with_target}) - need at least 50 with dollar amounts"
            )

        # Check for image/drawing features
        quality_report["recommendations"].append(
            "For multimodal features: download PDF documents to extract drawings"
        )

    # Save quality report
    report_path = storage.metadata_dir / "quality_report.json"
    with open(report_path, "w") as f:
        json.dump(quality_report, f, indent=2, default=str)

    logger.info(f"Quality report saved to {report_path}")
    return quality_report


def main():
    """Main entry point for data collection."""
    parser = argparse.ArgumentParser(description="Massachusetts Bid Data Collection")
    parser.add_argument(
        "--phase",
        type=int,
        default=1,
        choices=[1, 2],
        help="Collection phase to run (1: no account, 2: account required)"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum records to collect per source"
    )
    parser.add_argument(
        "--config",
        type=str,
        default="config/config.yaml",
        help="Path to configuration file"
    )
    parser.add_argument(
        "--evaluate",
        action="store_true",
        help="Evaluate data quality after collection"
    )

    args = parser.parse_args()

    # Load environment variables
    load_dotenv()

    # Load configuration
    config = load_config(args.config)

    # Setup logging
    log_config = config.get("logging", {})
    setup_logging(
        level=log_config.get("level", "INFO"),
        log_file=log_config.get("file")
    )

    logger = get_logger("main")
    logger.info("Starting Massachusetts Bid Data Collection")

    # Initialize storage
    storage_dir = config.get("storage", {}).get("raw_data_dir", "data")
    storage = StorageManager(storage_dir.replace("/raw", ""))

    # Run collection
    if args.phase == 1:
        results = run_phase1_collection(storage, config, args.limit)
    else:
        logger.error("Phase 2 not yet implemented - requires account creation")
        return

    # Evaluate quality if requested
    if args.evaluate:
        quality = evaluate_data_quality(storage, results)
        print("\n=== Data Quality Report ===")
        print(json.dumps(quality, indent=2))

    logger.info("Collection complete!")


if __name__ == "__main__":
    main()
