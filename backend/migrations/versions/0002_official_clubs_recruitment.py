"""Official club profile content and recruitment communication tables.

Revision ID: 0002_official_clubs
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa
revision="0002_official_clubs"; down_revision="0001_initial"; branch_labels=None; depends_on=None
def upgrade():
    for col in (
        sa.Column("official_url",sa.String(300),nullable=False,server_default=""),
        sa.Column("image_url",sa.String(600),nullable=False,server_default=""),
        sa.Column("recruitment_info",sa.Text(),nullable=False,server_default=""),
        sa.Column("skills_json",sa.Text(),nullable=False,server_default="[]"),
        sa.Column("benefits_json",sa.Text(),nullable=False,server_default="[]"),
        sa.Column("events_json",sa.Text(),nullable=False,server_default="[]"),
        sa.Column("gallery_json",sa.Text(),nullable=False,server_default="[]"),
        sa.Column("videos_json",sa.Text(),nullable=False,server_default="[]"),
        sa.Column("contacts_json",sa.Text(),nullable=False,server_default="[]"),
        sa.Column("recruitment_open",sa.Boolean(),nullable=False,server_default=sa.false()),
    ): op.add_column("clubs",col)
    op.create_index("ix_clubs_official_url","clubs",["official_url"])
    op.create_table("recruitment_applications",
        sa.Column("id",sa.Integer(),primary_key=True),sa.Column("club_id",sa.Integer(),sa.ForeignKey("clubs.id"),nullable=False),sa.Column("user_id",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),sa.Column("interest_area",sa.String(120),nullable=False),sa.Column("skills",sa.Text(),nullable=False),sa.Column("motivation",sa.Text(),nullable=False),sa.Column("status",sa.String(24),nullable=False,server_default="submitted"),sa.Column("created_at",sa.DateTime(),nullable=False),sa.UniqueConstraint("club_id","user_id",name="uq_recruit_applicant"))
    op.create_table("club_messages",
        sa.Column("id",sa.Integer(),primary_key=True),sa.Column("club_id",sa.Integer(),sa.ForeignKey("clubs.id"),nullable=False),sa.Column("user_id",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),sa.Column("body",sa.String(2000),nullable=False),sa.Column("created_at",sa.DateTime(),nullable=False))
def downgrade():
    op.drop_table("club_messages");op.drop_table("recruitment_applications");op.drop_index("ix_clubs_official_url",table_name="clubs")
    for col in ("recruitment_open","contacts_json","videos_json","gallery_json","events_json","benefits_json","skills_json","recruitment_info","image_url","official_url"):op.drop_column("clubs",col)
