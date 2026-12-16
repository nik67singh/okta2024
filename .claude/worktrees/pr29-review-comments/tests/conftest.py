"""Point the portal database at a throwaway SQLite file before tdi_portal.db is
imported, so tests never write to the local tdi_portal.db or a real Postgres."""

import os
import tempfile

os.environ["TDI_DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(prefix="tdi-portal-tests-"), "test.db")
for name in ("TDI_DB_HOST",):
    os.environ.pop(name, None)
