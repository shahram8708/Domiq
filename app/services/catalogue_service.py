"""Catalogue service for DOMIQ platform."""

import json
from datetime import date
from decimal import Decimal
from typing import List, Optional, Tuple

import structlog

from app.exceptions import ConflictError, NotFoundError, QuotationAssemblyError, ValidationError
from app.extensions import db, redis_client
from app.models.material import Material
from app.models.material_category import MaterialCategory
from app.models.package_tier import PackageTier
from app.models.pricing_rule import CostType, PricingRule
from app.models.room import RoomType
from app.repositories.catalogue_repository import CatalogueRepository

logger = structlog.get_logger(__name__)

_catalogue_repo = CatalogueRepository()


class CatalogueService:
    """Service handling catalogue business logic with Redis caching."""

    MATERIALS_CACHE_PREFIX = "catalogue:materials"
    TIERS_CACHE_KEY = "catalogue:package_tiers"
    PRICING_CACHE_PREFIX = "pricing"
    MATERIALS_CACHE_TTL = 3600
    TIERS_CACHE_TTL = 86400
    PRICING_CACHE_TTL = 1800

    def _build_materials_cache_key(self, category_id: Optional[str], tier_id: Optional[str]) -> str:
        return f"{self.MATERIALS_CACHE_PREFIX}:{category_id or 'none'}:{tier_id or 'none'}"

    def _build_pricing_cache_key(self, tier_id: str, room_type: str) -> str:
        return f"{self.PRICING_CACHE_PREFIX}:{tier_id}:{room_type}"

    def get_package_tiers(self, include_inactive: bool = False) -> List[PackageTier]:
        """Get all package tiers with Redis caching.

        Args:
            include_inactive: If True, include inactive tiers.

        Returns:
            List of PackageTier instances.
        """
        tiers = _catalogue_repo.get_all_active_package_tiers()
        return tiers

    def get_package_tier_by_id(self, tier_id: str) -> PackageTier:
        """Get a package tier by ID.

        Args:
            tier_id: The tier's ID.

        Returns:
            The PackageTier instance.

        Raises:
            NotFoundError: If tier not found.
        """
        tier = _catalogue_repo.get_package_tier_by_id(tier_id)
        if not tier:
            raise NotFoundError("Package tier not found.")
        return tier

    def get_package_tier_by_slug(self, slug: str) -> PackageTier:
        """Get a package tier by slug.

        Args:
            slug: The tier slug.

        Returns:
            The PackageTier instance.

        Raises:
            NotFoundError: If tier not found.
        """
        tier = _catalogue_repo.get_package_tier_by_slug(slug)
        if not tier:
            raise NotFoundError("Package tier not found.")
        return tier

    def get_materials(
        self,
        category_id: Optional[str] = None,
        tier_id: Optional[str] = None,
        page: int = 1,
        per_page: int = 50,
    ) -> Tuple[List[Material], int]:
        """Get materials with optional filters and caching.

        Args:
            category_id: Optional category filter.
            tier_id: Optional tier filter (noted but not applied to material listing).
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (materials list, total count).

        Raises:
            NotFoundError: If category not found.
        """
        if category_id:
            cat = _catalogue_repo.get_category_by_id(category_id)
            if not cat:
                raise NotFoundError("Category not found.")

        if tier_id:
            tier = _catalogue_repo.get_package_tier_by_id(tier_id)
            if not tier:
                raise NotFoundError("Package tier not found.")
            logger.info("Tier filter noted but not applied to material listing", tier_id=tier_id)

        return _catalogue_repo.get_all_active_materials(category_id, is_active=True, page=page, per_page=per_page)

    def get_material_by_id(self, material_id: str) -> Material:
        """Get a material by ID.

        Args:
            material_id: The material's ID.

        Returns:
            The Material instance.

        Raises:
            NotFoundError: If material not found or inactive.
        """
        material = _catalogue_repo.get_material_by_id(material_id)
        if not material or not material.is_active:
            raise NotFoundError("Material not found.")
        return material

    def get_category_tree(self) -> List[dict]:
        """Get the full category hierarchy as a tree structure.

        Returns:
            List of top-level category dicts with nested children.
        """
        categories = _catalogue_repo.get_all_active_categories()
        top_level = [c for c in categories if c.parent_id is None]
        tree = []
        for cat in sorted(top_level, key=lambda c: c.sort_order):
            tree.append(cat.to_dict(include_children=True))
        return tree

    def resolve_pricing_rule(
        self,
        package_tier_id: str,
        room_type: str,
        cost_type: str,
        as_of_date: Optional[date] = None,
    ) -> PricingRule:
        """Resolve the active pricing rule for given parameters.

        Args:
            package_tier_id: The package tier's ID.
            room_type: The room type string.
            cost_type: The cost type string.
            as_of_date: Optional date to check against.

        Returns:
            The active PricingRule instance.

        Raises:
            QuotationAssemblyError: If no matching rule found.
        """
        rule = _catalogue_repo.resolve_pricing_rule(package_tier_id, room_type, cost_type, as_of_date)
        if not rule:
            raise QuotationAssemblyError(
                f"No pricing rule found for tier={package_tier_id}, "
                f"room_type={room_type}, cost_type={cost_type}. "
                "Ensure pricing rules are seeded."
            )
        return rule

    def invalidate_materials_cache(self) -> None:
        """Invalidate all materials cache entries."""
        try:
            count = 0
            for key in redis_client.scan_iter(f"{self.MATERIALS_CACHE_PREFIX}:*"):
                redis_client.delete(key)
                count += 1
            redis_client.delete("catalogue:category_tree")
            logger.info("Materials cache invalidated", key_count=count)
        except Exception as exc:
            logger.warning("Failed to invalidate materials cache", error=str(exc))

    def invalidate_pricing_cache(self, tier_id: Optional[str] = None) -> None:
        """Invalidate pricing cache entries.

        Args:
            tier_id: If provided, only invalidate for this tier.
        """
        try:
            pattern = f"{self.PRICING_CACHE_PREFIX}:{tier_id}:*" if tier_id else f"{self.PRICING_CACHE_PREFIX}:*"
            count = 0
            for key in redis_client.scan_iter(pattern):
                redis_client.delete(key)
                count += 1
            logger.info("Pricing cache invalidated", key_count=count, tier_id=tier_id)
        except Exception as exc:
            logger.warning("Failed to invalidate pricing cache", error=str(exc))

    def invalidate_tiers_cache(self) -> None:
        """Invalidate the package tiers cache."""
        try:
            redis_client.delete(self.TIERS_CACHE_KEY)
        except Exception as exc:
            logger.warning("Failed to invalidate tiers cache", error=str(exc))

    def warm_pricing_cache(self) -> dict:
        """Pre-warm the pricing cache for all tier/room_type combinations.

        Returns:
            Dict with counts of warmed combinations.
        """
        tiers = _catalogue_repo.get_all_active_package_tiers()
        room_types = [e.value for e in RoomType]
        combinations_cached = 0

        for tier in tiers:
            rules = _catalogue_repo.get_pricing_rules_for_tier(tier.id)
            for room_type in room_types:
                cache_key = self._build_pricing_cache_key(tier.id, room_type)
                rules_dict = {}
                for cost_type in [e.value for e in CostType]:
                    matching = [
                        r for r in rules
                        if (r.room_type == room_type or r.room_type is None)
                        and r.cost_type == cost_type
                    ]
                    if matching:
                        best = sorted(matching, key=lambda r: r.effective_from, reverse=True)[0]
                        rules_dict[cost_type] = best.to_dict()
                try:
                    redis_client.set(cache_key, json.dumps(rules_dict), ex=self.PRICING_CACHE_TTL)
                    combinations_cached += 1
                except Exception as exc:
                    logger.warning("Failed to cache pricing rules", error=str(exc))

        logger.info(
            "Pricing cache warmed",
            tiers_processed=len(tiers),
            room_types_processed=len(room_types),
            combinations_cached=combinations_cached,
        )
        return {
            "tiers_processed": len(tiers),
            "room_types_processed": len(room_types),
            "combinations_cached": combinations_cached,
        }

    def create_material(
        self,
        category_id: str,
        name: str,
        code: str,
        description: Optional[str],
        unit: str,
        attributes: dict,
        admin_id: str,
    ) -> Material:
        """Create a new material.

        Args:
            category_id: The category's ID.
            name: Material name.
            code: Unique material code.
            description: Optional description.
            unit: Measurement unit.
            attributes: JSON attributes.
            admin_id: The creating admin's ID.

        Returns:
            The created Material instance.

        Raises:
            NotFoundError: If category not found.
            ConflictError: If code already exists.
            ValidationError: If validation fails.
        """
        import re

        cat = _catalogue_repo.get_category_by_id(category_id)
        if not cat or not cat.is_active:
            raise NotFoundError("Material category not found or inactive.")

        existing = _catalogue_repo.get_material_by_code(code)
        if existing:
            raise ConflictError(f"Material code '{code}' is already in use.")

        if not re.match(r"^[A-Z0-9\-]{3,50}$", code.upper()):
            raise ValidationError(
                "Material code must be 3-50 characters, uppercase alphanumeric and hyphens only."
            )

        valid_units = ["sqm", "unit", "lm", "lot", "set", "point"]
        if unit not in valid_units:
            raise ValidationError(f"Invalid unit. Must be one of: {valid_units}")

        try:
            material = _catalogue_repo.create_material(
                category_id=category_id,
                name=name,
                code=code.upper(),
                description=description,
                unit=unit,
                attributes=attributes or {},
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        self.invalidate_materials_cache()
        logger.info("Material created", material_id=material.id, code=material.code, admin_id=admin_id)
        return material

    def update_material(self, material_id: str, admin_id: str, **kwargs) -> Material:
        """Update a material.

        Args:
            material_id: The material's ID.
            admin_id: The updating admin's ID.
            **kwargs: Fields to update.

        Returns:
            The updated Material instance.

        Raises:
            NotFoundError: If material not found.
            ConflictError: If updated code already exists.
        """
        material = _catalogue_repo.get_material_by_id(material_id)
        if not material:
            raise NotFoundError("Material not found.")

        if "code" in kwargs:
            existing = _catalogue_repo.get_material_by_code(kwargs["code"])
            if existing and existing.id != material_id:
                raise ConflictError(f"Material code '{kwargs['code']}' is already in use.")
            kwargs["code"] = kwargs["code"].upper()

        try:
            material = _catalogue_repo.update_material(material, **kwargs)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        self.invalidate_materials_cache()
        return material

    def create_pricing_rule(
        self,
        package_tier_id: str,
        room_type: Optional[str],
        material_id: Optional[str],
        cost_type: str,
        unit_price: Decimal,
        effective_from: date,
        effective_until: Optional[date],
        admin_id: str,
    ) -> PricingRule:
        """Create a new pricing rule.

        Args:
            package_tier_id: The tier's ID.
            room_type: Optional room type.
            material_id: Optional material ID.
            cost_type: The cost type string.
            unit_price: Unit price in SGD.
            effective_from: Start date.
            effective_until: Optional end date.
            admin_id: The creating admin's ID.

        Returns:
            The created PricingRule instance.

        Raises:
            NotFoundError: If tier not found.
            ValidationError: If validation fails.
        """
        tier = _catalogue_repo.get_package_tier_by_id(package_tier_id)
        if not tier:
            raise NotFoundError("Package tier not found.")

        if room_type:
            valid_room_types = [e.value for e in RoomType]
            if room_type not in valid_room_types:
                raise ValidationError(f"Invalid room_type. Must be one of: {valid_room_types}")

        valid_cost_types = [e.value for e in CostType]
        if cost_type not in valid_cost_types:
            raise ValidationError(f"Invalid cost_type. Must be one of: {valid_cost_types}")

        if unit_price <= 0:
            raise ValidationError("Unit price must be greater than 0.")

        if effective_until and effective_until < effective_from:
            raise ValidationError("effective_until must be after effective_from.")

        try:
            rule = _catalogue_repo.create_pricing_rule(
                package_tier_id=package_tier_id,
                room_type=room_type,
                material_id=material_id,
                cost_type=cost_type,
                unit_price=unit_price,
                effective_from=effective_from,
                effective_until=effective_until,
                created_by=admin_id,
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        self.invalidate_pricing_cache(package_tier_id)
        return rule

    def update_pricing_rule(self, rule_id: str, admin_id: str, **kwargs) -> PricingRule:
        """Update a pricing rule.

        Args:
            rule_id: The rule's ID.
            admin_id: The updating admin's ID.
            **kwargs: Fields to update.

        Returns:
            The updated PricingRule instance.

        Raises:
            NotFoundError: If rule not found.
        """
        from app.models.pricing_rule import PricingRule as PricingRuleModel
        rule = PricingRuleModel.query.filter_by(id=rule_id).first()
        if not rule:
            raise NotFoundError("Pricing rule not found.")

        try:
            rule = _catalogue_repo.update_pricing_rule(rule, **kwargs)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        self.invalidate_pricing_cache(rule.package_tier_id)
        return rule

    def create_category(
        self,
        name: str,
        description: Optional[str],
        parent_id: Optional[str],
        sort_order: int,
        admin_id: str,
    ) -> MaterialCategory:
        """Create a new material category.

        Args:
            name: Category name.
            description: Optional description.
            parent_id: Optional parent category ID.
            sort_order: Display sort order.
            admin_id: The creating admin's ID.

        Returns:
            The created MaterialCategory instance.

        Raises:
            NotFoundError: If parent category not found.
            ConflictError: If duplicate name under same parent.
        """
        if parent_id:
            parent = _catalogue_repo.get_category_by_id(parent_id)
            if not parent:
                raise NotFoundError("Parent category not found.")

        existing = _catalogue_repo.get_category_by_name(name)
        if existing and existing.parent_id == parent_id:
            raise ConflictError(f"Category '{name}' already exists under the same parent.")

        try:
            category = _catalogue_repo.create_category(
                name=name,
                description=description,
                parent_id=parent_id,
                sort_order=sort_order,
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        self.invalidate_materials_cache()
        return category

    def update_category(self, category_id: str, admin_id: str, **kwargs) -> MaterialCategory:
        """Update a material category.

        Args:
            category_id: The category's ID.
            admin_id: The updating admin's ID.
            **kwargs: Fields to update.

        Returns:
            The updated MaterialCategory instance.

        Raises:
            NotFoundError: If category not found.
        """
        category = _catalogue_repo.get_category_by_id(category_id)
        if not category:
            raise NotFoundError("Category not found.")

        try:
            category = _catalogue_repo.update_category(category, **kwargs)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        self.invalidate_materials_cache()
        return category
