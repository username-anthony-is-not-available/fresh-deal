"""add_savr_parity_schema

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-11-25 20:46:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create new SAVR-parity tables
    op.create_table(
        "shoppinglist",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=True),
        sa.Column("guest_session_token", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("selected_store_ids", sa.JSON(), nullable=False),
        sa.Column("checkout_links_cache", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_shoppinglist_owner_id", "shoppinglist", ["owner_id"], unique=False)
    op.create_index("ix_shoppinglist_guest_session_token", "shoppinglist", ["guest_session_token"], unique=False)
    op.create_index("ix_shoppinglist_is_archived", "shoppinglist", ["is_archived"], unique=False)
    op.create_index("ix_shoppinglist_owner_archived", "shoppinglist", ["owner_id", "is_archived"], unique=False)

    op.create_table(
        "shoppinglistitem",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("list_id", sa.Integer(), nullable=False),
        sa.Column("raw_text", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("normalized_name", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False, server_default=sa.text("1.0")),
        sa.Column("unit", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default="ea"),
        sa.Column("aisle_category", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default="Grocery"),
        sa.Column("is_checked", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("selected_sku_by_store", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["list_id"], ["shoppinglist.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_shoppinglistitem_list_id", "shoppinglistitem", ["list_id"], unique=False)
    op.create_index("ix_shoppinglistitem_normalized_name", "shoppinglistitem", ["normalized_name"], unique=False)
    op.create_index("ix_shoppinglistitem_aisle_category", "shoppinglistitem", ["aisle_category"], unique=False)
    op.create_index("ix_shoppinglistitem_list_aisle", "shoppinglistitem", ["list_id", "aisle_category", "is_checked"], unique=False)

    op.create_table(
        "shoppinglistcollaborator",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("list_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("role", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default="editor"),
        sa.Column("invite_token", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("accepted_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["list_id"], ["shoppinglist.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invite_token"),
    )
    op.create_index("ix_shoppinglistcollaborator_list_id", "shoppinglistcollaborator", ["list_id"], unique=False)
    op.create_index("ix_shoppinglistcollaborator_user_id", "shoppinglistcollaborator", ["user_id"], unique=False)
    op.create_index("ix_shoppinglistcollaborator_invite_token", "shoppinglistcollaborator", ["invite_token"], unique=True)

    op.create_table(
        "savingsledger",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("guest_session_token", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("list_id", sa.Integer(), nullable=True),
        sa.Column("chosen_store_id", sa.Integer(), nullable=False),
        sa.Column("cheapest_total", sa.Float(), nullable=False),
        sa.Column("average_or_max_total", sa.Float(), nullable=False),
        sa.Column("saved_amount", sa.Float(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["chosen_store_id"], ["store.id"]),
        sa.ForeignKeyConstraint(["list_id"], ["shoppinglist.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_savingsledger_user_id", "savingsledger", ["user_id"], unique=False)
    op.create_index("ix_savingsledger_guest_session_token", "savingsledger", ["guest_session_token"], unique=False)
    op.create_index("ix_savingsledger_list_id", "savingsledger", ["list_id"], unique=False)
    op.create_index("ix_savingsledger_recorded_at", "savingsledger", ["recorded_at"], unique=False)

    # 2. Alter existing tables with batch mode for SQLite + Postgres compatibility
    with op.batch_alter_table("user", schema=None) as batch_op:
        batch_op.add_column(sa.Column("preferred_brands_json", sqlmodel.sql.sqltypes.AutoString(), nullable=True, server_default="[]"))
        batch_op.add_column(sa.Column("avoided_brands_json", sqlmodel.sql.sqltypes.AutoString(), nullable=True, server_default="[]"))
        batch_op.add_column(sa.Column("ui_language", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default="en"))
        batch_op.add_column(sa.Column("assistant_language", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default="en"))
        batch_op.add_column(sa.Column("total_saved_cents", sa.Integer(), nullable=False, server_default=sa.text("0")))

    with op.batch_alter_table("store", schema=None) as batch_op:
        batch_op.add_column(sa.Column("latitude", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("longitude", sa.Float(), nullable=True))

    with op.batch_alter_table("product", schema=None) as batch_op:
        batch_op.add_column(sa.Column("brand", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.add_column(sa.Column("upc", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.add_column(sa.Column("aisle_category", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.create_index("ix_product_brand", ["brand"], unique=False)
        batch_op.create_index("ix_product_upc", ["upc"], unique=False)
        batch_op.create_index("ix_product_aisle_category", ["aisle_category"], unique=False)

    with op.batch_alter_table("deal", schema=None) as batch_op:
        batch_op.add_column(sa.Column("price_type", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default="flyer"))
        batch_op.add_column(sa.Column("package_size_value", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("package_size_unit", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.add_column(sa.Column("unit_price_per_100", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("brand", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.add_column(sa.Column("upc", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.add_column(sa.Column("aisle_category", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.create_index("ix_deal_price_type", ["price_type"], unique=False)
        batch_op.create_index("ix_deal_unit_price_per_100", ["unit_price_per_100"], unique=False)
        batch_op.create_index("ix_deal_brand", ["brand"], unique=False)
        batch_op.create_index("ix_deal_upc", ["upc"], unique=False)
        batch_op.create_index("ix_deal_aisle_category", ["aisle_category"], unique=False)
        batch_op.create_index("ix_deal_store_pricetype_unitprice", ["store_id", "price_type", "unit_price_per_100"], unique=False)

    with op.batch_alter_table("feedback", schema=None) as batch_op:
        batch_op.alter_column("user_id", existing_type=sa.Integer(), nullable=True)
        batch_op.alter_column("rating", existing_type=sa.Integer(), nullable=True)
        batch_op.add_column(sa.Column("guest_session_token", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.add_column(sa.Column("deal_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("list_item_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("issue_type", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.create_foreign_key("fk_feedback_deal_id", "deal", ["deal_id"], ["id"])
        batch_op.create_foreign_key("fk_feedback_list_item_id", "shoppinglistitem", ["list_item_id"], ["id"], ondelete="SET NULL")
        batch_op.create_index("ix_feedback_user_id", ["user_id"], unique=False)
        batch_op.create_index("ix_feedback_guest_session_token", ["guest_session_token"], unique=False)
        batch_op.create_index("ix_feedback_deal_id", ["deal_id"], unique=False)
        batch_op.create_index("ix_feedback_list_item_id", ["list_item_id"], unique=False)
        batch_op.create_index("ix_feedback_issue_type", ["issue_type"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("feedback", schema=None) as batch_op:
        batch_op.drop_index("ix_feedback_issue_type")
        batch_op.drop_index("ix_feedback_list_item_id")
        batch_op.drop_index("ix_feedback_deal_id")
        batch_op.drop_index("ix_feedback_guest_session_token")
        batch_op.drop_index("ix_feedback_user_id")
        batch_op.drop_constraint("fk_feedback_list_item_id", type_="foreignkey")
        batch_op.drop_constraint("fk_feedback_deal_id", type_="foreignkey")
        batch_op.drop_column("issue_type")
        batch_op.drop_column("list_item_id")
        batch_op.drop_column("deal_id")
        batch_op.drop_column("guest_session_token")
        batch_op.alter_column("rating", existing_type=sa.Integer(), nullable=False)
        batch_op.alter_column("user_id", existing_type=sa.Integer(), nullable=False)

    with op.batch_alter_table("deal", schema=None) as batch_op:
        batch_op.drop_index("ix_deal_store_pricetype_unitprice")
        batch_op.drop_index("ix_deal_aisle_category")
        batch_op.drop_index("ix_deal_upc")
        batch_op.drop_index("ix_deal_brand")
        batch_op.drop_index("ix_deal_unit_price_per_100")
        batch_op.drop_index("ix_deal_price_type")
        batch_op.drop_column("aisle_category")
        batch_op.drop_column("upc")
        batch_op.drop_column("brand")
        batch_op.drop_column("unit_price_per_100")
        batch_op.drop_column("package_size_unit")
        batch_op.drop_column("package_size_value")
        batch_op.drop_column("price_type")

    with op.batch_alter_table("product", schema=None) as batch_op:
        batch_op.drop_index("ix_product_aisle_category")
        batch_op.drop_index("ix_product_upc")
        batch_op.drop_index("ix_product_brand")
        batch_op.drop_column("aisle_category")
        batch_op.drop_column("upc")
        batch_op.drop_column("brand")

    with op.batch_alter_table("store", schema=None) as batch_op:
        batch_op.drop_column("longitude")
        batch_op.drop_column("latitude")

    with op.batch_alter_table("user", schema=None) as batch_op:
        batch_op.drop_column("total_saved_cents")
        batch_op.drop_column("assistant_language")
        batch_op.drop_column("ui_language")
        batch_op.drop_column("avoided_brands_json")
        batch_op.drop_column("preferred_brands_json")

    op.drop_index("ix_savingsledger_recorded_at", table_name="savingsledger")
    op.drop_index("ix_savingsledger_list_id", table_name="savingsledger")
    op.drop_index("ix_savingsledger_guest_session_token", table_name="savingsledger")
    op.drop_index("ix_savingsledger_user_id", table_name="savingsledger")
    op.drop_table("savingsledger")

    op.drop_index("ix_shoppinglistcollaborator_invite_token", table_name="shoppinglistcollaborator")
    op.drop_index("ix_shoppinglistcollaborator_user_id", table_name="shoppinglistcollaborator")
    op.drop_index("ix_shoppinglistcollaborator_list_id", table_name="shoppinglistcollaborator")
    op.drop_table("shoppinglistcollaborator")

    op.drop_index("ix_shoppinglistitem_list_aisle", table_name="shoppinglistitem")
    op.drop_index("ix_shoppinglistitem_aisle_category", table_name="shoppinglistitem")
    op.drop_index("ix_shoppinglistitem_normalized_name", table_name="shoppinglistitem")
    op.drop_index("ix_shoppinglistitem_list_id", table_name="shoppinglistitem")
    op.drop_table("shoppinglistitem")

    op.drop_index("ix_shoppinglist_owner_archived", table_name="shoppinglist")
    op.drop_index("ix_shoppinglist_is_archived", table_name="shoppinglist")
    op.drop_index("ix_shoppinglist_guest_session_token", table_name="shoppinglist")
    op.drop_index("ix_shoppinglist_owner_id", table_name="shoppinglist")
    op.drop_table("shoppinglist")
