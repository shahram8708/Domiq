"""Quotation engine for DOMIQ platform - pure business logic, no DB writes."""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import List, Optional

import structlog

from app.exceptions import QuotationAssemblyError
from app.models.package_tier import PackageTier
from app.models.pricing_rule import CostType
from app.models.room import Room, RoomStatus

logger = structlog.get_logger(__name__)

ITEM_SORT_ORDER: dict = {
    "base": 0,
    "material": 10,
    "labour": 20,
    "installation": 30,
    "addon": 40,
}


@dataclass
class LineItemAssembly:
    """Data transfer object for a single quotation line item."""

    room_id: str
    room_name: str
    room_type: str
    item_type: str
    description: str
    quantity: Decimal
    unit: Optional[str]
    unit_price: Decimal
    line_total: Decimal
    material_id: Optional[str]
    sort_order: int


@dataclass
class RoomAssembly:
    """Data transfer object for all line items in a single room."""

    room_id: str
    room_name: str
    room_type: str
    line_items: List[LineItemAssembly] = field(default_factory=list)
    room_subtotal: Decimal = Decimal("0.00")


@dataclass
class QuotationAssembly:
    """Data transfer object for the complete quotation assembly."""

    project_id: str
    package_tier_id: str
    package_tier_name: str
    rooms: List[RoomAssembly] = field(default_factory=list)
    all_line_items: List[LineItemAssembly] = field(default_factory=list)
    subtotal: Decimal = Decimal("0.00")
    labour_total: Decimal = Decimal("0.00")
    installation_total: Decimal = Decimal("0.00")
    addons_total: Decimal = Decimal("0.00")
    grand_total: Decimal = Decimal("0.00")
    currency: str = "SGD"
    room_count: int = 0
    line_item_count: int = 0


class QuotationEngine:
    """Pure business logic engine for quotation assembly. No DB writes."""

    def assemble(
        self,
        project_id: str,
        rooms: List[Room],
        package_tier: PackageTier,
    ) -> QuotationAssembly:
        """Assemble a complete quotation from project rooms and package tier.

        Args:
            project_id: The project's ID.
            rooms: List of configured Room instances.
            package_tier: The PackageTier to use for pricing.

        Returns:
            A QuotationAssembly dataclass with all computed values.

        Raises:
            QuotationAssemblyError: If rooms are empty or unconfigured.
        """
        if not rooms:
            raise QuotationAssemblyError(
                "Project has no rooms. Add at least one configured room before generating a quotation."
            )

        for room in rooms:
            if room.status == RoomStatus.draft.value:
                raise QuotationAssemblyError(
                    f"Room '{room.name}' (type: {room.room_type}) is not configured. "
                    "Set at least one design style for every room."
                )

        subtotal = Decimal("0.00")
        labour_total = Decimal("0.00")
        installation_total = Decimal("0.00")
        addons_total = Decimal("0.00")
        rooms_assembled: List[RoomAssembly] = []

        sorted_rooms = sorted(rooms, key=lambda r: r.created_at)

        for room in sorted_rooms:
            room_assembly = self.calculate_room_total(room, package_tier)
            for item in room_assembly.line_items:
                if item.item_type == "base":
                    subtotal += item.line_total
                elif item.item_type == "labour":
                    labour_total += item.line_total
                elif item.item_type == "installation":
                    installation_total += item.line_total
                elif item.item_type == "addon":
                    addons_total += item.line_total
            rooms_assembled.append(room_assembly)

        grand_total = subtotal + labour_total + installation_total + addons_total
        all_items = [item for ra in rooms_assembled for item in ra.line_items]

        assembly = QuotationAssembly(
            project_id=project_id,
            package_tier_id=package_tier.id,
            package_tier_name=package_tier.name,
            rooms=rooms_assembled,
            all_line_items=all_items,
            subtotal=subtotal,
            labour_total=labour_total,
            installation_total=installation_total,
            addons_total=addons_total,
            grand_total=grand_total,
            currency="SGD",
            room_count=len(rooms_assembled),
            line_item_count=len(all_items),
        )

        logger.debug(
            "Quotation assembled",
            project_id=project_id,
            package_tier_id=package_tier.id,
            room_count=assembly.room_count,
            line_item_count=assembly.line_item_count,
            grand_total=str(grand_total),
        )
        return assembly

    def calculate_room_total(self, room: Room, package_tier: PackageTier) -> RoomAssembly:
        """Calculate all line items for a single room.

        Args:
            room: The Room instance to calculate for.
            package_tier: The PackageTier to use for pricing.

        Returns:
            A RoomAssembly with all computed line items.
        """
        line_items: List[LineItemAssembly] = []
        cost_types_ordered = [
            CostType.base,
            CostType.labour,
            CostType.installation,
            CostType.addon,
        ]

        desc_map = {
            "base": f"Base Package — {room.name} ({room.room_type.replace('_', ' ').title()})",
            "labour": f"Labour — {room.name}",
            "installation": f"Installation — {room.name}",
            "addon": f"Add-on Services — {room.name}",
        }

        for cost_type in cost_types_ordered:
            pricing_rule = self.resolve_pricing_rule(
                package_tier.id, room.room_type, cost_type.value
            )
            description = desc_map.get(cost_type.value, f"{cost_type.value.title()} — {room.name}")

            unit_str = getattr(pricing_rule, "unit", None)
            if room.size_sqm is not None and unit_str in ["sqm"]:
                quantity = Decimal(str(room.size_sqm))
            else:
                quantity = Decimal("1.000")

            unit_price = Decimal(str(pricing_rule.unit_price))
            line_total = quantity * unit_price

            line_item = LineItemAssembly(
                room_id=room.id,
                room_name=room.name,
                room_type=room.room_type,
                item_type=cost_type.value,
                description=description,
                quantity=quantity,
                unit=unit_str or "lot",
                unit_price=unit_price,
                line_total=line_total,
                material_id=None,
                sort_order=ITEM_SORT_ORDER.get(cost_type.value, 0),
            )
            line_items.append(line_item)

        room_subtotal = sum(item.line_total for item in line_items)
        return RoomAssembly(
            room_id=room.id,
            room_name=room.name,
            room_type=room.room_type,
            line_items=line_items,
            room_subtotal=room_subtotal,
        )

    def resolve_pricing_rule(self, package_tier_id: str, room_type: str, cost_type: str):
        """Resolve a pricing rule via CatalogueService.

        Args:
            package_tier_id: The package tier's ID.
            room_type: The room type string.
            cost_type: The cost type string.

        Returns:
            The resolved PricingRule instance.

        Raises:
            QuotationAssemblyError: If no matching rule found.
        """
        from app.services.catalogue_service import CatalogueService
        return CatalogueService().resolve_pricing_rule(package_tier_id, room_type, cost_type)
