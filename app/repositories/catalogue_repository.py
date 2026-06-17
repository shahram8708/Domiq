"""Catalogue repository for DOMIQ platform."""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import case, or_

from app.extensions import db
from app.models.material import Material
from app.models.material_category import MaterialCategory
from app.models.package_tier import PackageTier
from app.models.pricing_rule import PricingRule


class CatalogueRepository:
    """Repository for catalogue database operations."""

    def get_all_active_categories(self, include_inactive: bool = False) -> List[MaterialCategory]:
        """Get all material categories ordered by sort_order.

        Args:
            include_inactive: If True, include inactive categories.

        Returns:
            List of MaterialCategory instances.
        """
        query = MaterialCategory.query
        if not include_inactive:
            query = query.filter_by(is_active=True)
        return query.order_by(MaterialCategory.sort_order.asc(), MaterialCategory.name.asc()).all()

    def get_category_by_id(self, category_id: str) -> Optional[MaterialCategory]:
        """Get a category by ID.

        Args:
            category_id: The category's ID.

        Returns:
            The MaterialCategory instance or None.
        """
        return MaterialCategory.query.filter_by(id=category_id).first()

    def get_category_by_name(self, name: str) -> Optional[MaterialCategory]:
        """Get a category by name (case-insensitive).

        Args:
            name: The category name to look up.

        Returns:
            The MaterialCategory instance or None.
        """
        from sqlalchemy import func
        return MaterialCategory.query.filter(func.lower(MaterialCategory.name) == name.lower()).first()

    def create_category(
        self,
        name: str,
        description: Optional[str],
        parent_id: Optional[str],
        sort_order: int,
    ) -> MaterialCategory:
        """Create and flush a new material category.

        Args:
            name: Category name.
            description: Optional description.
            parent_id: Optional parent category ID.
            sort_order: Display sort order.

        Returns:
            The created MaterialCategory instance.
        """
        category = MaterialCategory(
            name=name,
            description=description,
            parent_id=parent_id,
            sort_order=sort_order,
        )
        db.session.add(category)
        db.session.flush()
        return category

    def update_category(self, category: MaterialCategory, **kwargs) -> MaterialCategory:
        """Update category attributes.

        Args:
            category: The MaterialCategory instance.
            **kwargs: Attribute key-value pairs to update.

        Returns:
            The updated MaterialCategory instance.
        """
        for key, value in kwargs.items():
            setattr(category, key, value)
        db.session.flush()
        return category

    def get_all_active_materials(
        self,
        category_id: Optional[str],
        is_active: bool = True,
        page: int = 1,
        per_page: int = 50,
    ) -> Tuple[List[Material], int]:
        """Get active materials with optional category filter and pagination.

        Args:
            category_id: Optional category ID filter.
            is_active: If True, only return active materials.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (materials list, total count).
        """
        query = Material.query.join(MaterialCategory, Material.category_id == MaterialCategory.id)
        if is_active:
            query = query.filter(Material.is_active.is_(True))
        if category_id:
            query = query.filter(Material.category_id == category_id)
        query = query.order_by(MaterialCategory.sort_order.asc(), Material.name.asc())
        total = query.count()
        materials = query.offset((page - 1) * per_page).limit(per_page).all()
        return materials, total

    def get_material_by_id(self, material_id: str) -> Optional[Material]:
        """Get a material by ID.

        Args:
            material_id: The material's ID.

        Returns:
            The Material instance or None.
        """
        return Material.query.filter_by(id=material_id).first()

    def get_material_by_code(self, code: str) -> Optional[Material]:
        """Get a material by code (case-insensitive).

        Args:
            code: The material code to look up.

        Returns:
            The Material instance or None.
        """
        from sqlalchemy import func
        return Material.query.filter(func.lower(Material.code) == code.lower()).first()

    def create_material(
        self,
        category_id: str,
        name: str,
        code: str,
        description: Optional[str],
        unit: str,
        attributes: dict,
    ) -> Material:
        """Create and flush a new material.

        Args:
            category_id: The category's ID.
            name: Material name.
            code: Unique material code.
            description: Optional description.
            unit: Measurement unit.
            attributes: JSON attributes dict.

        Returns:
            The created Material instance.
        """
        material = Material(
            category_id=category_id,
            name=name,
            code=code.upper(),
            description=description,
            unit=unit,
            attributes=attributes or {},
            is_active=True,
        )
        db.session.add(material)
        db.session.flush()
        return material

    def update_material(self, material: Material, **kwargs) -> Material:
        """Update material attributes.

        Args:
            material: The Material instance.
            **kwargs: Attribute key-value pairs to update.

        Returns:
            The updated Material instance.
        """
        for key, value in kwargs.items():
            setattr(material, key, value)
        material.updated_at = datetime.utcnow()
        db.session.flush()
        return material

    def get_all_active_package_tiers(self) -> List[PackageTier]:
        """Get all active package tiers ordered by sort_order.

        Returns:
            List of PackageTier instances.
        """
        return PackageTier.query.filter_by(is_active=True).order_by(PackageTier.sort_order.asc()).all()

    def get_package_tier_by_id(self, tier_id: str) -> Optional[PackageTier]:
        """Get a package tier by ID.

        Args:
            tier_id: The tier's ID.

        Returns:
            The PackageTier instance or None.
        """
        return PackageTier.query.filter_by(id=tier_id).first()

    def get_package_tier_by_slug(self, slug: str) -> Optional[PackageTier]:
        """Get a package tier by slug.

        Args:
            slug: The tier slug.

        Returns:
            The PackageTier instance or None.
        """
        return PackageTier.query.filter_by(slug=slug).first()

    def get_package_tier_by_name(self, name: str) -> Optional[PackageTier]:
        """Get a package tier by name (case-insensitive).

        Args:
            name: The tier name.

        Returns:
            The PackageTier instance or None.
        """
        from sqlalchemy import func
        return PackageTier.query.filter(func.lower(PackageTier.name) == name.lower()).first()

    def create_package_tier(
        self,
        name: str,
        slug: str,
        description: str,
        sort_order: int,
    ) -> PackageTier:
        """Create and flush a new package tier.

        Args:
            name: Tier name.
            slug: URL-safe slug.
            description: Tier description.
            sort_order: Display order.

        Returns:
            The created PackageTier instance.
        """
        tier = PackageTier(
            name=name,
            slug=slug,
            description=description,
            sort_order=sort_order,
        )
        db.session.add(tier)
        db.session.flush()
        return tier

    def resolve_pricing_rule(
        self,
        package_tier_id: str,
        room_type: str,
        cost_type: str,
        as_of_date: Optional[date] = None,
    ) -> Optional[PricingRule]:
        """Execute the canonical quotation engine pricing rule query.

        Args:
            package_tier_id: The package tier's ID.
            room_type: The room type string.
            cost_type: The cost type string.
            as_of_date: The date to check pricing against (default today).

        Returns:
            The most specific active PricingRule or None.
        """
        check_date = as_of_date or date.today()
        query = PricingRule.query.filter(
            PricingRule.package_tier_id == package_tier_id,
            or_(PricingRule.room_type == room_type, PricingRule.room_type.is_(None)),
            PricingRule.cost_type == cost_type,
            PricingRule.effective_from <= check_date,
            or_(PricingRule.effective_until.is_(None), PricingRule.effective_until >= check_date),
        ).order_by(
            PricingRule.effective_from.desc(),
            case((PricingRule.room_type.isnot(None), 0), else_=1).asc(),
        )
        return query.first()

    def get_pricing_rules_for_tier(
        self, package_tier_id: str, as_of_date: Optional[date] = None
    ) -> List[PricingRule]:
        """Get all active pricing rules for a package tier.

        Args:
            package_tier_id: The package tier's ID.
            as_of_date: The date to check against (default today).

        Returns:
            List of active PricingRule instances.
        """
        check_date = as_of_date or date.today()
        return PricingRule.query.filter(
            PricingRule.package_tier_id == package_tier_id,
            PricingRule.effective_from <= check_date,
            or_(PricingRule.effective_until.is_(None), PricingRule.effective_until >= check_date),
        ).all()

    def create_pricing_rule(
        self,
        package_tier_id: str,
        room_type: Optional[str],
        material_id: Optional[str],
        cost_type: str,
        unit_price: Decimal,
        effective_from: date,
        effective_until: Optional[date],
        created_by: Optional[str],
    ) -> PricingRule:
        """Create and flush a new pricing rule.

        Args:
            package_tier_id: The package tier's ID.
            room_type: Optional room type.
            material_id: Optional material ID.
            cost_type: The cost type string.
            unit_price: The unit price in SGD.
            effective_from: Start date.
            effective_until: Optional end date.
            created_by: Optional admin user ID.

        Returns:
            The created PricingRule instance.
        """
        rule = PricingRule(
            package_tier_id=package_tier_id,
            room_type=room_type,
            material_id=material_id,
            cost_type=cost_type,
            unit_price=unit_price,
            effective_from=effective_from,
            effective_until=effective_until,
            created_by=created_by,
        )
        db.session.add(rule)
        db.session.flush()
        return rule

    def update_pricing_rule(self, pricing_rule: PricingRule, **kwargs) -> PricingRule:
        """Update pricing rule attributes.

        Args:
            pricing_rule: The PricingRule instance.
            **kwargs: Attribute key-value pairs to update.

        Returns:
            The updated PricingRule instance.
        """
        for key, value in kwargs.items():
            setattr(pricing_rule, key, value)
        pricing_rule.updated_at = datetime.utcnow()
        db.session.flush()
        return pricing_rule

    def get_all_pricing_rules(
        self,
        package_tier_id: Optional[str],
        room_type: Optional[str],
        cost_type: Optional[str],
        is_active_today: bool,
        page: int,
        per_page: int,
    ) -> Tuple[List[PricingRule], int]:
        """List all pricing rules with optional filters and pagination.

        Args:
            package_tier_id: Optional tier filter.
            room_type: Optional room type filter.
            cost_type: Optional cost type filter.
            is_active_today: If True, only return rules active today.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (rules list, total count).
        """
        query = PricingRule.query
        if package_tier_id:
            query = query.filter_by(package_tier_id=package_tier_id)
        if room_type:
            query = query.filter_by(room_type=room_type)
        if cost_type:
            query = query.filter_by(cost_type=cost_type)
        if is_active_today:
            today = date.today()
            query = query.filter(
                PricingRule.effective_from <= today,
                or_(PricingRule.effective_until.is_(None), PricingRule.effective_until >= today),
            )
        query = query.order_by(PricingRule.effective_from.desc())
        total = query.count()
        rules = query.offset((page - 1) * per_page).limit(per_page).all()
        return rules, total

    def count_pricing_rules_for_tier(self, package_tier_id: str) -> int:
        """Count pricing rules for a tier.

        Args:
            package_tier_id: The tier's ID.

        Returns:
            Count of pricing rules.
        """
        return PricingRule.query.filter_by(package_tier_id=package_tier_id).count()
