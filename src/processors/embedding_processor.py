"""
Embedding processor for generating CLIP image embeddings and text embeddings.
"""

import numpy as np
import pandas as pd
from pathlib import Path
from typing import List, Optional, Dict
import logging

logger = logging.getLogger(__name__)


class EmbeddingProcessor:
    """Generate embeddings for images and text using CLIP and sentence transformers."""

    def __init__(
        self,
        image_model: str = "ViT-L/14",
        text_model: str = "sentence-transformers/all-mpnet-base-v2",
        cache_dir: Optional[Path] = None
    ):
        """
        Initialize embedding processor.

        Args:
            image_model: CLIP model variant for image embeddings
            text_model: Sentence transformer model for text embeddings
            cache_dir: Directory to cache model weights
        """
        self.image_model_name = image_model
        self.text_model_name = text_model
        self.cache_dir = cache_dir

        # Lazy load models
        self._clip_model = None
        self._clip_preprocess = None
        self._clip_tokenizer = None
        self._text_model = None

    def _load_clip_model(self):
        """Lazy load CLIP model."""
        if self._clip_model is None:
            try:
                import open_clip
                logger.info(f"Loading CLIP model: {self.image_model_name}")

                self._clip_model, _, self._clip_preprocess = open_clip.create_model_and_transforms(
                    self.image_model_name,
                    pretrained='laion2b_s32b_b82k',
                    cache_dir=self.cache_dir
                )
                self._clip_tokenizer = open_clip.get_tokenizer(self.image_model_name)

                # Set to eval mode
                self._clip_model.eval()

                logger.info("CLIP model loaded successfully")
            except ImportError:
                raise ImportError(
                    "open_clip_torch not installed. Install with: pip install open-clip-torch"
                )

    def _load_text_model(self):
        """Lazy load text model."""
        if self._text_model is None:
            try:
                from sentence_transformers import SentenceTransformer
                logger.info(f"Loading text model: {self.text_model_name}")

                self._text_model = SentenceTransformer(
                    self.text_model_name,
                    cache_folder=self.cache_dir
                )

                logger.info("Text model loaded successfully")
            except ImportError:
                raise ImportError(
                    "sentence-transformers not installed. Install with: pip install sentence-transformers"
                )

    def embed_image(self, image_path: Path) -> np.ndarray:
        """
        Generate CLIP embedding for image.

        Args:
            image_path: Path to image file

        Returns:
            768-dimensional embedding vector
        """
        self._load_clip_model()

        try:
            from PIL import Image
            import torch

            # Load and preprocess image
            img = Image.open(image_path).convert('RGB')
            img_tensor = self._clip_preprocess(img).unsqueeze(0)

            # Generate embedding
            with torch.no_grad():
                embedding = self._clip_model.encode_image(img_tensor)

            # Convert to numpy
            return embedding.numpy().flatten()

        except Exception as e:
            logger.error(f"Failed to embed image {image_path}: {e}")
            # Return zero vector on failure
            return np.zeros(768, dtype=np.float32)

    def embed_text(self, text: str) -> np.ndarray:
        """
        Generate CLIP text embedding.

        Args:
            text: Text string to embed

        Returns:
            768-dimensional embedding vector
        """
        self._load_clip_model()

        try:
            import torch

            # Tokenize text
            tokens = self._clip_tokenizer([text])

            # Generate embedding
            with torch.no_grad():
                embedding = self._clip_model.encode_text(tokens)

            # Convert to numpy
            return embedding.numpy().flatten()

        except Exception as e:
            logger.error(f"Failed to embed text: {e}")
            # Return zero vector on failure
            return np.zeros(768, dtype=np.float32)

    def embed_text_advanced(self, text: str) -> np.ndarray:
        """
        Generate text embedding using sentence-transformers (better for long text).

        Args:
            text: Text string to embed

        Returns:
            768-dimensional embedding vector
        """
        self._load_text_model()

        try:
            embedding = self._text_model.encode(text, convert_to_numpy=True)
            return embedding
        except Exception as e:
            logger.error(f"Failed to embed text with sentence-transformers: {e}")
            # Return zero vector on failure
            return np.zeros(768, dtype=np.float32)

    def generate_image_embeddings(
        self,
        df: pd.DataFrame,
        image_columns: List[str],
        output_dir: Path
    ) -> Dict[str, np.ndarray]:
        """
        Generate embeddings for all image columns in dataframe.

        Args:
            df: DataFrame with image path columns
            image_columns: List of column names containing image paths
            output_dir: Directory to save .npy files

        Returns:
            Dictionary mapping column names to embedding arrays
        """
        output_dir.mkdir(parents=True, exist_ok=True)

        embeddings = {}

        for col in image_columns:
            logger.info(f"Generating embeddings for column: {col}")

            col_embeddings = []

            for idx, row in df.iterrows():
                img_path = row.get(col, "")

                if img_path and pd.notna(img_path) and Path(img_path).exists():
                    emb = self.embed_image(Path(img_path))
                else:
                    # Use zero vector for missing images
                    emb = np.zeros(768, dtype=np.float32)

                col_embeddings.append(emb)

            # Stack into array
            emb_array = np.array(col_embeddings, dtype=np.float32)

            # Save to file
            output_file = output_dir / f"clip_{col}.npy"
            np.save(output_file, emb_array)

            embeddings[col] = emb_array
            logger.info(f"Saved {len(emb_array)} embeddings to {output_file}")

        return embeddings

    def generate_text_embeddings(
        self,
        df: pd.DataFrame,
        text_columns: List[str],
        output_dir: Path,
        use_sentence_transformers: bool = True
    ) -> Dict[str, np.ndarray]:
        """
        Generate embeddings for all text columns in dataframe.

        Args:
            df: DataFrame with text columns
            text_columns: List of column names containing text
            output_dir: Directory to save .npy files
            use_sentence_transformers: Use sentence-transformers (True) or CLIP (False)

        Returns:
            Dictionary mapping column names to embedding arrays
        """
        output_dir.mkdir(parents=True, exist_ok=True)

        embeddings = {}

        for col in text_columns:
            logger.info(f"Generating text embeddings for column: {col}")

            col_embeddings = []

            for idx, row in df.iterrows():
                text = row.get(col, "")

                if text and pd.notna(text) and str(text).strip():
                    if use_sentence_transformers:
                        emb = self.embed_text_advanced(str(text))
                    else:
                        emb = self.embed_text(str(text))
                else:
                    # Use zero vector for missing text
                    emb = np.zeros(768, dtype=np.float32)

                col_embeddings.append(emb)

            # Stack into array
            emb_array = np.array(col_embeddings, dtype=np.float32)

            # Save to file
            prefix = "text_st" if use_sentence_transformers else "text_clip"
            output_file = output_dir / f"{prefix}_{col}.npy"
            np.save(output_file, emb_array)

            embeddings[col] = emb_array
            logger.info(f"Saved {len(emb_array)} embeddings to {output_file}")

        return embeddings

    def save_embedding_index(
        self,
        df: pd.DataFrame,
        embedding_files: Dict[str, str],
        output_dir: Path,
        embedding_dim: int = 768
    ):
        """
        Save index mapping project IDs to embedding files.

        Args:
            df: DataFrame with project_id column
            embedding_files: Dictionary mapping embedding type to filename
            output_dir: Directory to save index.json
            embedding_dim: Dimension of embeddings
        """
        import json

        index = {
            "project_ids": df["project_id"].tolist(),
            "num_projects": len(df),
            "embedding_files": embedding_files,
            "embedding_dim": embedding_dim,
            "model_info": {
                "image_model": self.image_model_name,
                "text_model": self.text_model_name
            }
        }

        output_file = output_dir / "index.json"
        with open(output_file, 'w') as f:
            json.dump(index, f, indent=2)

        logger.info(f"Saved embedding index to {output_file}")

    def load_embedding_index(self, index_file: Path) -> dict:
        """
        Load embedding index from file.

        Args:
            index_file: Path to index.json

        Returns:
            Dictionary with index metadata
        """
        import json

        with open(index_file, 'r') as f:
            index = json.load(f)

        return index
