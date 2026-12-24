"""Runs before any test. Having this file in api/ also lets pytest find the
`shared`, `complaints` and `main` modules no matter which folder you run it from.

Tests must never touch the real database, whatever api/.env says.
"""
import os

os.environ["STORE_MODE"] = "memory"
os.environ["AUTH_MODE"] = "dev"
