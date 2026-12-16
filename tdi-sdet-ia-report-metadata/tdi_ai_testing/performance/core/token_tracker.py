"""
Token Usage Tracking for Performance Tests.

Tracks token consumption and cost estimates during performance testing.
Helps identify expensive queries and optimize token usage.

Usage
-----
    from tdi_ai_testing.performance.core.token_tracker import TokenTracker, TokenMetrics

    tracker = TokenTracker()

    # Track a request
    metrics = TokenMetrics(
        prompt_tokens=150,
        completion_tokens=300,
        total_tokens=450,
    )
    tracker.add_request(query="How does MFA work?", metrics=metrics)

    # Get summary
    summary = tracker.get_summary()
    print(f"Total cost estimate: ${summary['total_cost_usd']:.4f}")
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


# Pricing per 1M tokens (as of April 2024 - update as needed)
# These are example prices - adjust based on actual model pricing
TOKEN_PRICING = {
    "gpt-4": {"prompt": 30.00, "completion": 60.00},  # Per 1M tokens
    "gpt-4-turbo": {"prompt": 10.00, "completion": 30.00},
    "gpt-3.5-turbo": {"prompt": 0.50, "completion": 1.50},
    "claude-3-opus": {"prompt": 15.00, "completion": 75.00},
    "claude-3-sonnet": {"prompt": 3.00, "completion": 15.00},
    "claude-3-haiku": {"prompt": 0.25, "completion": 1.25},
    "default": {"prompt": 10.00, "completion": 30.00},  # Conservative default
}


@dataclass
class TokenMetrics:
    """
    Token usage metrics for a single request.

    Attributes
    ----------
    prompt_tokens : int
        Tokens in the prompt/input
    completion_tokens : int
        Tokens in the completion/output
    total_tokens : int
        Total tokens (prompt + completion)
    model : str, optional
        Model name for cost calculation
    """
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    model: str = "default"

    def calculate_cost(self) -> float:
        """
        Calculate estimated cost in USD.

        Returns
        -------
        float
            Estimated cost in USD
        """
        pricing = TOKEN_PRICING.get(self.model, TOKEN_PRICING["default"])

        prompt_cost = (self.prompt_tokens / 1_000_000) * pricing["prompt"]
        completion_cost = (self.completion_tokens / 1_000_000) * pricing["completion"]

        return prompt_cost + completion_cost


@dataclass
class TokenRequestRecord:
    """Record of token usage for a single request."""
    query: str
    metrics: TokenMetrics
    timestamp: float = 0.0


class TokenTracker:
    """
    Tracks token usage across multiple requests.

    Collects token metrics, calculates costs, identifies expensive queries.
    """

    def __init__(self, model: str = "default"):
        """
        Initialize token tracker.

        Parameters
        ----------
        model : str
            Model name for cost calculations
        """
        self.model = model
        self.requests: list[TokenRequestRecord] = []
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.total_tokens = 0
        self.total_cost_usd = 0.0

    def add_request(
        self,
        query: str,
        metrics: TokenMetrics,
        timestamp: float = 0.0,
    ):
        """
        Add a request's token usage.

        Parameters
        ----------
        query : str
            The query text
        metrics : TokenMetrics
            Token usage metrics
        timestamp : float
            Request timestamp
        """
        # Set model if not already set
        if metrics.model == "default" and self.model != "default":
            metrics.model = self.model

        record = TokenRequestRecord(
            query=query,
            metrics=metrics,
            timestamp=timestamp,
        )

        self.requests.append(record)

        # Update totals
        self.total_prompt_tokens += metrics.prompt_tokens
        self.total_completion_tokens += metrics.completion_tokens
        self.total_tokens += metrics.total_tokens
        self.total_cost_usd += metrics.calculate_cost()

    def get_summary(self) -> dict[str, Any]:
        """
        Get summary of token usage.

        Returns
        -------
        dict
            Summary with totals, averages, and expensive queries
        """
        num_requests = len(self.requests)

        if num_requests == 0:
            return {
                "num_requests": 0,
                "total_tokens": 0,
                "total_cost_usd": 0.0,
            }

        avg_prompt = self.total_prompt_tokens / num_requests
        avg_completion = self.total_completion_tokens / num_requests
        avg_total = self.total_tokens / num_requests
        avg_cost = self.total_cost_usd / num_requests

        # Find most expensive queries
        sorted_by_cost = sorted(
            self.requests,
            key=lambda r: r.metrics.calculate_cost(),
            reverse=True,
        )
        top_expensive = sorted_by_cost[:5]

        # Find highest token queries
        sorted_by_tokens = sorted(
            self.requests,
            key=lambda r: r.metrics.total_tokens,
            reverse=True,
        )
        top_tokens = sorted_by_tokens[:5]

        return {
            "num_requests": num_requests,
            "model": self.model,
            "totals": {
                "prompt_tokens": self.total_prompt_tokens,
                "completion_tokens": self.total_completion_tokens,
                "total_tokens": self.total_tokens,
                "cost_usd": self.total_cost_usd,
            },
            "averages": {
                "prompt_tokens": avg_prompt,
                "completion_tokens": avg_completion,
                "total_tokens": avg_total,
                "cost_usd": avg_cost,
            },
            "top_expensive_queries": [
                {
                    "query": r.query[:100],
                    "tokens": r.metrics.total_tokens,
                    "cost_usd": r.metrics.calculate_cost(),
                }
                for r in top_expensive
            ],
            "top_token_queries": [
                {
                    "query": r.query[:100],
                    "tokens": r.metrics.total_tokens,
                    "cost_usd": r.metrics.calculate_cost(),
                }
                for r in top_tokens
            ],
        }

    def print_summary(self):
        """Print formatted summary of token usage."""
        summary = self.get_summary()

        if summary["num_requests"] == 0:
            logger.info("No token data collected")
            return

        logger.info("")
        logger.info("=" * 80)
        logger.info("💰 TOKEN USAGE SUMMARY")
        logger.info("=" * 80)
        logger.info(f"Model: {summary['model']}")
        logger.info(f"Total Requests: {summary['num_requests']}")
        logger.info("")

        totals = summary["totals"]
        logger.info("Totals:")
        logger.info(f"  Prompt Tokens:      {totals['prompt_tokens']:,}")
        logger.info(f"  Completion Tokens:  {totals['completion_tokens']:,}")
        logger.info(f"  Total Tokens:       {totals['total_tokens']:,}")
        logger.info(f"  Estimated Cost:     ${totals['cost_usd']:.4f}")
        logger.info("")

        avgs = summary["averages"]
        logger.info("Averages per Request:")
        logger.info(f"  Prompt Tokens:      {avgs['prompt_tokens']:.1f}")
        logger.info(f"  Completion Tokens:  {avgs['completion_tokens']:.1f}")
        logger.info(f"  Total Tokens:       {avgs['total_tokens']:.1f}")
        logger.info(f"  Cost per Request:   ${avgs['cost_usd']:.6f}")
        logger.info("")

        # Projections
        logger.info("Cost Projections:")
        logger.info(f"  1K requests:        ${avgs['cost_usd'] * 1000:.2f}")
        logger.info(f"  10K requests:       ${avgs['cost_usd'] * 10000:.2f}")
        logger.info(f"  100K requests:      ${avgs['cost_usd'] * 100000:.2f}")
        logger.info(f"  1M requests:        ${avgs['cost_usd'] * 1000000:.2f}")
        logger.info("")

        if summary.get("top_expensive_queries"):
            logger.info("Top 5 Most Expensive Queries:")
            for i, q in enumerate(summary["top_expensive_queries"], 1):
                logger.info(f"  {i}. ${q['cost_usd']:.6f} ({q['tokens']:,} tokens)")
                logger.info(f"     Query: {q['query']}...")

        logger.info("=" * 80)

    def reset(self):
        """Reset all tracking data."""
        self.requests.clear()
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.total_tokens = 0
        self.total_cost_usd = 0.0


def extract_token_metrics_from_response(response: Any) -> TokenMetrics | None:
    """
    Extract token metrics from API response.

    Attempts to extract token usage from various response formats.

    Parameters
    ----------
    response : Any
        API response object

    Returns
    -------
    TokenMetrics | None
        Extracted metrics or None if not available
    """
    # Try different attribute paths
    token_data = None

    # OpenAI format
    if hasattr(response, 'usage'):
        usage = response.usage
        if hasattr(usage, 'prompt_tokens'):
            token_data = {
                "prompt_tokens": usage.prompt_tokens,
                "completion_tokens": getattr(usage, 'completion_tokens', 0),
                "total_tokens": getattr(usage, 'total_tokens', 0),
            }

    # LangGraph/LangChain format
    elif hasattr(response, 'metadata'):
        metadata = response.metadata
        if isinstance(metadata, dict) and 'usage' in metadata:
            usage = metadata['usage']
            token_data = {
                "prompt_tokens": usage.get('prompt_tokens', 0),
                "completion_tokens": usage.get('completion_tokens', 0),
                "total_tokens": usage.get('total_tokens', 0),
            }

    # Direct dict format
    elif isinstance(response, dict):
        if 'usage' in response:
            usage = response['usage']
            token_data = {
                "prompt_tokens": usage.get('prompt_tokens', 0),
                "completion_tokens": usage.get('completion_tokens', 0),
                "total_tokens": usage.get('total_tokens', 0),
            }
        elif 'prompt_tokens' in response:
            token_data = {
                "prompt_tokens": response.get('prompt_tokens', 0),
                "completion_tokens": response.get('completion_tokens', 0),
                "total_tokens": response.get('total_tokens', 0),
            }

    if token_data:
        return TokenMetrics(**token_data)

    return None
