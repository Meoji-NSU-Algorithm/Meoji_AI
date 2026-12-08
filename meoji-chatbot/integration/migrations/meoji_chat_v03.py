"""Store chat data in the team's DB with withdrawal cascades.

Baseline: local Meoji_BE develop, head b8f24d671a90. If the team's migration
head has advanced, rebase down_revision after reviewing the graph.
"""
from alembic import op
import sqlalchemy as sa

revision = 'meoji_chat_v03'
down_revision = 'b8f24d671a90'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('chat_conversations',
        sa.Column('user_id',sa.Integer(),nullable=False),
        sa.Column('version',sa.Integer(),nullable=False),
        sa.Column('state',sa.Text(),nullable=False),
        sa.Column('updated',sa.Double(),nullable=False),
        sa.ForeignKeyConstraint(['user_id'],['user.id'],ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id'))
    op.create_index('ix_chat_conversations_updated','chat_conversations',['updated'])
    op.create_table('chat_exchanges',
        sa.Column('user_id',sa.Integer(),nullable=False),
        sa.Column('request_id',sa.String(80),nullable=False),
        sa.Column('question',sa.Text(),nullable=False),
        sa.Column('response',sa.Text(),nullable=False),
        sa.Column('created',sa.Double(),nullable=False),
        sa.ForeignKeyConstraint(['user_id'],['user.id'],ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id','request_id'))
    op.create_index('ix_chat_exchanges_created','chat_exchanges',['created'])
    op.create_index('ix_chat_exchanges_user_created','chat_exchanges',['user_id','created'])
    op.create_table('chat_limits',
        sa.Column('user_id',sa.Integer(),nullable=False),
        sa.Column('window',sa.Integer()),sa.Column('count',sa.Integer()),
        sa.ForeignKeyConstraint(['user_id'],['user.id'],ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id'))


def downgrade():
    op.drop_table('chat_limits')
    op.drop_table('chat_exchanges')
    op.drop_table('chat_conversations')
