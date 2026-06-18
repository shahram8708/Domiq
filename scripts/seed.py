"""Database seed script for DOMIQ platform.

Run with:
    python scripts/seed.py

This script is fully idempotent — safe to run multiple times.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import structlog
from flask import Flask

logger = structlog.get_logger(__name__)


def seed_super_admin(app: Flask) -> None:
    """Create the Super Admin user from environment variables."""
    from app.extensions import db
    from app.models.user import User, UserRole
    from app.repositories.user_repository import UserRepository
    import bcrypt
    from datetime import datetime

    with app.app_context():
        db.session.rollback()
        repo = UserRepository()
        if repo.admin_exists():
            logger.info("Super Admin already exists, skipping.")
            return

        admin_email = app.config.get("ADMIN_EMAIL")
        admin_password = app.config.get("ADMIN_PASSWORD")
        admin_name = app.config.get("ADMIN_FULL_NAME", "Platform Administrator")

        if not admin_email or not admin_password:
            logger.error("ADMIN_EMAIL and ADMIN_PASSWORD must be set in .env to create Super Admin.")
            return

        rounds = int(app.config.get("BCRYPT_ROUNDS", 12))
        salt = bcrypt.gensalt(rounds=rounds)
        pwd_hash = bcrypt.hashpw(admin_password.encode(), salt).decode()

        user = User(
            email=admin_email.lower(),
            password_hash=pwd_hash,
            full_name=admin_name,
            role=UserRole.admin.value,
            email_verified=True,
            is_active=True,
            privacy_policy_accepted_at=datetime.utcnow(),
        )
        db.session.add(user)
        db.session.commit()
        logger.info("Super Admin created", email=admin_email)


def seed_package_tiers(app: Flask) -> None:
    """Create the three package tiers."""
    from app.extensions import db
    from app.models.package_tier import PackageTier

    with app.app_context():
        db.session.rollback()
        tiers_data = [
            {
                "name": "Essential",
                "slug": "essential",
                "sort_order": 1,
                "description": "Perfect for first-time homeowners seeking quality renovation within a practical budget. Covers all essential renovation works with carefully selected standard-grade materials and finishes.",
            },
            {
                "name": "Signature",
                "slug": "signature",
                "sort_order": 2,
                "description": "Our most popular package for homeowners who want a balance of premium quality and value. Features upgraded materials, enhanced finishes, and signature design details that elevate your living space.",
            },
            {
                "name": "Prestige",
                "slug": "prestige",
                "sort_order": 3,
                "description": "The ultimate renovation experience for discerning homeowners. Luxury materials, bespoke carpentry, premium fixtures, and meticulous craftsmanship that transforms your home into an exceptional living environment.",
            },
        ]
        created = 0
        for td in tiers_data:
            existing = PackageTier.query.filter_by(slug=td["slug"]).first()
            if not existing:
                tier = PackageTier(**td)
                db.session.add(tier)
                created += 1
        db.session.commit()
        logger.info("Package tiers seeded", created=created)


def seed_material_categories(app: Flask) -> None:
    """Create material categories hierarchy."""
    from app.extensions import db
    from app.models.material_category import MaterialCategory

    with app.app_context():
        db.session.rollback()
        parents_data = [
            {"name": "Flooring", "sort_order": 1, "description": "Floor covering materials for all room types"},
            {"name": "Wall Finishes", "sort_order": 2, "description": "Wall treatment and surface finishing materials"},
            {"name": "Cabinetry & Carpentry", "sort_order": 3, "description": "Custom built-in furniture, cabinets, and storage solutions"},
            {"name": "Lighting", "sort_order": 4, "description": "Lighting fixtures and electrical fittings"},
            {"name": "Sanitary Ware", "sort_order": 5, "description": "Bathroom and vanity fixtures and fittings"},
        ]
        parent_map = {}
        for pd in parents_data:
            existing = MaterialCategory.query.filter_by(name=pd["name"], parent_id=None).first()
            if not existing:
                cat = MaterialCategory(**pd)
                db.session.add(cat)
                db.session.flush()
                parent_map[pd["name"]] = cat
            else:
                parent_map[pd["name"]] = existing
        db.session.commit()

        children_data = [
            ("Flooring", "Vinyl & Laminate Flooring", 1),
            ("Flooring", "Timber & Parquet Flooring", 2),
            ("Flooring", "Marble & Stone Flooring", 3),
            ("Flooring", "Tiles & Ceramic Flooring", 4),
            ("Wall Finishes", "Paint & Emulsion", 1),
            ("Wall Finishes", "Wallpaper & Wall Coverings", 2),
            ("Wall Finishes", "Feature Tiles & Stone Cladding", 3),
            ("Wall Finishes", "Plaster & Skim Coating", 4),
            ("Cabinetry & Carpentry", "Kitchen Cabinets", 1),
            ("Cabinetry & Carpentry", "Wardrobe Systems", 2),
            ("Cabinetry & Carpentry", "Vanity Cabinets", 3),
            ("Cabinetry & Carpentry", "TV Feature Walls", 4),
            ("Lighting", "Ceiling & Downlights", 1),
            ("Lighting", "Pendant & Feature Lights", 2),
            ("Lighting", "LED Strip & Accent Lighting", 3),
            ("Sanitary Ware", "Toilet Bowls & Bidets", 1),
            ("Sanitary Ware", "Basins & Countertops", 2),
            ("Sanitary Ware", "Shower Systems & Screens", 3),
            ("Sanitary Ware", "Bathtubs & Soaking Tubs", 4),
        ]
        created = 0
        for parent_name, child_name, sort_order in children_data:
            parent = parent_map.get(parent_name)
            if not parent:
                continue
            existing = MaterialCategory.query.filter_by(name=child_name, parent_id=parent.id).first()
            if not existing:
                child = MaterialCategory(name=child_name, sort_order=sort_order, parent_id=parent.id)
                db.session.add(child)
                created += 1
        db.session.commit()
        logger.info("Material categories seeded", created=created)


def seed_materials(app: Flask) -> None:
    """Create sample materials."""
    from app.extensions import db
    from app.models.material import Material
    from app.models.material_category import MaterialCategory

    with app.app_context():
        db.session.rollback()

        def get_cat(name):
            return MaterialCategory.query.filter_by(name=name).first()

        materials_data = [
            ("Vinyl & Laminate Flooring", "Standard Vinyl Plank SPC", "FLR-VIN-STD-001", "sqm", {"thickness_mm": 5, "waterproof": True, "brand": "HomePro"}),
            ("Vinyl & Laminate Flooring", "Premium Vinyl Plank SPC Herringbone", "FLR-VIN-PREM-002", "sqm", {"thickness_mm": 6, "pattern": "herringbone", "brand": "Pergo"}),
            ("Vinyl & Laminate Flooring", "Luxury Vinyl Tile LVT Stone Effect", "FLR-VIN-LUX-003", "sqm", {"thickness_mm": 8, "look": "stone", "brand": "Karndean"}),
            ("Timber & Parquet Flooring", "Engineered Timber Oak Natural", "FLR-TIM-OAK-001", "sqm", {"thickness_mm": 15, "species": "oak", "finish": "lacquered"}),
            ("Timber & Parquet Flooring", "Solid Teak Strip Flooring", "FLR-TIM-TEK-002", "sqm", {"thickness_mm": 18, "species": "teak", "finish": "oiled"}),
            ("Timber & Parquet Flooring", "Walnut Herringbone Engineered", "FLR-TIM-WAL-003", "sqm", {"thickness_mm": 15, "species": "walnut", "pattern": "herringbone"}),
            ("Marble & Stone Flooring", "Carrara White Marble Tiles 600x600", "FLR-MRB-CAR-001", "sqm", {"size_mm": "600x600", "finish": "polished", "origin": "Italy"}),
            ("Marble & Stone Flooring", "Calacatta Gold Marble Slab", "FLR-MRB-CAL-002", "sqm", {"thickness_mm": 20, "finish": "honed", "origin": "Italy"}),
            ("Marble & Stone Flooring", "Nero Marquina Black Marble 300x600", "FLR-MRB-NER-003", "sqm", {"size_mm": "300x600", "finish": "polished", "origin": "Spain"}),
            ("Paint & Emulsion", "Interior Emulsion Paint Standard", "WAL-PNT-STD-001", "sqm", {"sheen": "eggshell", "brand": "Nippon Paint", "washable": True}),
            ("Paint & Emulsion", "Premium Anti-Mould Emulsion", "WAL-PNT-PREM-002", "sqm", {"sheen": "satin", "anti_mould": True, "brand": "Dulux"}),
            ("Paint & Emulsion", "Luxury Feature Wall Textured Paint", "WAL-PNT-LUX-003", "sqm", {"finish": "textured", "effect": "venetian_plaster", "brand": "San Marco"}),
            ("Wallpaper & Wall Coverings", "Non-Woven Wallpaper Standard", "WAL-WPP-STD-001", "sqm", {"material": "non-woven", "washable": True}),
            ("Wallpaper & Wall Coverings", "Fabric-Backed Vinyl Wallpaper Premium", "WAL-WPP-PREM-002", "sqm", {"material": "vinyl_fabric", "scrub_resistance": "heavy_duty"}),
            ("Wallpaper & Wall Coverings", "Grasscloth Natural Weave Wallcovering", "WAL-WPP-LUX-003", "sqm", {"material": "grasscloth", "eco_friendly": True}),
            ("Kitchen Cabinets", "HDB Kitchen Cabinet Set MDF Laminate", "CAB-KIT-STD-001", "lot", {"material": "MDF", "finish": "laminate", "soft_close": True}),
            ("Kitchen Cabinets", "Solid Wood Kitchen Cabinet Set Blum", "CAB-KIT-PREM-002", "lot", {"material": "solid_wood", "hinge_brand": "Blum", "soft_close": True}),
            ("Kitchen Cabinets", "Bespoke Kitchen Cabinetry Full Set", "CAB-KIT-LUX-003", "lot", {"material": "solid_timber", "finish": "hand_painted", "countertop": "marble"}),
            ("Wardrobe Systems", "Sliding Door Wardrobe 3-Panel MDF", "CAB-WRD-STD-001", "unit", {"type": "sliding", "panels": 3, "material": "MDF_laminate"}),
            ("Wardrobe Systems", "Hinged Door Wardrobe Full Height Premium", "CAB-WRD-PREM-002", "lm", {"type": "hinged", "material": "solid_wood_veneer", "soft_close": True}),
            ("Wardrobe Systems", "Walk-in Wardrobe Luxury System", "CAB-WRD-LUX-003", "lot", {"type": "walk_in", "led_lighting": True, "island_unit": True}),
            ("Ceiling & Downlights", "LED Recessed Downlight 7W", "LGT-DWN-STD-001", "unit", {"wattage": 7, "colour_temp_k": 3000, "brand": "Philips"}),
            ("Ceiling & Downlights", "Dimmable Smart LED Downlight 10W", "LGT-DWN-PREM-002", "unit", {"wattage": 10, "dimmable": True, "smart": True, "brand": "Philips_Hue"}),
            ("Ceiling & Downlights", "Architectural Recessed Linear LED", "LGT-DWN-LUX-003", "lm", {"wattage_per_metre": 14, "ip_rating": "IP44", "brand": "Flos"}),
            ("Toilet Bowls & Bidets", "Wall-Hung Toilet Bowl Standard", "SAN-WC-STD-001", "unit", {"type": "wall_hung", "brand": "TOTO", "warranty_years": 3}),
            ("Toilet Bowls & Bidets", "Rimless Wall-Hung WC with Bidet", "SAN-WC-PREM-002", "unit", {"type": "wall_hung_rimless", "bidet": True, "heated_seat": True, "brand": "TOTO"}),
            ("Toilet Bowls & Bidets", "Smart Toilet with Auto-Open Lid", "SAN-WC-LUX-003", "unit", {"type": "smart", "auto_open_lid": True, "brand": "Kohler_Veil"}),
        ]
        created = 0
        for cat_name, name, code, unit, attrs in materials_data:
            existing = Material.query.filter_by(code=code).first()
            if existing:
                continue
            cat = get_cat(cat_name)
            if not cat:
                continue
            m = Material(category_id=cat.id, name=name, code=code, unit=unit, attributes=attrs)
            db.session.add(m)
            created += 1
        db.session.commit()
        logger.info("Materials seeded", created=created)


def seed_pricing_rules(app: Flask) -> None:
    """Create all 60 pricing rules (3 tiers x 5 room types x 4 cost types)."""
    from datetime import date
    from decimal import Decimal
    from app.extensions import db
    from app.models.package_tier import PackageTier
    from app.models.pricing_rule import CostType, PricingRule

    with app.app_context():
        db.session.rollback()

        pricing_table = {
            "essential": {
                "kitchen":     {"base": "4500.00", "labour": "2200.00", "installation": "800.00", "addon": "350.00"},
                "bedroom":     {"base": "3200.00", "labour": "1500.00", "installation": "500.00", "addon": "200.00"},
                "living_room": {"base": "3800.00", "labour": "1800.00", "installation": "650.00", "addon": "280.00"},
                "wardrobe":    {"base": "2800.00", "labour": "1200.00", "installation": "400.00", "addon": "150.00"},
                "vanity":      {"base": "2500.00", "labour": "1100.00", "installation": "380.00", "addon": "130.00"},
            },
            "signature": {
                "kitchen":     {"base": "7800.00", "labour": "3500.00", "installation": "1200.00", "addon": "550.00"},
                "bedroom":     {"base": "5500.00", "labour": "2400.00", "installation": "800.00",  "addon": "350.00"},
                "living_room": {"base": "6500.00", "labour": "2900.00", "installation": "1000.00", "addon": "450.00"},
                "wardrobe":    {"base": "4800.00", "labour": "2000.00", "installation": "680.00",  "addon": "250.00"},
                "vanity":      {"base": "4200.00", "labour": "1800.00", "installation": "600.00",  "addon": "220.00"},
            },
            "prestige": {
                "kitchen":     {"base": "14500.00", "labour": "6200.00", "installation": "2200.00", "addon": "980.00"},
                "bedroom":     {"base": "10200.00", "labour": "4400.00", "installation": "1500.00", "addon": "650.00"},
                "living_room": {"base": "12000.00", "labour": "5200.00", "installation": "1800.00", "addon": "800.00"},
                "wardrobe":    {"base": "8800.00",  "labour": "3800.00", "installation": "1300.00", "addon": "480.00"},
                "vanity":      {"base": "7500.00",  "labour": "3200.00", "installation": "1100.00", "addon": "420.00"},
            },
        }

        today = date.today()
        created = 0

        for slug, rooms in pricing_table.items():
            tier = PackageTier.query.filter_by(slug=slug).first()
            if not tier:
                logger.warning("Package tier not found", slug=slug)
                continue
            for room_type, costs in rooms.items():
                for cost_type, price in costs.items():
                    existing = PricingRule.query.filter_by(
                        package_tier_id=tier.id,
                        room_type=room_type,
                        cost_type=cost_type,
                        effective_until=None,
                    ).first()
                    if existing:
                        continue
                    rule = PricingRule(
                        package_tier_id=tier.id,
                        room_type=room_type,
                        cost_type=cost_type,
                        unit_price=Decimal(price),
                        currency="SGD",
                        effective_from=today,
                        effective_until=None,
                        created_by=None,
                    )
                    db.session.add(rule)
                    created += 1

        db.session.commit()
        logger.info("Pricing rules seeded", created=created)


def seed_fallback_images(app: Flask) -> None:
    """Create fallback AI placeholder images using MockAIProvider."""
    from app.domiq_config.fallback_images import FALLBACK_IMAGE_MAP

    with app.app_context():
        try:
            from app.services.ai_providers.mock_provider import MockAIProvider
            from app.services.storage import get_storage_provider

            provider = get_storage_provider()
            mock_ai = MockAIProvider()
            seeded = 0
            skipped = 0

            for (room_type, style), storage_key in FALLBACK_IMAGE_MAP.items():
                if provider.object_exists(storage_key):
                    skipped += 1
                    continue
                try:
                    prompt = f"Fallback image for {room_type} {style}"
                    image_bytes = mock_ai.generate(prompt, {})
                    provider.upload_bytes(storage_key, image_bytes, "image/jpeg")
                    seeded += 1
                    logger.info("Fallback image seeded", storage_key=storage_key)
                except Exception as exc:
                    logger.warning("Failed to seed fallback image", storage_key=storage_key, error=str(exc))

            logger.info("Fallback image seeding complete", seeded=seeded, skipped=skipped)
        except Exception as exc:
            logger.warning("Fallback image seeding failed", error=str(exc))


def run_seed(app: Flask) -> None:
    """Run all seed functions in order.

    Args:
        app: The Flask application instance.
    """
    logger.info("Starting DOMIQ seed script...")

    seed_functions = [
        ("Super Admin", seed_super_admin),
        ("Package Tiers", seed_package_tiers),
        ("Material Categories", seed_material_categories),
        ("Materials", seed_materials),
        ("Pricing Rules", seed_pricing_rules),
        ("Fallback Images", seed_fallback_images),
    ]

    for name, fn in seed_functions:
        try:
            logger.info(f"Seeding {name}...")
            fn(app)
        except Exception as exc:
            logger.error(f"Seed function '{name}' failed", error=str(exc))

    with app.app_context():
        try:
            from app.models import PackageTier, MaterialCategory, Material, PricingRule, User
            from app.models.user import UserRole

            tier_count = PackageTier.query.count()
            cat_count = MaterialCategory.query.count()
            mat_count = Material.query.count()
            rule_count = PricingRule.query.count()
            admin_count = User.query.filter_by(role=UserRole.admin.value).count()

            if tier_count != 3:
                logger.warning("Package tier count mismatch", expected=3, actual=tier_count)
            if cat_count != 24:
                logger.warning("Category count mismatch", expected=24, actual=cat_count)
            if mat_count < 25:
                logger.warning("Material count below minimum", minimum=25, actual=mat_count)
            if rule_count < 60:
                logger.warning("Pricing rule count below minimum", minimum=60, actual=rule_count)
            if admin_count < 1:
                logger.warning("No admin user found after seeding")

            logger.info(
                "Seed verification complete",
                package_tiers=tier_count,
                categories=cat_count,
                materials=mat_count,
                pricing_rules=rule_count,
                admins=admin_count,
            )
        except Exception as exc:
            logger.error("Seed verification failed", error=str(exc))

    logger.info("Seed script completed.")


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    from app import create_app as _create_app
    _app = _create_app("development")
    run_seed(_app)
