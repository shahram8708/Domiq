"""AI prompt templates and configuration for DOMIQ."""

import structlog

logger = structlog.get_logger(__name__)

PROMPT_TEMPLATE_VERSION = "1.0"

PROMPT_TEMPLATES: dict = {
    "kitchen": (
        "A photorealistic interior design render of a modern {styles} kitchen in a Singapore "
        "residential apartment. Professional kitchen renovation, premium countertops, integrated "
        "appliances, high detail, architectural photography, natural light, 8K resolution."
    ),
    "bedroom": (
        "A photorealistic interior design render of a {styles} master bedroom in a Singapore "
        "residential apartment. Luxurious bedroom renovation, quality furnishings, ambient "
        "lighting, high detail, architectural photography, 8K resolution."
    ),
    "living_room": (
        "A photorealistic interior design render of a {styles} living room in a Singapore "
        "residential apartment. Open concept living space, quality furniture arrangement, "
        "feature wall, high detail, architectural photography, natural light, 8K resolution."
    ),
    "wardrobe": (
        "A photorealistic interior design render of a {styles} built-in wardrobe system in a "
        "Singapore residential apartment. Custom carpentry, organized storage, premium finishes, "
        "high detail, interior photography, 8K resolution."
    ),
    "vanity": (
        "A photorealistic interior design render of a {styles} bathroom vanity in a Singapore "
        "residential apartment. Premium bathroom renovation, quality sanitary ware, elegant "
        "fixtures, high detail, interior photography, 8K resolution."
    ),
}

DEFAULT_PROMPT_TEMPLATE = (
    "A photorealistic interior design render of a {styles} room in a Singapore residential "
    "apartment. Quality renovation, premium finishes, high detail, architectural photography, 8K resolution."
)

STYLE_LABELS: dict = {
    "modern": "sleek modern contemporary",
    "minimalist": "clean minimalist zen",
    "luxury": "opulent luxury high-end",
    "scandinavian": "warm Scandinavian Nordic",
}

NEGATIVE_PROMPT = (
    "cartoon, illustration, drawing, sketch, low quality, blurry, distorted, watermark, "
    "text overlay, people, humans, ugly, bad proportions"
)


def build_prompt(room_type: str, styles: list) -> str:
    """Build an AI generation prompt from room type and style selections.

    Args:
        room_type: The room type string.
        styles: List of design style strings.

    Returns:
        The formatted prompt string.
    """
    template = PROMPT_TEMPLATES.get(room_type, DEFAULT_PROMPT_TEMPLATE)
    style_labels = [STYLE_LABELS.get(s, s) for s in styles]
    styles_string = " and ".join(style_labels)
    prompt = template.format(styles=styles_string)

    logger.debug(
        "AI prompt built",
        room_type=room_type,
        styles=styles,
        prompt_length=len(prompt),
    )
    return prompt
