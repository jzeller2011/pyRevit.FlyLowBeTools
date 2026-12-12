"""Repo-wide pytest settings.

archive/ holds retired tools kept for reference (see archive/README.md).
Their tests expect the tool back in its live folders, so pytest skips them.
"""
collect_ignore = ["archive"]
