"""
Embedding Service - Generate embeddings for skill routing similarity search.

Uses fastembed (ONNX-native, torch-free) for fast CPU inference.
Model: sentence-transformers/all-MiniLM-L6-v2 (384 dimensions, ~5ms per query after warmup)

Responsibilities:
- Load and cache the embedding model (lazy init on first use)
- Generate query embeddings for pgvector similarity search
- Thread-safe singleton pattern for production use
"""
from observability import get_logger
import os
import threading
from typing import List
import numpy as np

from agent_core.core.errors import ErrorCode, error_log_fields

logger = get_logger(__name__)

# Model is configurable via env, but the pgvector column is fixed at
# vector(384). Changing EMBEDDING_DIM to a non-384 value REQUIRES a follow-up
# migration to re-type the `embedding` columns and rebuild the HNSW indexes —
# do not change the dim without one.
_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2")
_EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "384"))


class EmbeddingService:
    """
    Singleton embedding service for skill routing.
    
    Uses all-MiniLM-L6-v2 with ONNX backend for fast CPU inference.
    The model is loaded lazily on first use and cached for subsequent calls.
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        """Thread-safe singleton pattern."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        """Initialize embedding service (only runs once due to singleton)."""
        if self._initialized:
            return
        
        self._model = None
        self._load_error = None  # cached failure — avoids repeated retries
        self._model_lock = threading.Lock()
        self._model_name = _MODEL_NAME
        self._embedding_dim = _EMBEDDING_DIM
        self._initialized = True
        logger.info(f"EmbeddingService initialized (model will load on first use)")
    
    def _load_model(self):
        """Lazy-load the embedding model with ONNX backend via fastembed."""
        with self._model_lock:
            if self._model is not None:
                return self._model
            # Return cached failure immediately — avoids repeated GCS download attempts
            if self._load_error is not None:
                raise self._load_error
            
            try:
                from fastembed import TextEmbedding
                
                logger.info(f"Loading embedding model: {self._model_name}")
                self._model = TextEmbedding(model_name=self._model_name)
                logger.info(f"Loaded {self._model_name} via fastembed (ONNX/CPU)")
                return self._model
                
            except ImportError as e:
                err = RuntimeError(
                    "fastembed not installed. "
                    "Run: uv pip install fastembed"
                )
                self._load_error = err
                logger.exception("Failed to import fastembed", **error_log_fields(e, default_code=ErrorCode.EMBEDDING_FAILED))
                raise err from e
            except Exception as e:
                err = RuntimeError(
                    f"Could not load model {self._model_name} from any source."
                )
                self._load_error = err
                logger.exception(
                    "Failed to load embedding model. Model may not be cached — "
                    "download it with: uv run python -c \"from fastembed import "
                    "TextEmbedding; TextEmbedding('<model_name>')\"",
                    model_name=self._model_name,
                    **error_log_fields(e, default_code=ErrorCode.EMBEDDING_FAILED),
                )
                raise err from e
    
    @property
    def model(self):
        """Get the embedding model (loads on first access)."""
        if self._model is None:
            self._model = self._load_model()
        return self._model
    
    @property
    def embedding_dim(self) -> int:
        """Return embedding dimension (384 for all-MiniLM-L6-v2)."""
        return self._embedding_dim
    
    def encode(self, text: str) -> List[float]:
        """
        Encode a single text to embedding vector.
        
        Args:
            text: Query text to encode
            
        Returns:
            List of floats (384 dimensions)
        """
        embeddings = list(self.model.embed([text]))
        return embeddings[0].tolist()
    
    def encode_batch(self, texts: List[str]) -> np.ndarray:
        """
        Encode multiple texts to embeddings.
        
        Args:
            texts: List of texts to encode
            
        Returns:
            Numpy array of shape (len(texts), 384)
        """
        return np.array(list(self.model.embed(texts)))
    
    def to_pgvector_literal(self, embedding: List[float]) -> str:
        """
        Convert embedding to pgvector literal format.
        
        Args:
            embedding: List of floats
            
        Returns:
            String like '[0.123, 0.456, ...]' for SQL
        """
        return "[" + ", ".join(f"{x:.10f}" for x in embedding) + "]"


# ── Module-level convenience functions ──────────────────────────────────────

def get_embedding_service() -> EmbeddingService:
    """Get the singleton EmbeddingService instance."""
    return EmbeddingService()


def encode_query(text: str) -> List[float]:
    """
    Convenience function to encode a query text.
    
    Args:
        text: Query text to encode
        
    Returns:
        List of floats (384 dimensions)
    """
    return get_embedding_service().encode(text)
