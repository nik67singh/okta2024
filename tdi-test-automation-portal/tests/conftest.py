"""Point the portal database at a throwaway SQLite file before tdi_portal.db is
imported, so tests never write to the local tdi_portal.db or a real Postgres."""

import os
import tempfile

os.environ["TDI_DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(prefix="tdi-portal-tests-"), "test.db")
for name in ("TDI_DB_HOST",):
    os.environ.pop(name, None)


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_report_metadata(monkeypatch):
    """Reports have no S3 metadata unless a test gives them some, so the AI
    analysis never makes a real S3 HEAD (or, from its GitHub run, a GitHub call)."""
    from tdi_portal import s3_reports

    monkeypatch.setattr(s3_reports, "metadata", lambda key: {})
