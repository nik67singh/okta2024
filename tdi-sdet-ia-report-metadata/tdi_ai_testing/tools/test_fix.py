#!/usr/bin/env python3
"""
Quick test to verify the initialize.py fix works
"""

import asyncio
import sys
import os

# Add repo root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from graph import compiled_graph


async def test_single_query():
    """Test a single query to verify the fix."""
    print("=" * 60)
    print("Testing Initialize Fix")
    print("=" * 60)
    print()

    config = {
        "configurable": {
            "agent_id": "1"
        }
    }

    try:
        print("Invoking agent with query...")
        result = await compiled_graph.ainvoke(
            {"user_query": "What is Okta?"},
            config=config
        )

        print("\n✅ SUCCESS! Query executed without errors")
        print(f"Response length: {len(str(result))}")
        print("\nThe initialize.py bug is FIXED!")
        return True

    except Exception as e:
        print(f"\n❌ FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = asyncio.run(test_single_query())
    sys.exit(0 if success else 1)
