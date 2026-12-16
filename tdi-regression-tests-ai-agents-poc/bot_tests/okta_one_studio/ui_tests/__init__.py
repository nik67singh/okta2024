"""Okta One Studio — Playwright UI tests.

test_expert_agents_list.py     — the P0 "listing loads" check. Runs on the hourly
                                 Dev/UAT canary and the ArgoCD post-deploy gate
                                 (marker: ``canary``).
test_expert_agents_inventory.py — pages through the whole listing and verifies every
                                 expert agent is rendered against the total the UI
                                 reports for itself (marker: ``regression``).
"""
