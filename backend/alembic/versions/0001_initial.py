"""Bootstrap the current schema and safely adopt the pre-Alembic database.

On a fresh database this creates every table and constraint from the models.
If the project already has its original tables, create_all leaves them in place;
this revision then adds the new staff organization scope and upgrades timestamps.
"""
from alembic import op
import sqlalchemy as sa

from app.db.models import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "users" in tables and "organizations" in tables:
        user_columns = {column["name"] for column in inspector.get_columns("users")}
        if "organization_id" not in user_columns:
            op.add_column(
                "users",
                sa.Column(
                    "organization_id",
                    sa.Integer(),
                    sa.ForeignKey("organizations.id", ondelete="SET NULL"),
                    nullable=True,
                ),
            )
            organization_rows = bind.execute(
                sa.text("SELECT id FROM organizations ORDER BY id")
            ).fetchall()
            if len(organization_rows) == 1 and bind.dialect.name == "postgresql":
                bind.execute(
                    sa.text(
                        "UPDATE users SET organization_id = :organization_id "
                        "WHERE role::text = 'STAFF'"
                    ),
                    {"organization_id": organization_rows[0][0]},
                )
        indexes = {index["name"] for index in sa.inspect(bind).get_indexes("users")}
        if "ix_users_organization_id" not in indexes:
            op.create_index("ix_users_organization_id", "users", ["organization_id"])

    if bind.dialect.name == "postgresql":
        timestamp_columns = {
            "organizations": ["created_at"],
            "users": ["created_at"],
            "services": ["created_at"],
            "appointments": ["start_time", "end_time", "created_at"],
            "queue_entries": ["joined_at", "called_at", "completed_at"],
        }
        inspector = sa.inspect(bind)
        for table, columns in timestamp_columns.items():
            if table not in inspector.get_table_names():
                continue
            column_types = {
                column["name"]: column["type"]
                for column in inspector.get_columns(table)
            }
            for column in columns:
                old_type = column_types.get(column)
                if isinstance(old_type, sa.DateTime) and not old_type.timezone:
                    op.alter_column(
                        table,
                        column,
                        type_=sa.DateTime(timezone=True),
                        postgresql_using=f'"{column}" AT TIME ZONE \'UTC\'',
                    )

        service_columns = {
            column["name"]: column["type"]
            for column in sa.inspect(bind).get_columns("services")
        } if "services" in sa.inspect(bind).get_table_names() else {}
        price_type = service_columns.get("price")
        if isinstance(price_type, sa.Float):
            op.alter_column(
                "services",
                "price",
                type_=sa.Numeric(10, 2),
                postgresql_using="price::numeric(10,2)",
            )

        inspector = sa.inspect(bind)
        if "queue_entries" in inspector.get_table_names():
            unique_constraints = {
                constraint["name"]
                for constraint in inspector.get_unique_constraints("queue_entries")
            }
            if "uq_queue_service_token" not in unique_constraints:
                duplicates = bind.execute(
                    sa.text(
                        "SELECT 1 FROM queue_entries "
                        "GROUP BY service_id, token_number "
                        "HAVING COUNT(*) > 1 LIMIT 1"
                    )
                ).first()
                if duplicates is None:
                    op.create_unique_constraint(
                        "uq_queue_service_token",
                        "queue_entries",
                        ["service_id", "token_number"],
                    )

        indexes_by_table = {
            table: {index["name"] for index in sa.inspect(bind).get_indexes(table)}
            for table in ("appointments", "queue_entries")
            if table in sa.inspect(bind).get_table_names()
        }
        if "appointments" in indexes_by_table and "ix_appointments_service_status_start" not in indexes_by_table["appointments"]:
            op.create_index(
                "ix_appointments_service_status_start",
                "appointments",
                ["service_id", "status", "start_time"],
            )
        if "queue_entries" in indexes_by_table and "ix_queue_service_status_token" not in indexes_by_table["queue_entries"]:
            op.create_index(
                "ix_queue_service_status_token",
                "queue_entries",
                ["service_id", "status", "token_number"],
            )


def downgrade():
    # Preserve user/customer data. Rolling this baseline back is intentionally
    # a no-op; forward migrations should be used for production schema changes.
    pass
