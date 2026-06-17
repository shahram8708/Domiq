"""Fallback AI image configuration for DOMIQ platform."""

FALLBACK_IMAGE_MAP: dict = {
    ("kitchen", "modern"): "fallbacks/kitchen_modern.jpg",
    ("kitchen", "minimalist"): "fallbacks/kitchen_minimalist.jpg",
    ("kitchen", "luxury"): "fallbacks/kitchen_luxury.jpg",
    ("kitchen", "scandinavian"): "fallbacks/kitchen_scandinavian.jpg",
    ("bedroom", "modern"): "fallbacks/bedroom_modern.jpg",
    ("bedroom", "minimalist"): "fallbacks/bedroom_minimalist.jpg",
    ("bedroom", "luxury"): "fallbacks/bedroom_luxury.jpg",
    ("bedroom", "scandinavian"): "fallbacks/bedroom_scandinavian.jpg",
    ("living_room", "modern"): "fallbacks/living_room_modern.jpg",
    ("living_room", "minimalist"): "fallbacks/living_room_minimalist.jpg",
    ("living_room", "luxury"): "fallbacks/living_room_luxury.jpg",
    ("living_room", "scandinavian"): "fallbacks/living_room_scandinavian.jpg",
    ("wardrobe", "modern"): "fallbacks/wardrobe_modern.jpg",
    ("wardrobe", "minimalist"): "fallbacks/wardrobe_minimalist.jpg",
    ("wardrobe", "luxury"): "fallbacks/wardrobe_luxury.jpg",
    ("wardrobe", "scandinavian"): "fallbacks/wardrobe_scandinavian.jpg",
    ("vanity", "modern"): "fallbacks/vanity_modern.jpg",
    ("vanity", "minimalist"): "fallbacks/vanity_minimalist.jpg",
    ("vanity", "luxury"): "fallbacks/vanity_luxury.jpg",
    ("vanity", "scandinavian"): "fallbacks/vanity_scandinavian.jpg",
    ("kitchen", "default"): "fallbacks/kitchen_default.jpg",
    ("bedroom", "default"): "fallbacks/bedroom_default.jpg",
    ("living_room", "default"): "fallbacks/living_room_default.jpg",
    ("wardrobe", "default"): "fallbacks/wardrobe_default.jpg",
    ("vanity", "default"): "fallbacks/vanity_default.jpg",
}


def get_fallback_key(room_type: str, styles: list) -> str:
    """Get the storage key for a fallback image.

    Args:
        room_type: The room type string.
        styles: List of design style strings.

    Returns:
        The storage key string for the most appropriate fallback image.
    """
    if styles:
        key = FALLBACK_IMAGE_MAP.get((room_type, styles[0]))
        if key:
            return key
    default_key = FALLBACK_IMAGE_MAP.get((room_type, "default"))
    if default_key:
        return default_key
    return "fallbacks/kitchen_default.jpg"
