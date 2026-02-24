"""Data enrichment pipeline orchestration."""

import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd
import yaml
from dotenv import load_dotenv

from .enrichers.streetview_enricher import StreetViewEnricher
from .enrichers.geocode_enricher import GeocodeEnricher
from .enrichers.massgis_enricher import MassGISEnricher
from .enrichers.fema_enricher import FEMAEnricher
from .enrichers.satellite_enricher import SatelliteEnricher
from .enrichers.mapillary_enricher import MapillaryEnricher
from .extractors.pdf_extractor import PDFExtractor
from .extractors.drawing_extractor import DrawingExtractor
from .processors.tabular import TabularProcessor
from .utils.logging import setup_logging, get_logger
from .utils.storage import StorageManager


def load_config(config_path: str = "config/config.yaml") -> dict:
    """Load configuration from YAML file."""
    with open(config_path, "r") as f:
        config = yaml.safe_load(f)
    return config


def load_projects_data(storage: StorageManager) -> pd.DataFrame:
    """
    Load and merge all collected project data.

    Returns:
        DataFrame with all projects from raw data sources
    """
    logger = get_logger("pipeline_enrich")
    logger.info("Loading project data...")

    tabular_dir = Path(storage.raw_dir) / "tabular"
    all_dfs = []

    # Find all parquet files
    parquet_files = list(tabular_dir.glob("*.parquet"))

    if not parquet_files:
        logger.error("No parquet files found in raw/tabular directory")
        return pd.DataFrame()

    for file_path in parquet_files:
        try:
            df = pd.read_parquet(file_path)
            logger.info(f"Loaded {len(df)} records from {file_path.name}")
            all_dfs.append(df)
        except Exception as e:
            logger.warning(f"Failed to load {file_path.name}: {e}")

    if not all_dfs:
        logger.error("No data could be loaded")
        return pd.DataFrame()

    # Concatenate all dataframes
    combined = pd.concat(all_dfs, ignore_index=True)
    logger.info(f"Loaded {len(combined)} total records from {len(all_dfs)} sources")

    return combined


def clean_and_validate_data(
    df: pd.DataFrame,
    processor: TabularProcessor,
    storage: StorageManager
) -> pd.DataFrame:
    """
    Clean and validate project data.

    Steps:
    1. Add data_validity field
    2. Filter to valid projects
    3. Save clean dataset

    Args:
        df: Raw projects DataFrame
        processor: TabularProcessor instance
        storage: StorageManager instance

    Returns:
        Clean DataFrame with valid projects only
    """
    logger = get_logger("pipeline_enrich")
    logger.info("Cleaning and validating data...")

    # Engineer features (creates target_amount)
    df = processor.engineer_features(df)

    # Validate projects
    df = processor.validate_project(df)

    # Save full dataset with validity flags
    output_path = Path(storage.processed_dir) / "projects_validated.parquet"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output_path, index=False)
    logger.info(f"Saved validated dataset to {output_path}")

    # Filter to valid projects only
    clean_df = processor.filter_for_prediction(df)

    # Save clean dataset
    clean_path = Path(storage.processed_dir) / "projects_clean.parquet"
    clean_df.to_parquet(clean_path, index=False)
    logger.info(f"Saved clean dataset ({len(clean_df)} projects) to {clean_path}")

    return clean_df


def run_enrichment_pipeline(
    df: pd.DataFrame,
    storage: StorageManager,
    config: dict,
    enable_streetview: bool = True,
    enable_mapillary: bool = False,
    enable_massgis: bool = True,
    enable_fema: bool = True,
    enable_aerial: bool = True,
    enable_documents: bool = True
) -> pd.DataFrame:
    """
    Run enrichment pipeline on clean project data.

    Args:
        df: Clean projects DataFrame
        storage: StorageManager instance
        config: Configuration dictionary
        enable_streetview: Enable Google Street View enrichment
        enable_mapillary: Enable Mapillary street-level imagery (free alternative)
        enable_massgis: Enable MassGIS enrichment
        enable_fema: Enable FEMA flood enrichment
        enable_aerial: Enable aerial imagery enrichment
        enable_documents: Enable document extraction from PDFs

    Returns:
        Enriched DataFrame
    """
    logger = get_logger("pipeline_enrich")
    enriched = df.copy()

    # Geocoding / Street View enrichment
    # Read API key from environment (config has ${GOOGLE_API_KEY} placeholder)
    api_key = os.getenv("GOOGLE_API_KEY", "")
    mapillary_token = os.getenv("MAPILLARY_ACCESS_TOKEN", "")

    if enable_streetview:
        logger.info("Running Street View enrichment (includes geocoding)...")
        if api_key:
            streetview = StreetViewEnricher(storage, api_key=api_key)
            enriched = streetview.enrich(enriched)
        else:
            logger.warning("Google API key not found - skipping Street View enrichment")
    else:
        # If Street View is skipped but we have an API key, use standalone geocoding
        if api_key:
            logger.info("Running geocoding (Street View skipped, but geocoding addresses)...")
            geocoder = GeocodeEnricher(storage, api_key=api_key)
            enriched = geocoder.enrich(enriched)
        else:
            logger.warning("Google API key not found - skipping geocoding")

    # Mapillary street-level imagery (free alternative to Google Street View)
    if enable_mapillary:
        logger.info("Running Mapillary street imagery enrichment...")
        if mapillary_token:
            mapillary = MapillaryEnricher(storage, access_token=mapillary_token)
            enriched = mapillary.enrich(enriched)
        else:
            logger.warning("Mapillary access token not found - skipping Mapillary enrichment")
            logger.warning("Get free token at: https://www.mapillary.com/developer")

    # MassGIS enrichment
    if enable_massgis:
        logger.info("Running MassGIS enrichment...")
        massgis = MassGISEnricher(storage)
        enriched = massgis.enrich(enriched)

    # FEMA flood zone enrichment
    if enable_fema:
        logger.info("Running FEMA flood zone enrichment...")
        fema = FEMAEnricher(storage)
        enriched = fema.enrich(enriched)

    # Satellite imagery enrichment
    if enable_aerial:
        logger.info("Running satellite imagery enrichment...")
        satellite = SatelliteEnricher(storage, api_key=api_key)
        enriched = satellite.enrich(enriched)

    # Document extraction (PDFs)
    if enable_documents:
        logger.info("Running document extraction...")
        try:
            # Initialize document columns
            enriched["document_text"] = ""
            enriched["document_page_count"] = 0
            enriched["drawing_images"] = ""
            enriched["has_documents"] = False
            enriched["document_ids"] = ""

            pdf_extractor = PDFExtractor(storage)
            drawing_extractor = DrawingExtractor(storage)

            # Extract from downloaded PDFs
            for idx, row in enriched.iterrows():
                project_id = row.get("project_id")
                source = row.get("source", "unknown")

                # Check if documents exist for this project
                doc_dir = Path(storage.base_dir) / "raw" / "documents" / source / project_id

                if not doc_dir.exists():
                    continue

                # Find all PDFs in the project directory
                pdf_files = list(doc_dir.glob("*.pdf"))

                if not pdf_files:
                    continue

                # Extract text and images from all PDFs
                all_text = []
                total_pages = 0
                all_drawings = []
                doc_ids = []

                for pdf_path in pdf_files:
                    try:
                        # Extract text
                        extracted = pdf_extractor.extract(
                            pdf_path=pdf_path,
                            project_id=project_id,
                            document_type="specification"
                        )

                        if extracted.text_content:
                            all_text.append(extracted.text_content)
                            total_pages += extracted.page_count

                        # Extract drawings
                        drawings = drawing_extractor.extract_from_pdf(
                            pdf_path=pdf_path,
                            project_id=project_id,
                            document_id=extracted.document_id
                        )

                        if drawings:
                            all_drawings.extend([d.file_path for d in drawings])

                        doc_ids.append(extracted.document_id)

                    except Exception as e:
                        logger.warning(f"Failed to extract from {pdf_path}: {e}")
                        continue

                # Store results in DataFrame
                if all_text:
                    enriched.at[idx, "document_text"] = "\n\n".join(all_text)
                    enriched.at[idx, "document_page_count"] = total_pages
                    enriched.at[idx, "has_documents"] = True
                    enriched.at[idx, "document_ids"] = "|".join(doc_ids)

                if all_drawings:
                    enriched.at[idx, "drawing_images"] = "|".join(all_drawings)

            projects_with_docs = enriched["has_documents"].sum()
            logger.info(f"Extracted documents for {projects_with_docs}/{len(enriched)} projects")

        except ImportError as e:
            logger.warning(f"Document extractors not available: {e}")
            logger.warning("Install pymupdf: pip install pymupdf")
        except Exception as e:
            logger.error(f"Document extraction failed: {e}")

    return enriched


def generate_enrichment_report(df: pd.DataFrame, storage: StorageManager) -> dict:
    """
    Generate enrichment coverage report.

    Args:
        df: Enriched DataFrame
        storage: StorageManager instance

    Returns:
        Dictionary with enrichment statistics
    """
    logger = get_logger("pipeline_enrich")

    report = {
        "timestamp": datetime.now().isoformat(),
        "total_projects": len(df),
        "data_validity": {},
        "enrichment_coverage": {},
        "feature_statistics": {}
    }

    # Data validity breakdown
    if "data_validity" in df.columns:
        report["data_validity"] = df["data_validity"].value_counts().to_dict()

    # Enrichment coverage
    enrichment_fields = {
        "has_street_view": "Street View images",
        "has_aerial": "Aerial imagery",
        "flood_zone": "FEMA flood zones",
        "zoning_code": "MassGIS zoning",
        "transit_distance_m": "Transit proximity"
    }

    for field, description in enrichment_fields.items():
        if field in df.columns:
            if field.startswith("has_"):
                coverage = df[field].sum() if df[field].dtype == bool else (df[field] == True).sum()
            else:
                coverage = df[field].notna().sum()

            report["enrichment_coverage"][description] = {
                "count": int(coverage),
                "percentage": round(coverage / len(df) * 100, 1)
            }

    # Feature statistics
    if "target_amount" in df.columns:
        valid_amounts = df["target_amount"].dropna()
        report["feature_statistics"]["target_amount"] = {
            "min": float(valid_amounts.min()) if len(valid_amounts) > 0 else None,
            "max": float(valid_amounts.max()) if len(valid_amounts) > 0 else None,
            "mean": float(valid_amounts.mean()) if len(valid_amounts) > 0 else None,
            "median": float(valid_amounts.median()) if len(valid_amounts) > 0 else None,
        }

    if "geocode_confidence" in df.columns:
        confidences = df["geocode_confidence"].dropna()
        report["feature_statistics"]["geocode_confidence"] = {
            "mean": float(confidences.mean()) if len(confidences) > 0 else None,
            "median": float(confidences.median()) if len(confidences) > 0 else None,
        }

    # Save report
    metadata_dir = Path(storage.base_dir) / "enriched" / "metadata"
    metadata_dir.mkdir(parents=True, exist_ok=True)
    report_path = metadata_dir / "enrichment_report.json"

    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    logger.info(f"Saved enrichment report to {report_path}")
    return report


def main():
    """Main entry point for enrichment pipeline."""
    parser = argparse.ArgumentParser(description="Massachusetts Project Data Enrichment")
    parser.add_argument(
        "--config",
        type=str,
        default="config/config.yaml",
        help="Path to configuration file"
    )
    parser.add_argument(
        "--skip-streetview",
        action="store_true",
        help="Skip Google Street View enrichment"
    )
    parser.add_argument(
        "--use-mapillary",
        action="store_true",
        help="Use Mapillary for street-level imagery (free alternative)"
    )
    parser.add_argument(
        "--skip-massgis",
        action="store_true",
        help="Skip MassGIS enrichment"
    )
    parser.add_argument(
        "--skip-fema",
        action="store_true",
        help="Skip FEMA flood enrichment"
    )
    parser.add_argument(
        "--skip-aerial",
        action="store_true",
        help="Skip aerial imagery enrichment"
    )
    parser.add_argument(
        "--clean-only",
        action="store_true",
        help="Only clean data, skip enrichment"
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
    logger.info("Starting Massachusetts Project Data Enrichment Pipeline")

    # Initialize storage
    storage_dir = config.get("storage", {}).get("raw_data_dir", "data/raw")
    storage = StorageManager(storage_dir.replace("/raw", ""))

    # Initialize processor
    processor = TabularProcessor(storage)

    # Step 1: Load data
    df = load_projects_data(storage)

    if df.empty:
        logger.error("No data loaded - exiting")
        return

    # Step 2: Clean and validate
    clean_df = clean_and_validate_data(df, processor, storage)

    if args.clean_only:
        logger.info("Clean-only mode - skipping enrichment")
        return

    # Step 3: Run enrichment
    enriched_df = run_enrichment_pipeline(
        clean_df,
        storage,
        config,
        enable_streetview=not args.skip_streetview,
        enable_mapillary=args.use_mapillary,
        enable_massgis=not args.skip_massgis,
        enable_fema=not args.skip_fema,
        enable_aerial=not args.skip_aerial
    )

    # Step 4: Save enriched dataset
    output_path = Path(storage.base_dir) / "enriched" / "project_features.parquet"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    enriched_df.to_parquet(output_path, index=False)
    logger.info(f"Saved enriched dataset to {output_path}")

    # Step 5: Generate report
    report = generate_enrichment_report(enriched_df, storage)

    print("\n=== Enrichment Report ===")
    print(json.dumps(report, indent=2))

    logger.info("Enrichment pipeline complete!")


if __name__ == "__main__":
    main()
