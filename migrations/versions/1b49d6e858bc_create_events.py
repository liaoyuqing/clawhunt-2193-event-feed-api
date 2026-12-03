"""create_events

Revision ID: 1b49d6e858bc
Revises: 
Create Date: 2026-12-04 03:25:03.497672

"""
from alembic import op
import sqlalchemy as sa


revision = '1b49d6e858bc'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Columns mirror app.models.Event; the indexes serve the keyset sort keys.
    op.create_table('events',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('site_id', sa.Uuid(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('cover_url', sa.String(length=500), nullable=False),
    sa.Column('cover_w', sa.Integer(), nullable=False),
    sa.Column('cover_h', sa.Integer(), nullable=False),
    sa.Column('start_at', sa.DateTime(), nullable=False),
    sa.Column('end_at', sa.DateTime(), nullable=False),
    sa.Column('signup_start_at', sa.DateTime(), nullable=False),
    sa.Column('signup_end_at', sa.DateTime(), nullable=False),
    sa.Column('venue_name', sa.String(length=100), nullable=False),
    sa.Column('event_type', sa.String(length=20), nullable=False),
    sa.Column('access_level', sa.String(length=20), nullable=False),
    sa.Column('capacity', sa.Integer(), nullable=False),
    sa.Column('confirmed_count', sa.Integer(), nullable=False),
    sa.Column('waitlist_count', sa.Integer(), nullable=False),
    sa.Column('recap_status', sa.String(length=20), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('published_at', sa.DateTime(), nullable=False),
    sa.Column('organizer_name', sa.String(length=100), nullable=False),
    sa.Column('organizer_phone', sa.String(length=32), nullable=False),
    sa.Column('organizer_email', sa.String(length=120), nullable=False),
    sa.Column('organizer_wechat', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('created_by', sa.String(length=64), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.Column('deleted_at', sa.DateTime(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('events', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_events_end_at'), ['end_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_events_signup_end_at'), ['signup_end_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_events_site_id'), ['site_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_events_start_at'), ['start_at'], unique=False)



def downgrade() -> None:
    with op.batch_alter_table('events', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_events_start_at'))
        batch_op.drop_index(batch_op.f('ix_events_site_id'))
        batch_op.drop_index(batch_op.f('ix_events_signup_end_at'))
        batch_op.drop_index(batch_op.f('ix_events_end_at'))

    op.drop_table('events')
    # ### end Alembic commands ###
