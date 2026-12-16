"""Utilities for the Okta One Studio UI suite.

preflight_check.py — a fast, browserless "is Studio reachable and is auth working?"
probe, meant to run before the Playwright suite so a broken environment fails in
seconds with a precise reason instead of after every test has timed out.
"""
