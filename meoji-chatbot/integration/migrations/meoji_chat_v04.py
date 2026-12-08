from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import MEDIUMTEXT

revision = 'meoji_chat_v04'
down_revision = 'meoji_chat_v03'
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().dialect.name in ('mysql', 'mariadb'):
        op.alter_column('chat_exchanges', 'response', type_=MEDIUMTEXT(),
                        existing_type=sa.Text(), existing_nullable=False)


def downgrade():
    if op.get_bind().dialect.name in ('mysql', 'mariadb'):
        # Refuse a downgrade that would truncate saved conversations.
        if op.get_bind().scalar(sa.text(
            'SELECT COUNT(*) FROM chat_exchanges WHERE OCTET_LENGTH(response) > 65535'
        )):
            raise RuntimeError('Chat responses exceed TEXT capacity')
        op.alter_column('chat_exchanges', 'response', type_=sa.Text(),
                        existing_type=MEDIUMTEXT(), existing_nullable=False)
