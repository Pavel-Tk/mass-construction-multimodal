#!/usr/bin/env python
"""
Generate CLIP and text embeddings for all projects.
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pandas as pd
import logging
from src.utils.storage import StorageManager
from src.processors.embedding_processor import EmbeddingProcessor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def main():
    """Generate embeddings for all projects."""

    # Initialize storage
    storage = StorageManager(base_dir=project_root / "data")

    # Load enriched data
    enriched_path = storage.base_dir / "enriched" / "project_features.parquet"

    if not enriched_path.exists():
        logger.error(f"Enriched data not found at {enriched_path}")
        logger.error("Run enrichment pipeline first: python src/pipeline_enrich.py")
        return

    logger.info(f"Loading enriched data from {enriched_path}")
    df = pd.read_parquet(enriched_path)
    logger.info(f"Loaded {len(df)} projects with {len(df.columns)} features")

    # Initialize embedding processor
    output_dir = storage.base_dir / "enriched" / "embeddings"
    output_dir.mkdir(parents=True, exist_ok=True)

    processor = EmbeddingProcessor(
        image_model="ViT-L/14",
        text_model="all-mpnet-base-v2",
        cache_dir=project_root / "models"
    )

    # Define image columns to embed
    image_columns = [
        "satellite_z13",
        "satellite_z15",
        "satellite_z17",
        "street_view_0",
        "street_view_90",
        "street_view_180",
        "street_view_270",
        "mapillary_image"
    ]

    # Filter to columns that exist
    existing_image_cols = [col for col in image_columns if col in df.columns]
    logger.info(f"Found {len(existing_image_cols)} image columns: {existing_image_cols}")

    # Generate image embeddings
    logger.info("=" * 60)
    logger.info("Generating image embeddings...")
    logger.info("=" * 60)

    image_embeddings = processor.generate_image_embeddings(
        df=df,
        image_columns=existing_image_cols,
        output_dir=output_dir
    )

    # Define text columns to embed
    text_columns = ["description", "project_name"]

    # Add document_text if it exists and has data
    if "document_text" in df.columns:
        doc_text_count = df["document_text"].notna().sum()
        if doc_text_count > 0:
            text_columns.append("document_text")
            logger.info(f"document_text column has {doc_text_count} non-null values")

    existing_text_cols = [col for col in text_columns if col in df.columns]
    logger.info(f"Found {len(existing_text_cols)} text columns: {existing_text_cols}")

    # Generate text embeddings
    logger.info("=" * 60)
    logger.info("Generating text embeddings with sentence-transformers...")
    logger.info("=" * 60)

    text_embeddings = processor.generate_text_embeddings(
        df=df,
        text_columns=existing_text_cols,
        output_dir=output_dir,
        use_sentence_transformers=True
    )

    # Save embedding index
    logger.info("=" * 60)
    logger.info("Saving embedding index...")
    logger.info("=" * 60)

    # Build mapping of embedding type to filename
    embedding_files = {}

    for col in existing_image_cols:
        embedding_files[f"clip_{col}"] = f"clip_{col}.npy"

    for col in existing_text_cols:
        embedding_files[f"text_st_{col}"] = f"text_st_{col}.npy"

    processor.save_embedding_index(
        df=df,
        embedding_files=embedding_files,
        output_dir=output_dir,
        embedding_dim=768
    )

    # Summary
    logger.info("=" * 60)
    logger.info("EMBEDDING GENERATION COMPLETE")
    logger.info("=" * 60)
    logger.info(f"Total projects: {len(df)}")
    logger.info(f"Image embedding types: {len(image_embeddings)}")
    logger.info(f"Text embedding types: {len(text_embeddings)}")
    logger.info(f"Embeddings saved to: {output_dir}")

    # Print coverage statistics
    logger.info("\nImage Coverage:")
    for col in existing_image_cols:
        if f"has_{col}" in df.columns:
            count = df[f"has_{col}"].sum()
            pct = 100 * count / len(df)
            logger.info(f"  {col}: {count}/{len(df)} ({pct:.1f}%)")

    logger.info("\nText Coverage:")
    for col in existing_text_cols:
        count = df[col].notna().sum()
        pct = 100 * count / len(df)
        logger.info(f"  {col}: {count}/{len(df)} ({pct:.1f}%)")

    logger.info(f"\nIndex saved to: {output_dir / 'index.json'}")


if __name__ == "__main__":
    main()
