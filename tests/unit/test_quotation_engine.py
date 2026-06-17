"""Unit tests for QuotationEngine."""

import pytest
from decimal import Decimal
from datetime import datetime
from unittest.mock import MagicMock, patch


def make_mock_room(room_id="room-1", room_type="kitchen", name="Test Kitchen",
                   status="configured", size_sqm=None):
    """Create a mock Room object."""
    room = MagicMock()
    room.id = room_id
    room.project_id = "project-1"
    room.room_type = room_type
    room.name = name
    room.status = status
    room.size_sqm = size_sqm
    room.created_at = datetime(2026, 1, 1, 0, 0, 0)
    room.get_styles.return_value = ["modern"]
    return room


def make_mock_tier(tier_id="tier-1", name="Essential"):
    """Create a mock PackageTier object."""
    tier = MagicMock()
    tier.id = tier_id
    tier.name = name
    return tier


def make_mock_pricing_rule(unit_price="3500.00", cost_type="base", room_type="kitchen"):
    """Create a mock PricingRule object."""
    rule = MagicMock()
    rule.unit_price = Decimal(unit_price)
    rule.cost_type = cost_type
    rule.room_type = room_type
    rule.unit = "lot"
    return rule


class TestQuotationEngine:
    """Tests for QuotationEngine."""

    def test_assemble_fails_on_empty_rooms(self, app):
        """assemble raises QuotationAssemblyError when no rooms provided."""
        from app.exceptions import QuotationAssemblyError
        from app.services.quotation_engine import QuotationEngine

        with app.app_context():
            engine = QuotationEngine()
            tier = make_mock_tier()
            with pytest.raises(QuotationAssemblyError, match="no rooms"):
                engine.assemble("project-1", [], tier)

    def test_assemble_fails_on_draft_room(self, app):
        """assemble raises QuotationAssemblyError for unconfigured rooms."""
        from app.exceptions import QuotationAssemblyError
        from app.services.quotation_engine import QuotationEngine

        with app.app_context():
            engine = QuotationEngine()
            tier = make_mock_tier()
            room = make_mock_room(status="draft")
            with pytest.raises(QuotationAssemblyError, match="not configured"):
                engine.assemble("project-1", [room], tier)

    def test_assemble_grand_total_formula(self, app):
        """grand_total equals subtotal + labour + installation + addons."""
        from app.services.quotation_engine import QuotationEngine

        with app.app_context():
            engine = QuotationEngine()
            tier = make_mock_tier()
            room = make_mock_room()

            price_map = {
                "base": Decimal("4500.00"),
                "labour": Decimal("2200.00"),
                "installation": Decimal("800.00"),
                "addon": Decimal("350.00"),
            }

            def mock_resolve(tier_id, room_type, cost_type):
                rule = make_mock_pricing_rule(str(price_map[cost_type]), cost_type, room_type)
                return rule

            with patch.object(engine, "resolve_pricing_rule", side_effect=mock_resolve):
                assembly = engine.assemble("project-1", [room], tier)

            expected_grand = (
                Decimal("4500.00") + Decimal("2200.00") + Decimal("800.00") + Decimal("350.00")
            )
            assert assembly.grand_total == expected_grand
            assert assembly.subtotal == Decimal("4500.00")
            assert assembly.labour_total == Decimal("2200.00")
            assert assembly.installation_total == Decimal("800.00")
            assert assembly.addons_total == Decimal("350.00")

    def test_assemble_single_room_4_line_items(self, app):
        """A single room produces exactly 4 line items."""
        from app.services.quotation_engine import QuotationEngine

        with app.app_context():
            engine = QuotationEngine()
            tier = make_mock_tier()
            room = make_mock_room()

            def mock_resolve(tier_id, room_type, cost_type):
                return make_mock_pricing_rule("1000.00", cost_type, room_type)

            with patch.object(engine, "resolve_pricing_rule", side_effect=mock_resolve):
                assembly = engine.assemble("project-1", [room], tier)

            assert len(assembly.all_line_items) == 4

    def test_assemble_deterministic(self, app):
        """Identical inputs always produce identical outputs."""
        from app.services.quotation_engine import QuotationEngine

        with app.app_context():
            engine = QuotationEngine()
            tier = make_mock_tier()
            room = make_mock_room()

            def mock_resolve(tier_id, room_type, cost_type):
                price_map = {"base": "4500.00", "labour": "2200.00", "installation": "800.00", "addon": "350.00"}
                return make_mock_pricing_rule(price_map[cost_type], cost_type, room_type)

            with patch.object(engine, "resolve_pricing_rule", side_effect=mock_resolve):
                assembly1 = engine.assemble("project-1", [room], tier)
            with patch.object(engine, "resolve_pricing_rule", side_effect=mock_resolve):
                assembly2 = engine.assemble("project-1", [room], tier)

            assert assembly1.grand_total == assembly2.grand_total
            assert assembly1.subtotal == assembly2.subtotal
            assert len(assembly1.all_line_items) == len(assembly2.all_line_items)

    def test_unit_price_snapshotted_correctly(self, app):
        """unit_price in LineItemAssembly matches the PricingRule unit_price."""
        from app.services.quotation_engine import QuotationEngine

        with app.app_context():
            engine = QuotationEngine()
            tier = make_mock_tier()
            room = make_mock_room(room_type="bedroom")
            expected_base = Decimal("3200.00")

            def mock_resolve(tier_id, room_type, cost_type):
                prices = {"base": "3200.00", "labour": "1500.00", "installation": "500.00", "addon": "200.00"}
                return make_mock_pricing_rule(prices[cost_type], cost_type, room_type)

            with patch.object(engine, "resolve_pricing_rule", side_effect=mock_resolve):
                assembly = engine.assemble("project-1", [room], tier)

            base_items = [i for i in assembly.all_line_items if i.item_type == "base"]
            assert len(base_items) == 1
            assert base_items[0].unit_price == expected_base

    def test_line_total_calculation(self, app):
        """line_total equals quantity times unit_price for each item."""
        from app.services.quotation_engine import QuotationEngine

        with app.app_context():
            engine = QuotationEngine()
            tier = make_mock_tier()
            room = make_mock_room()

            def mock_resolve(tier_id, room_type, cost_type):
                return make_mock_pricing_rule("1000.00", cost_type, room_type)

            with patch.object(engine, "resolve_pricing_rule", side_effect=mock_resolve):
                assembly = engine.assemble("project-1", [room], tier)

            for item in assembly.all_line_items:
                assert item.line_total == item.quantity * item.unit_price

    def test_assemble_multi_room_totals_correct(self, app):
        """Three rooms produce correct summed totals."""
        from app.services.quotation_engine import QuotationEngine

        with app.app_context():
            engine = QuotationEngine()
            tier = make_mock_tier()

            rooms = [
                make_mock_room("r1", "kitchen", "Kitchen", "configured"),
                make_mock_room("r2", "bedroom", "Bedroom", "configured"),
                make_mock_room("r3", "living_room", "Living Room", "configured"),
            ]
            rooms[0].created_at = datetime(2026, 1, 1)
            rooms[1].created_at = datetime(2026, 1, 2)
            rooms[2].created_at = datetime(2026, 1, 3)

            def mock_resolve(tier_id, room_type, cost_type):
                return make_mock_pricing_rule("1000.00", cost_type, room_type)

            with patch.object(engine, "resolve_pricing_rule", side_effect=mock_resolve):
                assembly = engine.assemble("project-1", rooms, tier)

            assert assembly.room_count == 3
            assert assembly.line_item_count == 12
            assert assembly.grand_total == Decimal("12000.00")
