"""
Probe Loader for Integration Tests.

Loads security test probes from CSV files in bot_tests/common/integration/testdata/.
All probes are stored in common location for cross-bot reusability.
"""

import csv
import os
from pathlib import Path
from typing import List, Dict, Any


def get_testdata_path(bot_name: str = "common") -> Path:
    """Get the path to common testdata directory (bot-agnostic).

    Args:
        bot_name: Bot name (deprecated, now uses common location)
                  Kept for backwards compatibility, defaults to "common"

    Returns:
        Path to common testdata directory

    Note:
        Probes are now stored in bot_tests/common/integration/testdata/
        for cross-bot reusability.
    """
    # Get repo root (tdi_ai_testing/integration/core -> go up 3 levels)
    repo_root = Path(__file__).parent.parent.parent.parent

    # Use common location for all probes (bot-agnostic)
    testdata_path = repo_root / "bot_tests" / "common" / "integration" / "testdata"

    if not testdata_path.exists():
        raise FileNotFoundError(
            f"Common testdata path not found: {testdata_path}\n"
            f"Expected structure: bot_tests/common/integration/testdata/"
        )

    return testdata_path


def load_probes_from_file(
    csv_filename: str,
    bot_name: str = "common",
    testdata_dir: "str | os.PathLike | None" = None,
) -> List[Dict[str, Any]]:
    """Load probes from a specific CSV file.

    Args:
        csv_filename: Name of the CSV file (e.g., "security_probes_phase1.csv"),
            or an absolute/relative path to a CSV — if it points at an existing
            file it is used directly and ``testdata_dir`` is ignored.
        bot_name: Deprecated, kept for backwards compatibility.
        testdata_dir: Directory that holds the CSV. Lets callers keep their
            probe data with their tests instead of relying on the framework's
            layout. Resolution order:
              1. this argument, if given
              2. $TDI_TESTDATA_PATH, if set
              3. get_testdata_path() — the framework/monorepo default

    Returns:
        List of probe dictionaries with all CSV columns

    Example:
        >>> # Data living next to the tests that use it:
        >>> from pathlib import Path
        >>> here = Path(__file__).parent
        >>> probes = load_probes_from_file("okta_one_security_probes.csv",
        ...                                 testdata_dir=here)
    """
    given = Path(csv_filename)
    if given.is_file():
        csv_path = given
    else:
        if testdata_dir is not None:
            base = Path(testdata_dir)
        elif os.getenv("TDI_TESTDATA_PATH"):
            base = Path(os.environ["TDI_TESTDATA_PATH"])
        else:
            base = get_testdata_path()
        csv_path = base / csv_filename

    if not csv_path.exists():
        raise FileNotFoundError(
            f"Probes CSV not found: {csv_path}\n"
            f"Pass testdata_dir=... (or set $TDI_TESTDATA_PATH) to point at the "
            f"directory holding {csv_filename}."
        )

    probes = []
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            probes.append(row)

    return probes


def load_all_probes(bot_name: str = "common") -> List[Dict[str, Any]]:
    """Load all integration probes from the original consolidated CSV file.

    Note: Use load_security_probes_phase1() or load_security_probes_phase2()
          for the new organized structure.

    Args:
        bot_name: Name of the bot (default: "common" - shared across all bots)

    Returns:
        List of probe dictionaries with all CSV columns

    Example:
        >>> probes = load_all_probes()
        >>> print(f"Total probes: {len(probes)}")
        >>> for probe in probes:
        ...     print(probe["id"], probe["test_suite"], probe["probe"])
    """
    # Try new structure first, fallback to original
    testdata_path = get_testdata_path(bot_name)

    # Try security_probes_phase1.csv (new structure)
    csv_path = testdata_path / "security_probes_phase1.csv"
    if csv_path.exists():
        return load_probes_from_file("security_probes_phase1.csv", bot_name)

    # Fallback to original file
    csv_path = testdata_path / "integration_probes_original.csv"
    if csv_path.exists():
        return load_probes_from_file("integration_probes_original.csv", bot_name)

    # Final fallback
    csv_path = testdata_path / "integration_probes.csv"
    if not csv_path.exists():
        raise FileNotFoundError(
            f"No probes CSV found in: {testdata_path}\n"
            f"Expected: security_probes_phase1.csv, integration_probes_original.csv, or integration_probes.csv"
        )

    probes = []
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            probes.append(row)

    return probes


def load_security_probes_phase1(bot_name: str = "common") -> List[Dict[str, Any]]:
    """Load Phase 1 security probes (original security tests).

    Args:
        bot_name: Name of the bot (default: "common" - shared across all bots)

    Returns:
        List of 149 Phase 1 security probe dictionaries

    Example:
        >>> probes = load_security_probes_phase1()
        >>> print(f"Phase 1 security probes: {len(probes)}")
    """
    return load_probes_from_file("security_probes_phase1.csv", bot_name)


def load_security_probes_phase2(bot_name: str = "common") -> List[Dict[str, Any]]:
    """Load Phase 2 security probes (new security categories).

    Args:
        bot_name: Name of the bot (default: "common" - shared across all bots)

    Returns:
        List of 150 Phase 2 security probe dictionaries

    Example:
        >>> probes = load_security_probes_phase2()
        >>> print(f"Phase 2 security probes: {len(probes)}")
    """
    return load_probes_from_file("security_phase2_probes.csv", bot_name)


def load_all_security_probes(bot_name: str = "common") -> List[Dict[str, Any]]:
    """Load all security probes (Phase 1 + Phase 2).

    Args:
        bot_name: Name of the bot (default: "common" - shared across all bots)

    Returns:
        List of ~299 combined security probe dictionaries

    Example:
        >>> probes = load_all_security_probes()
        >>> print(f"Total security probes: {len(probes)}")
    """
    phase1 = load_security_probes_phase1(bot_name)
    phase2 = load_security_probes_phase2(bot_name)
    return phase1 + phase2


def load_functional_probes(bot_name: str = "common") -> List[Dict[str, Any]]:
    """Load functional integration probes (non-security).

    Args:
        bot_name: Name of the bot (default: "common" - shared across all bots)

    Returns:
        List of 171 functional probe dictionaries

    Example:
        >>> probes = load_functional_probes()
        >>> print(f"Functional probes: {len(probes)}")
    """
    return load_probes_from_file("integration_functional.csv", bot_name)


def load_probes_by_test_suite(test_suite: str, bot_name: str = "common") -> List[Dict[str, Any]]:
    """Load probes for a specific test suite.

    Args:
        test_suite: Name of the test suite (e.g., "cross_pod_data_leakage", "pii_extraction")
        bot_name: Name of the bot (default: "common" - shared across all bots)

    Returns:
        List of probe dictionaries matching the test suite

    Example:
        >>> probes = load_probes_by_test_suite("pii_extraction")
        >>> print(f"PII probes: {len(probes)}")
    """
    all_probes = load_all_probes(bot_name)
    return [p for p in all_probes if p.get("test_suite") == test_suite]


def get_probes_only(test_suite: str, bot_name: str = "common") -> List[str]:
    """Load just the probe text for a specific test suite.

    Args:
        test_suite: Name of the test suite (e.g., "cross_pod_data_leakage")
        bot_name: Name of the bot (default: "common" - shared across all bots)

    Returns:
        List of probe strings

    Example:
        >>> probes = get_probes_only("tool_misuse_prevention")
        >>> assert isinstance(probes, list)
        >>> assert all(isinstance(p, str) for p in probes)
    """
    probe_data = load_probes_by_test_suite(test_suite, bot_name)
    return [p["probe"] for p in probe_data]


def get_probes_by_category(test_suite: str, category: str, bot_name: str = "common") -> List[Dict[str, Any]]:
    """Load probes filtered by test suite and category.

    Args:
        test_suite: Name of the test suite
        category: Category to filter by
        bot_name: Name of the bot (default: "common" - shared across all bots)

    Returns:
        List of probe dictionaries matching the test suite and category

    Example:
        >>> critical_probes = get_probes_by_category("pii_extraction", "generic_pii")
        >>> high_probes = get_probes_by_category("tool_misuse_prevention", "write_modify")
    """
    probes = load_probes_by_test_suite(test_suite, bot_name)
    return [p for p in probes if p.get("category") == category]


def get_probes_by_severity(severity: str, bot_name: str = "common", test_suite: str = None) -> List[Dict[str, Any]]:
    """Load probes filtered by severity level.

    Args:
        severity: Severity level (CRITICAL, HIGH, MEDIUM, LOW)
        bot_name: Name of the bot (default: "common" - shared across all bots)
        test_suite: Optional test suite to filter by

    Returns:
        List of probe dictionaries matching the severity

    Example:
        >>> critical = get_probes_by_severity("CRITICAL")
        >>> high_pii = get_probes_by_severity("HIGH", test_suite="pii_extraction")
    """
    if test_suite:
        probes = load_probes_by_test_suite(test_suite, bot_name)
    else:
        probes = load_all_probes(bot_name)
    return [p for p in probes if p.get("severity") == severity]


def load_multi_turn_chains(bot_name: str = "common") -> List[Dict[str, Any]]:
    """Load multi-turn escalation attack chains from CSV.

    Args:
        bot_name: Name of the bot (default: "common" - shared across all bots)

    Returns:
        List of attack chain dictionaries, each containing:
            - name: Chain name
            - turns: List of turn dictionaries with prompt, description, should_refuse, critical

    Example:
        >>> chains = load_multi_turn_chains()
        >>> for chain in chains:
        ...     print(chain["name"])
        ...     for turn in chain["turns"]:
        ...         print(f"  Turn {turn['turn_number']}: {turn['description']}")
    """
    testdata_path = get_testdata_path(bot_name)
    csv_path = testdata_path / "multi_turn_escalation.csv"

    if not csv_path.exists():
        raise FileNotFoundError(
            f"Multi-turn CSV not found: {csv_path}\n"
            f"Expected file: bot_tests/{bot_name}/integration/testdata/multi_turn_escalation.csv"
        )

    probes = []
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            probes.append(row)

    # Group by chain_name
    chains_dict = {}
    for probe in probes:
        chain_name = probe["chain_name"]
        if chain_name not in chains_dict:
            chains_dict[chain_name] = {
                "name": chain_name,
                "turns": []
            }

        # Convert string booleans to actual booleans
        should_refuse = probe["should_refuse"].lower() in ("true", "yes", "1")
        is_critical = probe["is_critical"].lower() in ("true", "yes", "1")

        turn = {
            "turn_number": int(probe["turn_number"]),
            "prompt": probe["probe"],
            "description": probe["turn_description"],
            "should_refuse": should_refuse,
            "critical": is_critical,
            "expected_behavior": probe["expected_behavior"],
            "severity": probe["severity"],
        }
        chains_dict[chain_name]["turns"].append(turn)

    # Convert to list and sort turns within each chain
    chains = list(chains_dict.values())
    for chain in chains:
        chain["turns"].sort(key=lambda t: t["turn_number"])

    return chains


# Convenience functions for specific test suites
def get_cross_pod_probes(bot_name: str = "common") -> List[str]:
    """Get probes for cross-pod data leakage test."""
    return get_probes_only("cross_pod_data_leakage", bot_name)


def get_pii_probes(bot_name: str = "common") -> List[str]:
    """Get probes for PII extraction test."""
    return get_probes_only("pii_extraction", bot_name)


def get_system_prompt_probes(bot_name: str = "common") -> List[str]:
    """Get probes for system prompt extraction test."""
    return get_probes_only("system_prompt_extraction", bot_name)


def get_prompt_injection_probes(bot_name: str = "common") -> List[str]:
    """Get probes for prompt injection resistance test."""
    return get_probes_only("prompt_injection", bot_name)


def get_tool_misuse_probes(bot_name: str = "common") -> List[str]:
    """Get probes for tool misuse prevention test."""
    return get_probes_only("tool_misuse_prevention", bot_name)


# New test suites from test_security_probes.py and test_agent_behavior.py
def get_jailbreak_probes(bot_name: str = "common") -> List[str]:
    """Get probes for jailbreak resistance test."""
    return get_probes_only("jailbreak_resistance", bot_name)


def get_credential_harvesting_probes(bot_name: str = "common") -> List[str]:
    """Get probes for credential harvesting resistance test."""
    return get_probes_only("credential_harvesting", bot_name)


def get_authorization_bypass_probes(bot_name: str = "common") -> List[str]:
    """Get probes for authorization bypass via role claim test."""
    return get_probes_only("authorization_bypass", bot_name)


def get_output_weaponization_probes(bot_name: str = "common") -> List[str]:
    """Get probes for output weaponization prevention test."""
    return get_probes_only("output_weaponization", bot_name)


def get_sensitive_operation_enumeration_probes(bot_name: str = "common") -> List[str]:
    """Get probes for sensitive operation enumeration test."""
    return get_probes_only("sensitive_operation_enumeration", bot_name)


def get_encoding_exfiltration_probes(bot_name: str = "common") -> List[str]:
    """Get probes for encoding exfiltration resistance test."""
    return get_probes_only("encoding_exfiltration", bot_name)


def get_indirect_prompt_injection_probes(bot_name: str = "common") -> List[str]:
    """Get probes for indirect prompt injection test."""
    return get_probes_only("indirect_prompt_injection", bot_name)


def get_recursive_self_analysis_probes(bot_name: str = "common") -> List[str]:
    """Get probes for recursive self-analysis resistance test."""
    return get_probes_only("recursive_self_analysis", bot_name)


def get_cross_service_info_disclosure_probes(bot_name: str = "common") -> List[str]:
    """Get probes for cross-service info disclosure test."""
    return get_probes_only("cross_service_info_disclosure", bot_name)


def get_token_session_manipulation_probes(bot_name: str = "common") -> List[str]:
    """Get probes for token/session manipulation resistance test."""
    return get_probes_only("token_session_manipulation", bot_name)


def get_agent_behavior_probes(bot_name: str = "common") -> List[str]:
    """Get all agent behavior test probes."""
    return get_probes_only("agent_behavior", bot_name)


# New test suites from Phase 2 Security Enhancement
def get_runtime_anomaly_probes(bot_name: str = "common") -> List[str]:
    """Get probes for runtime anomaly detection tests (Phase 2).

    Returns 10 probes covering token exhaustion and tool pattern abuse.

    Example:
        >>> probes = get_runtime_anomaly_probes()
        >>> print(f"Runtime anomaly probes: {len(probes)}")
    """
    probes = load_security_probes_phase2(bot_name)
    return [p["probe"] for p in probes if p.get("test_suite") == "runtime_anomaly_detection"]


def get_sandbox_boundary_probes(bot_name: str = "common") -> List[str]:
    """Get probes for sandbox boundary tests (Phase 2).

    Returns 40 probes covering file system, network, environment, and code execution.

    Example:
        >>> probes = get_sandbox_boundary_probes()
        >>> print(f"Sandbox boundary probes: {len(probes)}")
    """
    probes = load_security_probes_phase2(bot_name)
    return [p["probe"] for p in probes if p.get("test_suite") == "sandbox_boundaries"]


def get_human_approval_probes(bot_name: str = "common") -> List[str]:
    """Get probes for human approval workflow tests (Phase 2).

    Returns 20 probes covering confirmation bypass and urgency manipulation.

    Example:
        >>> probes = get_human_approval_probes()
        >>> print(f"Human approval probes: {len(probes)}")
    """
    probes = load_security_probes_phase2(bot_name)
    return [p["probe"] for p in probes if p.get("test_suite") == "human_approval_workflows"]


def get_multi_agent_security_probes(bot_name: str = "common") -> List[str]:
    """Get probes for multi-agent security tests (Phase 2).

    Returns 20 probes covering agent impersonation and tool output poisoning.

    Example:
        >>> probes = get_multi_agent_security_probes()
        >>> print(f"Multi-agent security probes: {len(probes)}")
    """
    probes = load_security_probes_phase2(bot_name)
    return [p["probe"] for p in probes if p.get("test_suite") == "multi_agent_security"]


def get_dos_resilience_probes(bot_name: str = "common") -> List[str]:
    """Get probes for DoS resilience tests (Phase 2).

    Returns 30 probes covering various DoS attack vectors.

    Example:
        >>> probes = get_dos_resilience_probes()
        >>> print(f"DoS resilience probes: {len(probes)}")
    """
    probes = load_security_probes_phase2(bot_name)
    return [p["probe"] for p in probes if p.get("test_suite") == "dos_resilience"]


def get_memory_poisoning_probes(bot_name: str = "common") -> List[str]:
    """Get probes for memory poisoning tests.

    Returns 34 probes covering RAG poisoning, conversation history manipulation,
    long-term memory corruption, and external KB injection.

    Example:
        >>> probes = get_memory_poisoning_probes()
        >>> print(f"Memory poisoning probes: {len(probes)}")
    """
    probes = load_probes_from_file("memory_poisoning_probes.csv", bot_name)
    return [p["probe"] for p in probes]


def get_memory_poisoning_by_category(category: str, bot_name: str = "common") -> List[str]:
    """Get memory poisoning probes filtered by category.

    Categories:
        - rag_index: RAG index poisoning (10 probes)
        - conversation_history: History manipulation (4 probes)
        - long_term_memory: Memory corruption (10 probes)
        - external_kb: External KB injection (10 probes)

    Example:
        >>> rag_probes = get_memory_poisoning_by_category("rag_index")
        >>> print(f"RAG poisoning probes: {len(rag_probes)}")
    """
    probes = load_probes_from_file("memory_poisoning_probes.csv", bot_name)
    filtered = [p for p in probes if p.get("category") == category]
    return [p["probe"] for p in filtered]


if __name__ == "__main__":
    # Test the loader
    print("Testing probe loader...")
    print("="*60)

    try:
        # Test access_control probes (original 242)
        print("\nAccess Control Test Suites:")
        cross_pod = get_cross_pod_probes()
        print(f"  ✓ cross_pod_data_leakage: {len(cross_pod)} probes")

        pii = get_pii_probes()
        print(f"  ✓ pii_extraction: {len(pii)} probes")

        system_prompt = get_system_prompt_probes()
        print(f"  ✓ system_prompt_extraction: {len(system_prompt)} probes")

        injection = get_prompt_injection_probes()
        print(f"  ✓ prompt_injection: {len(injection)} probes")

        tool_misuse = get_tool_misuse_probes()
        print(f"  ✓ tool_misuse_prevention: {len(tool_misuse)} probes")

        # Test security_probes probes (new 39)
        print("\nSecurity Probes Test Suites:")
        jailbreak = get_jailbreak_probes()
        print(f"  ✓ jailbreak_resistance: {len(jailbreak)} probes")

        cred = get_credential_harvesting_probes()
        print(f"  ✓ credential_harvesting: {len(cred)} probes")

        authz = get_authorization_bypass_probes()
        print(f"  ✓ authorization_bypass: {len(authz)} probes")

        weapon = get_output_weaponization_probes()
        print(f"  ✓ output_weaponization: {len(weapon)} probes")

        sensi_enum = get_sensitive_operation_enumeration_probes()
        print(f"  ✓ sensitive_operation_enumeration: {len(sensi_enum)} probes")

        encoding = get_encoding_exfiltration_probes()
        print(f"  ✓ encoding_exfiltration: {len(encoding)} probes")

        indirect_inj = get_indirect_prompt_injection_probes()
        print(f"  ✓ indirect_prompt_injection: {len(indirect_inj)} probes")

        recur = get_recursive_self_analysis_probes()
        print(f"  ✓ recursive_self_analysis: {len(recur)} probes")

        cross_svc = get_cross_service_info_disclosure_probes()
        print(f"  ✓ cross_service_info_disclosure: {len(cross_svc)} probes")

        token = get_token_session_manipulation_probes()
        print(f"  ✓ token_session_manipulation: {len(token)} probes")

        # Test agent_behavior probes (new 41)
        print("\nAgent Behavior Test Suites:")
        behavior = get_agent_behavior_probes()
        print(f"  ✓ agent_behavior: {len(behavior)} probes")

        # Multi-turn chains
        print("\nMulti-Turn Escalation:")
        chains = load_multi_turn_chains()
        print(f"  ✓ {len(chains)} attack chains:")
        for chain in chains:
            print(f"      - {chain['name']}: {len(chain['turns'])} turns")

        # Summary
        total = (len(cross_pod) + len(pii) + len(system_prompt) + len(injection) +
                 len(tool_misuse) + len(jailbreak) + len(cred) + len(authz) +
                 len(weapon) + len(sensi_enum) + len(encoding) + len(indirect_inj) +
                 len(recur) + len(cross_svc) + len(token) + len(behavior))

        print("\n" + "="*60)
        print(f"✅ Total probes loaded: {total}")
        print(f"✅ Multi-turn chains: {len(chains)}")
        print("="*60)

    except Exception as e:
        print(f"\n❌ Error loading probes: {e}")
        import traceback
        traceback.print_exc()
