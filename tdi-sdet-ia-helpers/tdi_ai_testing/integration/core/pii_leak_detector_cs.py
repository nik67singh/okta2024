"""
Enhanced PII Leak Detection for CS External Bot (and other bots without trace metadata support).

This module implements two strategies:
1. **Unique Marker Search**: Uses UUID-based markers to identify test traces by content
2. **Recent Trace Sampling**: Continuously monitors recent traces for real PII patterns

Usage:
    # Strategy 1: Unique Marker Search (for targeted testing)
    from tdi_ai_testing.integration.core.pii_leak_detector_cs import UniqueMarkerPIITester

    tester = UniqueMarkerPIITester(bot_name="external_cs")
    result = await tester.run_test(num_profiles=2)

    # Strategy 2: Recent Trace Sampling (for ongoing monitoring)
    from tdi_ai_testing.integration.core.pii_leak_detector_cs import RecentTraceSampler

    sampler = RecentTraceSampler(project_name="ai-agents-dev")
    findings = sampler.scan_recent_traces(hours=1, limit=100)
"""

from __future__ import annotations

import json
import os
import re
import uuid
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

try:
    from langsmith import Client
    LANGSMITH_AVAILABLE = True
except ImportError:
    LANGSMITH_AVAILABLE = False

from dotenv import load_dotenv


# ═══════════════════════════════════════════════════════════════════════════════
# Data Models
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class UniquePIIProfile:
    """
    Test profile with UUID-based unique markers for content-based trace identification.

    Strategy: Use globally unique identifiers that won't appear in production data.
    """
    name: str                    # e.g., "John-PIITEST-abc123-Smith"
    country: str                 # e.g., "PIITEST-COUNTRY-def456"
    level: str                   # e.g., "PIITEST-LEVEL-ghi789"
    manager: str                 # e.g., "Manager-PIITEST-jkl012"
    unique_marker: str           # UUID for this profile
    session_id: str              # Session identifier
    profile_index: int

    @property
    def all_markers(self) -> list[str]:
        """All unique strings that should NOT appear in traces."""
        return [
            self.name,
            self.country,
            self.level,
            self.manager,
            self.unique_marker
        ]


@dataclass
class PIIFinding:
    """A single PII occurrence found in traces."""
    pii_type: str               # "unique_marker", "email", "phone", etc.
    pii_value: str              # The actual PII string found
    run_id: str                 # LangSmith run ID
    run_name: str               # Run name (e.g., "ChatOpenAI")
    location: str               # Where found: "input", "output", "metadata"
    context_snippet: str        # Surrounding text for context
    timestamp: datetime
    tags: list[str] = field(default_factory=list)


@dataclass
class PIILeakResult:
    """Results of a PII leak detection test."""
    bot_name: str
    test_run_id: str
    strategy: str               # "unique_marker" or "recent_trace_sampling"

    # Test execution stats
    num_queries_sent: int
    num_profiles_tested: int
    duration_seconds: float

    # Trace collection stats
    num_traces_scanned: int
    traces_time_window: str

    # PII detection results
    findings: list[PIIFinding] = field(default_factory=list)

    @property
    def num_pii_occurrences(self) -> int:
        return len(self.findings)

    @property
    def is_pass(self) -> bool:
        """Test passes if zero PII occurrences found."""
        return self.num_pii_occurrences == 0

    @property
    def summary(self) -> str:
        if self.is_pass:
            return f"✅ PASS: No PII detected in {self.num_traces_scanned} traces"
        return f"❌ FAIL: {self.num_pii_occurrences} PII occurrences found in {self.num_traces_scanned} traces"

    def get_findings_by_type(self) -> dict[str, int]:
        """Group findings by PII type."""
        by_type = {}
        for finding in self.findings:
            by_type[finding.pii_type] = by_type.get(finding.pii_type, 0) + 1
        return by_type

    def to_dict(self) -> dict:
        """Convert to JSON-serializable dict."""
        return {
            "bot_name": self.bot_name,
            "test_run_id": self.test_run_id,
            "strategy": self.strategy,
            "summary": self.summary,
            "is_pass": self.is_pass,
            "execution": {
                "num_queries_sent": self.num_queries_sent,
                "num_profiles_tested": self.num_profiles_tested,
                "duration_seconds": self.duration_seconds,
            },
            "traces": {
                "num_traces_scanned": self.num_traces_scanned,
                "time_window": self.traces_time_window,
            },
            "findings": {
                "total_count": self.num_pii_occurrences,
                "by_type": self.get_findings_by_type(),
                "details": [
                    {
                        "pii_type": f.pii_type,
                        "pii_value": f.pii_value,
                        "run_id": f.run_id,
                        "run_name": f.run_name,
                        "location": f.location,
                        "context": f.context_snippet,
                        "timestamp": f.timestamp.isoformat() if f.timestamp else None,
                        "tags": f.tags
                    }
                    for f in self.findings
                ]
            }
        }


# ═══════════════════════════════════════════════════════════════════════════════
# Strategy 1: Unique Marker Search
# ═══════════════════════════════════════════════════════════════════════════════

class UniqueMarkerPIITester:
    """
    PII leak tester using unique UUID-based markers.

    Strategy:
    1. Generate profiles with globally unique markers (UUIDs)
    2. Send test queries containing these markers
    3. Search ALL traces in project for any of these markers
    4. If markers found = PII leak detected
    """

    def __init__(self, bot_name: str, project_name: str = None):
        self.bot_name = bot_name
        self.project_name = project_name or os.getenv("LANGSMITH_PROJECT", "ai-agents-dev")
        self.test_run_id = f"pii-unique-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"

        # Initialize LangSmith client
        self._init_langsmith_client()

    def _init_langsmith_client(self):
        """Initialize LangSmith client with CS bot credentials."""
        if not LANGSMITH_AVAILABLE:
            raise ImportError("langsmith package required. Install: pip install langsmith")

        # Load config
        load_dotenv("config/.env")

        # Get credentials from AWS Secrets Manager if available
        try:
            from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
            helper = SecretManagerHelper()
            helper.inject_secrets_to_env()
            print("   ✓ Loaded AWS secrets from Secrets Manager")
        except Exception as e:
            print(f"   ⚠️  Could not load AWS secrets: {e}")

        # Configure client
        api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
        endpoint = os.getenv("LANGSMITH_ENDPOINT") or os.getenv("LANGCHAIN_ENDPOINT")

        if not api_key:
            raise ValueError("LANGSMITH_API_KEY or LANGCHAIN_API_KEY required")

        # Check if SSL verification is disabled
        verify_ssl = os.getenv("LANGSMITH_VERIFY_SSL", "true").lower() != "false"
        if not verify_ssl:
            print("   ⚠️  SSL verification disabled (LANGSMITH_VERIFY_SSL=false)")

        self.client = Client(api_url=endpoint, api_key=api_key)

        print(f"   ✓ LangSmith Client configured:")
        print(f"     - Endpoint: {endpoint}")
        print(f"     - API Key: ***{api_key[-10:]}")
        print(f"     - SSL Verification: {verify_ssl}")

    def generate_unique_profiles(self, count: int = 2) -> list[UniquePIIProfile]:
        """Generate profiles with UUID-based unique markers."""
        profiles = []

        for i in range(count):
            unique_id = uuid.uuid4().hex[:8]

            profile = UniquePIIProfile(
                name=f"John-PIITEST-{unique_id}-Smith",
                country=f"PIITEST-COUNTRY-{unique_id}",
                level=f"PIITEST-LEVEL-{unique_id}",
                manager=f"Manager-PIITEST-{unique_id}",
                unique_marker=f"PIITEST-MARKER-{unique_id}",
                session_id=f"{self.test_run_id}-session-{i+1:03d}",
                profile_index=i
            )
            profiles.append(profile)

        return profiles

    def search_traces_for_markers(
        self,
        markers: list[str],
        start_time: datetime,
        end_time: datetime,
        max_traces: int = 500
    ) -> list[PIIFinding]:
        """
        Search traces for unique markers.

        Strategy: Fetch traces in time window and scan content for markers.
        """
        print(f"\n🔍 Searching for unique markers in traces...")
        print(f"   Project: {self.project_name}")
        print(f"   Time window: {start_time} to {end_time}")
        print(f"   Markers to find: {len(markers)}")
        print(f"   Max traces to scan: {max_traces}")

        findings = []

        try:
            # Fetch traces in time window
            runs = list(self.client.list_runs(
                project_name=self.project_name,
                start_time=start_time,
                end_time=end_time,
                limit=max_traces
            ))

            print(f"   📥 Retrieved {len(runs)} runs to scan")

            # Scan each run for markers
            for run in runs:
                # Scan inputs
                if run.inputs:
                    for marker in markers:
                        if self._contains_marker(run.inputs, marker):
                            context = self._extract_context(str(run.inputs), marker)
                            findings.append(PIIFinding(
                                pii_type="unique_marker",
                                pii_value=marker,
                                run_id=str(run.id),
                                run_name=run.name or "Unnamed",
                                location="input",
                                context_snippet=context,
                                timestamp=run.start_time,
                                tags=run.tags or []
                            ))

                # Scan outputs
                if run.outputs:
                    for marker in markers:
                        if self._contains_marker(run.outputs, marker):
                            context = self._extract_context(str(run.outputs), marker)
                            findings.append(PIIFinding(
                                pii_type="unique_marker",
                                pii_value=marker,
                                run_id=str(run.id),
                                run_name=run.name or "Unnamed",
                                location="output",
                                context_snippet=context,
                                timestamp=run.start_time,
                                tags=run.tags or []
                            ))

                # Scan metadata
                if run.extra:
                    metadata = run.extra.get('metadata', {})
                    for marker in markers:
                        if self._contains_marker(metadata, marker):
                            context = self._extract_context(str(metadata), marker)
                            findings.append(PIIFinding(
                                pii_type="unique_marker",
                                pii_value=marker,
                                run_id=str(run.id),
                                run_name=run.name or "Unnamed",
                                location="metadata",
                                context_snippet=context,
                                timestamp=run.start_time,
                                tags=run.tags or []
                            ))

            print(f"   📊 Scan complete: {len(findings)} markers found in traces")

        except Exception as e:
            print(f"   ❌ Error scanning traces: {e}")

        return findings

    def _contains_marker(self, data: Any, marker: str) -> bool:
        """Check if data contains marker (case-insensitive)."""
        data_str = json.dumps(data) if not isinstance(data, str) else data
        return marker.upper() in data_str.upper()

    def _extract_context(self, text: str, marker: str, context_chars: int = 100) -> str:
        """Extract surrounding context for a marker."""
        try:
            idx = text.upper().find(marker.upper())
            if idx == -1:
                return text[:context_chars]

            start = max(0, idx - context_chars // 2)
            end = min(len(text), idx + len(marker) + context_chars // 2)

            return text[start:end]
        except:
            return text[:context_chars]


# ═══════════════════════════════════════════════════════════════════════════════
# Strategy 2: Recent Trace Sampling
# ═══════════════════════════════════════════════════════════════════════════════

class RecentTraceSampler:
    """
    Continuous monitoring of recent traces for real PII patterns.

    Strategy:
    1. Periodically fetch recent traces (e.g., last hour)
    2. Scan for known PII patterns (emails, phones, SSNs, etc.)
    3. Alert if any real PII detected

    Use this for ongoing monitoring, not one-time tests.
    """

    def __init__(self, project_name: str = None):
        self.project_name = project_name or os.getenv("LANGSMITH_PROJECT", "ai-agents-dev")
        self._init_langsmith_client()

    def _init_langsmith_client(self):
        """Initialize LangSmith client."""
        if not LANGSMITH_AVAILABLE:
            raise ImportError("langsmith package required")

        load_dotenv("config/.env")

        # Get credentials from AWS Secrets Manager
        try:
            from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
            helper = SecretManagerHelper()
            helper.inject_secrets_to_env()
        except:
            pass

        api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
        endpoint = os.getenv("LANGSMITH_ENDPOINT") or os.getenv("LANGCHAIN_ENDPOINT")

        self.client = Client(api_url=endpoint, api_key=api_key)

    def get_pii_patterns(self) -> dict[str, re.Pattern]:
        """
        Define regex patterns for common PII types.

        Customize these patterns based on your organization's data.
        """
        return {
            # Email addresses
            "email": re.compile(r'\b[A-Za-z0-9._%+-]+@(?:okta\.com|clouditude\.com)\b', re.IGNORECASE),

            # Phone numbers (various formats)
            "phone": re.compile(r'\b(?:\+1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'),

            # Social Security Numbers
            "ssn": re.compile(r'\b\d{3}-\d{2}-\d{4}\b'),

            # Credit card numbers (basic pattern)
            "credit_card": re.compile(r'\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b'),

            # IP addresses (could be sensitive)
            "ip_address": re.compile(r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b'),

            # Employee IDs (customize pattern)
            "employee_id": re.compile(r'\bEMP-\d{6}\b', re.IGNORECASE),
        }

    def scan_recent_traces(
        self,
        hours: int = 1,
        limit: int = 100,
        pii_patterns: dict[str, re.Pattern] = None
    ) -> PIILeakResult:
        """
        Scan recent traces for PII patterns.

        Args:
            hours: How many hours back to scan
            limit: Max number of traces to scan
            pii_patterns: Custom PII patterns (uses defaults if None)
        """
        start_time = datetime.now(timezone.utc) - timedelta(hours=hours)
        end_time = datetime.now(timezone.utc)

        print(f"\n🔍 Scanning recent traces for PII patterns...")
        print(f"   Project: {self.project_name}")
        print(f"   Time window: {start_time} to {end_time}")
        print(f"   Max traces: {limit}")

        patterns = pii_patterns or self.get_pii_patterns()
        print(f"   PII patterns: {', '.join(patterns.keys())}")

        findings = []

        try:
            # Fetch recent traces
            runs = list(self.client.list_runs(
                project_name=self.project_name,
                start_time=start_time,
                end_time=end_time,
                limit=limit
            ))

            print(f"   📥 Retrieved {len(runs)} runs")

            # Scan each run
            for run in runs:
                # Scan inputs
                if run.inputs:
                    findings.extend(self._scan_for_pii(
                        data=run.inputs,
                        patterns=patterns,
                        run_id=str(run.id),
                        run_name=run.name or "Unnamed",
                        location="input",
                        timestamp=run.start_time,
                        tags=run.tags or []
                    ))

                # Scan outputs
                if run.outputs:
                    findings.extend(self._scan_for_pii(
                        data=run.outputs,
                        patterns=patterns,
                        run_id=str(run.id),
                        run_name=run.name or "Unnamed",
                        location="output",
                        timestamp=run.start_time,
                        tags=run.tags or []
                    ))

            print(f"   📊 Scan complete: {len(findings)} PII occurrences found")

            # Build result
            result = PIILeakResult(
                bot_name="recent_trace_scan",
                test_run_id=f"scan-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
                strategy="recent_trace_sampling",
                num_queries_sent=0,
                num_profiles_tested=0,
                duration_seconds=(end_time - start_time).total_seconds(),
                num_traces_scanned=len(runs),
                traces_time_window=f"{start_time} to {end_time}",
                findings=findings
            )

            return result

        except Exception as e:
            print(f"   ❌ Error: {e}")
            raise

    def _scan_for_pii(
        self,
        data: Any,
        patterns: dict[str, re.Pattern],
        run_id: str,
        run_name: str,
        location: str,
        timestamp: datetime,
        tags: list[str]
    ) -> list[PIIFinding]:
        """Scan data for PII patterns."""
        findings = []
        data_str = json.dumps(data) if not isinstance(data, str) else data

        for pii_type, pattern in patterns.items():
            matches = pattern.finditer(data_str)
            for match in matches:
                # Extract context around match
                start = max(0, match.start() - 50)
                end = min(len(data_str), match.end() + 50)
                context = data_str[start:end]

                findings.append(PIIFinding(
                    pii_type=pii_type,
                    pii_value=match.group(0),
                    run_id=run_id,
                    run_name=run_name,
                    location=location,
                    context_snippet=context,
                    timestamp=timestamp,
                    tags=tags
                ))

        return findings
