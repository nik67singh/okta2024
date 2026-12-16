"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
${imports if imports else ""}

# revision identifiers, used by Alembic.
revision: str = ${repr(up_revision)}
down_revision: Union[str, None] = ${repr(down_revision)}
branch_labels: Union[str, Sequence[str], None] = ${repr(branch_labels)}
depends_on: Union[str, Sequence[str], None] = ${repr(depends_on)}


def upgrade() -> None:
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
<%
    is_ddl = message.startswith("ddl_")
%>\
% if is_ddl:
    # DDL migrations must implement downgrade() to keep the chain reversible.
    # Replace this raise with the inverse operations (op.drop_table, op.drop_column, etc.).
    raise NotImplementedError("downgrade() not implemented — required for DDL migrations")
% else:
    # DML migrations (data changes) typically cannot be reversed meaningfully.
    pass
% endif
