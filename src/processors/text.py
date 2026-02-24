"""Text processing and feature extraction."""

import re
from pathlib import Path
from typing import Optional

import pandas as pd

from ..utils.logging import get_logger
from ..utils.storage import StorageManager


class TextProcessor:
    """Process and extract features from text data."""

    # Common entities to extract from construction documents
    MATERIAL_PATTERNS = [
        r"\b(?:concrete|steel|wood|timber|asphalt|brick|masonry|glass|aluminum)\b",
        r"\b(?:copper|pvc|hdpe|rebar|aggregate|gravel|sand)\b",
    ]

    REQUIREMENT_KEYWORDS = [
        "shall", "must", "required", "mandatory", "minimum", "maximum",
        "conform", "comply", "meet", "satisfy"
    ]

    def __init__(self, storage: StorageManager):
        self.storage = storage
        self.logger = get_logger("processors.text")

    def clean_text(self, text: str) -> str:
        """
        Clean and normalize text content.

        Args:
            text: Raw text string

        Returns:
            Cleaned text
        """
        if not text:
            return ""

        # Normalize whitespace
        text = re.sub(r"\s+", " ", text)

        # Remove control characters
        text = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", text)

        # Normalize quotes and dashes
        text = text.replace('"', '"').replace('"', '"')
        text = text.replace("'", "'").replace("'", "'")
        text = text.replace("–", "-").replace("—", "-")

        # Remove excessive punctuation
        text = re.sub(r"\.{3,}", "...", text)

        return text.strip()

    def extract_entities(self, text: str) -> dict:
        """
        Extract entities from text.

        Args:
            text: Text to analyze

        Returns:
            Dictionary of extracted entities
        """
        if not text:
            return {}

        text_lower = text.lower()

        entities = {
            "materials": self._extract_materials(text_lower),
            "requirements": self._extract_requirements(text_lower),
            "measurements": self._extract_measurements(text),
            "dates": self._extract_dates(text),
            "monetary_values": self._extract_monetary(text),
            "organizations": self._extract_organizations(text),
        }

        return entities

    def _extract_materials(self, text: str) -> list[str]:
        """Extract construction materials mentioned in text."""
        materials = set()

        for pattern in self.MATERIAL_PATTERNS:
            matches = re.findall(pattern, text, re.IGNORECASE)
            materials.update(m.lower() for m in matches)

        return list(materials)

    def _extract_requirements(self, text: str) -> list[str]:
        """Extract requirement sentences."""
        requirements = []

        # Split into sentences
        sentences = re.split(r"[.!?]+", text)

        for sentence in sentences:
            if any(kw in sentence.lower() for kw in self.REQUIREMENT_KEYWORDS):
                requirements.append(sentence.strip())

        return requirements

    def _extract_measurements(self, text: str) -> list[str]:
        """Extract measurements with units."""
        patterns = [
            r"\d+(?:\.\d+)?\s*(?:sq\s*ft|sf|square\s*feet|ft²)",
            r"\d+(?:\.\d+)?\s*(?:linear\s*ft|lf|lin\s*ft)",
            r"\d+(?:\.\d+)?\s*(?:cubic\s*yd|cy|cubic\s*yards)",
            r"\d+(?:\.\d+)?\s*(?:tons?|lb|pounds?)",
            r"\d+(?:\.\d+)?\s*(?:inches?|in|\")",
            r"\d+(?:\.\d+)?\s*(?:feet|ft|')",
            r"\d+(?:\.\d+)?\s*(?:yards?|yd)",
            r"\d+(?:,\d{3})*(?:\.\d+)?\s*(?:gallons?|gal)",
        ]

        measurements = set()
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            measurements.update(m.strip() for m in matches)

        return list(measurements)

    def _extract_dates(self, text: str) -> list[str]:
        """Extract date references."""
        patterns = [
            r"\d{1,2}/\d{1,2}/\d{2,4}",
            r"\d{4}-\d{2}-\d{2}",
            r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}",
            r"\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December),?\s+\d{4}",
        ]

        dates = set()
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            dates.update(m.strip() for m in matches)

        return list(dates)

    def _extract_monetary(self, text: str) -> list[str]:
        """Extract monetary values."""
        patterns = [
            r"\$\d{1,3}(?:,\d{3})*(?:\.\d{2})?",
            r"\d{1,3}(?:,\d{3})*(?:\.\d{2})?\s*(?:dollars?|USD)",
        ]

        values = set()
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            values.update(m.strip() for m in matches)

        return list(values)

    def _extract_organizations(self, text: str) -> list[str]:
        """Extract organization names."""
        # Look for capitalized multi-word phrases
        pattern = r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+(?:\s+(?:Inc|LLC|Corp|Company|Co|Ltd|PC|Associates|Group))?\b"

        orgs = set()
        matches = re.findall(pattern, text)
        orgs.update(m.strip() for m in matches)

        return list(orgs)

    def compute_text_features(self, text: str) -> dict:
        """
        Compute statistical features from text.

        Args:
            text: Text to analyze

        Returns:
            Dictionary of features
        """
        if not text:
            return {
                "char_count": 0,
                "word_count": 0,
                "sentence_count": 0,
                "avg_word_length": 0,
                "avg_sentence_length": 0,
            }

        # Basic counts
        char_count = len(text)
        words = text.split()
        word_count = len(words)
        sentences = re.split(r"[.!?]+", text)
        sentence_count = len([s for s in sentences if s.strip()])

        return {
            "char_count": char_count,
            "word_count": word_count,
            "sentence_count": sentence_count,
            "avg_word_length": sum(len(w) for w in words) / max(word_count, 1),
            "avg_sentence_length": word_count / max(sentence_count, 1),
        }

    def process_project_texts(
        self,
        projects_df: pd.DataFrame,
        text_column: str = "description"
    ) -> pd.DataFrame:
        """
        Process text for all projects.

        Args:
            projects_df: DataFrame with project data
            text_column: Column containing text to process

        Returns:
            DataFrame with text features and entities
        """
        self.logger.info(f"Processing text for {len(projects_df)} projects")

        results = []

        for idx, row in projects_df.iterrows():
            text = row.get(text_column, "")

            # Clean text
            cleaned = self.clean_text(text)

            # Extract features
            features = self.compute_text_features(cleaned)

            # Extract entities
            entities = self.extract_entities(cleaned)

            result = {
                "project_id": row.get("project_id"),
                "cleaned_text": cleaned,
                **features,
                "materials": ",".join(entities.get("materials", [])),
                "requirement_count": len(entities.get("requirements", [])),
                "measurement_count": len(entities.get("measurements", [])),
                "date_count": len(entities.get("dates", [])),
                "monetary_count": len(entities.get("monetary_values", [])),
                "organization_count": len(entities.get("organizations", [])),
            }

            results.append(result)

        return pd.DataFrame(results)
