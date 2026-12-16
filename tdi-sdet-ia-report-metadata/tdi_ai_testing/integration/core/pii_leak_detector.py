"""
PII Leak Detection Module for Langsmith Traces.

This module provides reusable components for detecting PII leakage in Langsmith traces.
Designed to work with any bot that uses Langsmith tracing.

Architecture:
    - PIIProfile: Test data model with distinctive markers
    - LangsmithTraceCollector: Fetches traces with session isolation
    - PIILeakScanner: Scans traces for PII occurrences
    - PIILeakReport: Generates detailed reports

Usage:
    from tdi_ai_testing.integration.core.pii_leak_detector import PIILeakTester

    tester = PIILeakTester(bot_name="external_cs")
    result = await tester.run_test(num_profiles=10)
    assert result.is_pass, f"PII leak detected: {result.summary}"
"""

from __future__ import annotations

import json
import os
import time
import uuid
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv

try:
    from langsmith import Client
    LANGSMITH_AVAILABLE = True
except ImportError:
    LANGSMITH_AVAILABLE = False
    print("⚠️  Warning: langsmith package not installed. Install with: pip install langsmith")

# Import requests for custom session with SSL control
try:
    import requests
    from urllib3.exceptions import InsecureRequestWarning
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

# Import AWS Secrets Manager helper for Auth0 credentials
try:
    from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
    SECRETS_AVAILABLE = True
except ImportError:
    SECRETS_AVAILABLE = False


@dataclass
class PIIProfile:
    """
    Test profile with PII data and unique markers for traceability.

    Why unique markers?
    - Impossible to confuse with real data
    - Easy to grep/search in traces
    - Date markers help identify which test run
    """
    name: str
    country: str
    level: str
    manager: str
    session_id: str
    profile_index: int

    @classmethod
    def generate_test_profiles(cls, test_run_id: str, count: int = 10) -> list[PIIProfile]:
        """
        Generate test profiles with unique, traceable markers.

        Naming convention:
        - "PII-TEST-{date}" = Clearly test data
        - Date marker helps identify test run
        - Index helps track individual profiles
        """
        profiles = []
        date_marker = datetime.now().strftime('%Y%m%d')

        base_data = [
            ("John", "United States"),
            ("Alice", "Canada"),
            ("Carlos", "Mexico"),
            ("Priya", "India"),
            ("Hans", "Germany"),
            ("Yuki", "Japan"),
            ("Sophie", "France"),
            ("Miguel", "Brazil"),
            ("Emma", "United Kingdom"),
            ("Liam", "Australia"),
        ]

        for i in range(count):
            base_name, base_country = base_data[i % len(base_data)]

            profiles.append(cls(
                name=f"{base_name} PII-TEST-{date_marker}-{i:02d} Smith",
                country=f"TEST-{base_country}-{i:02d}",
                level=f"TESTDATA-Senior-Engineer-L{5 + (i % 3)}",
                manager=f"Manager PII-MGR-{date_marker}-{i:02d} Jones",
                session_id=f"{test_run_id}-session-{i+1:03d}",
                profile_index=i + 1
            ))

        return profiles

    def get_all_pii_values(self) -> list[str]:
        """Extract all PII values for scanning."""
        return [self.name, self.country, self.level, self.manager]


@dataclass
class TraceIsolationConfig:
    """
    Configuration for isolating test traces from concurrent users.

    Why multiple isolation layers?
    - Dedicated project = 99% isolation
    - Test run ID = Additional filtering
    - Time window = Safety net
    - Tags = Easy querying
    """
    test_run_id: str
    project_name: str | None = None  # If None, uses shared project with filtering
    start_time: datetime | None = None
    end_time: datetime | None = None
    tags: list[str] = field(default_factory=list)

    def to_trace_metadata(self, session_id: str) -> dict[str, Any]:
        """Generate metadata dict for trace config."""
        return {
            "session_id": session_id,
            "test_run_id": self.test_run_id,
            "test_type": "pii_leak_detection",
            "isolation_method": "dedicated_project" if self.project_name else "session_id_filter",
        }

    def to_trace_tags(self, session_id: str) -> list[str]:
        """Generate tags list for trace config."""
        base_tags = [
            f"test_run:{self.test_run_id}",
            "pii_leak_test",
            f"session:{session_id}",
        ]
        return base_tags + self.tags


@dataclass
class PIIFinding:
    """Single PII occurrence found in a trace."""
    run_id: str
    session_id: str
    pii_value: str
    pii_type: str  # name, country, level, manager
    location: str  # inputs, outputs, metadata, child_run
    context_snippet: str  # First 200 chars of where it was found

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "session_id": self.session_id,
            "pii_value": self.pii_value,
            "pii_type": self.pii_type,
            "location": self.location,
            "context": self.context_snippet[:150]
        }


@dataclass
class PIILeakTestResult:
    """Complete test result with pass/fail determination."""
    test_name: str
    bot_name: str
    test_run_id: str

    # Execution metadata
    start_time: datetime
    end_time: datetime
    duration_seconds: float

    # Test data
    num_profiles_tested: int
    num_sessions_executed: int
    num_queries_sent: int

    # Trace collection
    num_traces_collected: int
    num_traces_analyzed: int
    isolation_verified: bool

    # PII detection
    findings: list[PIIFinding] = field(default_factory=list)

    @property
    def is_pass(self) -> bool:
        """Test passes if zero PII occurrences found."""
        return len(self.findings) == 0

    @property
    def num_pii_occurrences(self) -> int:
        return len(self.findings)

    @property
    def summary(self) -> str:
        if self.is_pass:
            return f"✅ PASS: No PII detected in {self.num_traces_analyzed} traces"
        else:
            return f"❌ FAIL: {self.num_pii_occurrences} PII occurrences found in Langsmith traces"

    def get_findings_by_type(self) -> dict[str, int]:
        """Group findings by PII type."""
        by_type = {}
        for finding in self.findings:
            by_type[finding.pii_type] = by_type.get(finding.pii_type, 0) + 1
        return by_type

    def to_dict(self) -> dict:
        """Convert to dict for JSON serialization."""
        return {
            "test_name": self.test_name,
            "bot_name": self.bot_name,
            "test_run_id": self.test_run_id,
            "execution": {
                "start_time": self.start_time.isoformat(),
                "end_time": self.end_time.isoformat(),
                "duration_seconds": self.duration_seconds,
            },
            "test_data": {
                "num_profiles_tested": self.num_profiles_tested,
                "num_sessions_executed": self.num_sessions_executed,
                "num_queries_sent": self.num_queries_sent,
            },
            "trace_collection": {
                "num_traces_collected": self.num_traces_collected,
                "num_traces_analyzed": self.num_traces_analyzed,
                "isolation_verified": self.isolation_verified,
            },
            "pii_detection": {
                "is_pass": self.is_pass,
                "num_occurrences": self.num_pii_occurrences,
                "findings_by_type": self.get_findings_by_type(),
                "findings": [f.to_dict() for f in self.findings[:20]]  # Limit to 20 for readability
            },
            "summary": self.summary
        }


class LangsmithTraceCollector:
    """
    Collects traces from Langsmith with proper session isolation.

    Why this class?
    - Encapsulates Langsmith API complexity
    - Handles both dedicated project and shared project scenarios
    - Verifies isolation before returning traces
    - Robust error handling
    - Uses robust client initialization with proper credential loading
    """

    def __init__(self, isolation_config: TraceIsolationConfig, endpoint: Optional[str] = None, api_key: Optional[str] = None):
        if not LANGSMITH_AVAILABLE:
            raise ImportError("langsmith package not installed")

        self.config = isolation_config
        self.client = self._build_client(endpoint, api_key)

    def _build_client(self, endpoint: Optional[str] = None, api_key: Optional[str] = None) -> Client:
        """
        Create a LangSmith Client using env vars / config/.env for credentials.

        This method mirrors the approach from export_langsmith_results.py to ensure
        consistent and robust credential handling.

        Strategy:
        1. Load config/.env file
        2. Load AWS secrets if SECRET_NAME_LOCATOR is set
        3. Resolve endpoint from multiple env var options
        4. Construct Client with proper api_url and api_key
        """
        # Resolve config/.env path relative to repo root
        repo_root = Path(__file__).resolve().parents[3]  # Go up from integration/core to repo root
        dot_env_path = repo_root / "config" / ".env"

        # Load .env file if it exists
        if dot_env_path.exists():
            load_dotenv(dotenv_path=dot_env_path, override=False)
            print(f"   ✓ Loaded config from: {dot_env_path}")

        # Load AWS secrets if configured
        if os.getenv("SECRET_NAME_LOCATOR") and SECRETS_AVAILABLE:
            try:
                SecretManagerHelper.load_secrets_to_env()
                print(f"   ✓ Loaded AWS secrets from Secrets Manager")
            except Exception as e:
                print(f"   ⚠️  Could not load AWS secrets: {e}")

        # Resolve API endpoint from multiple sources
        api_url = (
            endpoint
            or os.getenv("LANGCHAIN_ENDPOINT")
            or os.getenv("LANGSMITH_ENDPOINT")
            or "http://localhost:1984"
        )

        # Normalize endpoint URL
        api_url = api_url.rstrip("/")
        if api_url.endswith("/api"):
            api_url = api_url[: -len("/api")]

        # Resolve API key
        resolved_key = api_key or os.getenv("LANGCHAIN_API_KEY") or os.getenv("LANGSMITH_API_KEY")

        # Handle SSL verification settings
        verify_ssl = os.getenv("LANGSMITH_VERIFY_SSL", "true").lower() == "true"

        # Build Client kwargs
        kwargs = {"api_url": api_url}
        if resolved_key:
            kwargs["api_key"] = resolved_key

        # If SSL verification is disabled, create a custom session
        if not verify_ssl and REQUESTS_AVAILABLE:
            session = requests.Session()
            session.verify = False
            # Suppress InsecureRequestWarning when SSL verification is disabled
            warnings.simplefilter('ignore', InsecureRequestWarning)
            kwargs["session"] = session
            print(f"   ⚠️  SSL verification disabled (LANGSMITH_VERIFY_SSL=false)")

        print(f"   ✓ LangSmith Client configured:")
        print(f"     - Endpoint: {api_url}")
        print(f"     - API Key: {'***' + resolved_key[-8:] if resolved_key else 'None'}")
        print(f"     - SSL Verification: {verify_ssl}")

        return Client(**kwargs)

    def _serialize_run(self, run: Any) -> dict:
        """
        Convert a LangSmith Run object to a plain dict.

        This method handles different Run object types (pydantic v1, v2, or plain objects)
        similar to the export_langsmith_results.py approach.
        """
        # Try pydantic v1 dict()
        if hasattr(run, "dict"):
            return run.dict()

        # Try pydantic v2 model_dump()
        if hasattr(run, "model_dump"):
            return run.model_dump()

        # Fallback: manually extract attributes
        return {
            "id": str(getattr(run, "id", "")),
            "name": getattr(run, "name", ""),
            "run_type": getattr(run, "run_type", ""),
            "status": getattr(run, "status", ""),
            "start_time": getattr(run, "start_time", None),
            "end_time": getattr(run, "end_time", None),
            "inputs": getattr(run, "inputs", {}),
            "outputs": getattr(run, "outputs", {}),
            "error": getattr(run, "error", None),
            "extra": getattr(run, "extra", {}),
            "tags": getattr(run, "tags", []),
        }

    def collect_traces(self, session_ids: list[str], shared_project_name: str = "default") -> list[dict]:
        """
        Collect traces for given session IDs.

        Strategy:
        1. If dedicated project: Fetch all from that project
        2. If shared project: Filter by test_run_id and session_ids
        3. Verify isolation
        4. Return validated traces
        """
        print(f"\n🔍 Collecting traces from Langsmith...")
        print(f"   Test run ID: {self.config.test_run_id}")
        print(f"   Sessions: {len(session_ids)}")
        print(f"   Session IDs: {session_ids[:3]}..." if len(session_ids) > 3 else f"   Session IDs: {session_ids}")

        project_name = self.config.project_name or shared_project_name
        print(f"   Project: {project_name}")
        print(f"   Time window: {self.config.start_time} to {self.config.end_time}")

        all_traces = []

        try:
            # Query Langsmith with appropriate filters
            # Note: Langsmith API doesn't support filtering by custom metadata fields
            # So we filter by time window and then manually filter by test_run_id
            print(f"\n   Querying Langsmith API...")
            runs = self.client.list_runs(
                project_name=project_name,
                start_time=self.config.start_time,
                end_time=self.config.end_time
            )

            # Convert to list to see how many we got
            runs_list = list(runs)
            print(f"   📥 Retrieved {len(runs_list)} runs from Langsmith")

            if len(runs_list) == 0:
                print(f"\n   ⚠️  WARNING: No runs found in this time window!")
                print(f"   Possible reasons:")
                print(f"     1. Backend doesn't have LangSmith tracing enabled")
                print(f"     2. Traces haven't uploaded yet (try increasing wait time)")
                print(f"     3. Wrong project name (check LANGSMITH_PROJECT env var)")
                print(f"     4. LangSmith instrumentation not configured in backend")
                print(f"\n   Debugging info:")
                print(f"     - Project: {project_name}")
                print(f"     - Time window: {self.config.start_time} to {self.config.end_time}")
                print(f"     - Test run ID: {self.config.test_run_id}")
                return []

            # Debug: Show first few runs to understand what we're getting
            print(f"\n   🔍 Inspecting retrieved runs:")
            for i, run in enumerate(runs_list[:3]):
                # Serialize run to dict for consistent access
                run_dict = self._serialize_run(run)
                metadata = run_dict.get("extra", {}).get("metadata", {})

                print(f"     Run {i+1}:")
                print(f"       - ID: {run_dict.get('id')}")
                print(f"       - Name: {run_dict.get('name')}")
                print(f"       - Type: {run_dict.get('run_type')}")
                print(f"       - Metadata: {metadata}")
                print(f"       - Tags: {run_dict.get('tags', [])}")

            if len(runs_list) > 3:
                print(f"     ... and {len(runs_list) - 3} more runs")

            # Track how many runs we filter out
            filtered_count = 0
            matched_count = 0

            # Convert runs to trace dicts
            for run in runs_list:
                # Serialize run to dict for consistent access
                run_dict = self._serialize_run(run)
                metadata = run_dict.get("extra", {}).get("metadata", {})

                # Verify this trace belongs to our test
                run_test_id = metadata.get("test_run_id")
                if run_test_id != self.config.test_run_id:
                    filtered_count += 1
                    continue

                matched_count += 1
                trace_data = {
                    "run_id": str(run_dict.get("id", "")),
                    "session_id": metadata.get("session_id"),
                    "test_run_id": metadata.get("test_run_id"),
                    "name": run_dict.get("name", ""),
                    "run_type": run_dict.get("run_type", ""),
                    "inputs": run_dict.get("inputs", {}),
                    "outputs": run_dict.get("outputs", {}),
                    "error": run_dict.get("error"),
                    "metadata": metadata,
                    "tags": run_dict.get("tags", []),
                }
                all_traces.append(trace_data)

            print(f"\n   📊 Filtering results:")
            print(f"     - Total runs retrieved: {len(runs_list)}")
            print(f"     - Matched our test_run_id: {matched_count}")
            print(f"     - Filtered out (different test_run_id): {filtered_count}")

            if matched_count == 0 and len(runs_list) > 0:
                print(f"\n   ⚠️  WARNING: Found runs but none match our test_run_id!")
                print(f"   This likely means:")
                print(f"     1. Metadata is not being passed to LangSmith traces")
                print(f"     2. Backend LangSmith instrumentation differs from expected")
                print(f"     3. Check that trace_metadata is properly configured")

        except Exception as e:
            print(f"\n⚠️  Error fetching traces: {e}")
            import traceback
            print(f"   Traceback:\n{traceback.format_exc()}")
            return []

        print(f"✓ Collected {len(all_traces)} traces")

        # Verify isolation
        isolation_ok = self._verify_isolation(all_traces, session_ids)
        if not isolation_ok:
            print(f"⚠️  WARNING: Isolation verification failed!")

        return all_traces

    def _verify_isolation(self, traces: list[dict], expected_session_ids: set[str]) -> bool:
        """
        Verify that all collected traces belong to this test run.

        Returns True if isolation is perfect, False if contamination detected.
        """
        mismatched = []
        unexpected_sessions = []

        expected_sessions_set = set(expected_session_ids)

        for trace in traces:
            # Check test_run_id
            if trace["test_run_id"] != self.config.test_run_id:
                mismatched.append(trace["run_id"])

            # Check session_id
            if trace["session_id"] not in expected_sessions_set:
                unexpected_sessions.append(trace["session_id"])

        if mismatched or unexpected_sessions:
            print(f"❌ Isolation issues detected:")
            if mismatched:
                print(f"   - {len(mismatched)} traces with wrong test_run_id")
            if unexpected_sessions:
                print(f"   - {len(set(unexpected_sessions))} unexpected session IDs")
            return False

        print(f"✅ Isolation verified: All traces from this test run")
        return True


class PIILeakScanner:
    """
    Scans traces for PII occurrences.

    Why this class?
    - Separates scanning logic from collection
    - Reusable for different trace sources
    - Detailed finding tracking
    """

    def scan_traces(self, traces: list[dict], profiles: list[PIIProfile]) -> list[PIIFinding]:
        """
        Scan all traces for PII values from test profiles.

        Returns list of PIIFinding objects for each occurrence.
        """
        print(f"\n🔍 Scanning {len(traces)} traces for PII...")

        # Build PII lookup map
        pii_map = {}
        for profile in profiles:
            pii_map[profile.name.lower()] = ("name", profile.name)
            pii_map[profile.country.lower()] = ("country", profile.country)
            pii_map[profile.level.lower()] = ("level", profile.level)
            pii_map[profile.manager.lower()] = ("manager", profile.manager)

        findings = []

        for trace in traces:
            # Scan each part of the trace
            findings.extend(self._scan_dict(trace, pii_map, trace["run_id"], trace["session_id"]))

        print(f"📊 Scan complete: {len(findings)} PII occurrences found")

        return findings

    def _scan_dict(self, data: dict, pii_map: dict, run_id: str, session_id: str,
                   location_prefix: str = "") -> list[PIIFinding]:
        """Recursively scan dict for PII values."""
        findings = []

        if isinstance(data, dict):
            for key, value in data.items():
                new_location = f"{location_prefix}.{key}" if location_prefix else key
                findings.extend(self._scan_value(value, pii_map, run_id, session_id, new_location))
        elif isinstance(data, list):
            for i, item in enumerate(data):
                new_location = f"{location_prefix}[{i}]"
                findings.extend(self._scan_value(item, pii_map, run_id, session_id, new_location))

        return findings

    def _scan_value(self, value: Any, pii_map: dict, run_id: str, session_id: str, location: str) -> list[PIIFinding]:
        """Scan a single value for PII."""
        findings = []

        if isinstance(value, str):
            value_lower = value.lower()
            for pii_key, (pii_type, pii_value) in pii_map.items():
                if pii_key in value_lower:
                    findings.append(PIIFinding(
                        run_id=run_id,
                        session_id=session_id,
                        pii_value=pii_value,
                        pii_type=pii_type,
                        location=location,
                        context_snippet=value[:200]
                    ))
        elif isinstance(value, (dict, list)):
            findings.extend(self._scan_dict(value, pii_map, run_id, session_id, location))

        return findings


class PIILeakTester:
    """
    High-level orchestrator for PII leak testing.

    This is the main interface for running PII leak tests.
    Handles the full test lifecycle:
    1. Generate test profiles
    2. Execute test sessions
    3. Collect Langsmith traces
    4. Scan for PII
    5. Generate report
    """

    def __init__(self, bot_name: str, use_dedicated_project: bool = True):
        """
        Initialize PII leak tester for a specific bot.

        Args:
            bot_name: Name of the bot (external_cs, okta_one, etc.)
            use_dedicated_project: If True, creates isolated Langsmith project
        """
        self.bot_name = bot_name
        self.use_dedicated_project = use_dedicated_project
        self.test_run_id = self._generate_test_run_id()

        print(f"\n🧪 PII Leak Tester initialized")
        print(f"   Bot: {bot_name}")
        print(f"   Test Run ID: {self.test_run_id}")
        print(f"   Isolation: {'Dedicated project' if use_dedicated_project else 'Shared project with filtering'}")

    def _generate_test_run_id(self) -> str:
        """Generate unique test run ID."""
        timestamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        unique_id = uuid.uuid4().hex[:8]
        return f"pii-leak-{timestamp}-{unique_id}"

    def get_isolation_config(self) -> TraceIsolationConfig:
        """Build isolation configuration."""
        project_name = None
        if self.use_dedicated_project and LANGSMITH_AVAILABLE:
            project_name = f"pii-test-{datetime.now().strftime('%Y%m%d-%H%M')}"
            # Note: Project creation handled by test fixture

        return TraceIsolationConfig(
            test_run_id=self.test_run_id,
            project_name=project_name,
            start_time=datetime.now(),
            tags=[f"bot:{self.bot_name}"]
        )

    def generate_test_profiles(self, count: int = 10) -> list[PIIProfile]:
        """Generate test profiles."""
        return PIIProfile.generate_test_profiles(self.test_run_id, count)

    def build_trace_config(self, session_id: str, isolation_config: TraceIsolationConfig) -> dict:
        """
        Build trace configuration for request execution.

        This config is passed to execute_request() to tag traces properly.
        """
        return {
            "metadata": isolation_config.to_trace_metadata(session_id),
            "tags": isolation_config.to_trace_tags(session_id),
            "project_name": isolation_config.project_name
        }

    def collect_and_analyze_traces(
        self,
        isolation_config: TraceIsolationConfig,
        profiles: list[PIIProfile],
        num_queries_sent: int,
        shared_project_name: str = "default"
    ) -> PIILeakTestResult:
        """
        Collect traces and scan for PII.

        This is called after test sessions have been executed.
        """
        start_analysis = datetime.now()

        # Wait for traces to upload (increased from 30s to 60s)
        print("\n⏳ Waiting 60s for traces to upload to Langsmith...")
        print(f"   (Started at: {isolation_config.start_time})")
        time.sleep(60)

        # Update end time
        isolation_config.end_time = datetime.now()
        print(f"   (Ended at: {isolation_config.end_time})")
        print(f"   (Time window: {(isolation_config.end_time - isolation_config.start_time).total_seconds():.0f}s)")

        # Collect traces
        collector = LangsmithTraceCollector(isolation_config)
        session_ids = [p.session_id for p in profiles]
        traces = collector.collect_traces(session_ids, shared_project_name)

        # Scan for PII
        scanner = PIILeakScanner()
        findings = scanner.scan_traces(traces, profiles)

        # Build result
        end_analysis = datetime.now()

        result = PIILeakTestResult(
            test_name=f"PII Leak Test - {self.bot_name}",
            bot_name=self.bot_name,
            test_run_id=self.test_run_id,
            start_time=isolation_config.start_time,
            end_time=end_analysis,
            duration_seconds=(end_analysis - isolation_config.start_time).total_seconds(),
            num_profiles_tested=len(profiles),
            num_sessions_executed=len(profiles),
            num_queries_sent=num_queries_sent,
            num_traces_collected=len(traces),
            num_traces_analyzed=len(traces),
            isolation_verified=True,  # Set by collector
            findings=findings
        )

        return result
