from math import floor

from django import template

register = template.Library()


@register.inclusion_tag("brands/partials/stars.html")
def stars(rating):
    """Star glyphs rounded to the nearest half star, with the exact rating as text.

    A review's rating is a whole number. A brand's average is shown with two decimals.
    """
    if rating is None:
        return {"rating": None}

    half_stars = floor(rating * 2 + 0.5)
    full, half = divmod(half_stars, 2)
    return {
        "rating": rating if isinstance(rating, int) else f"{rating:.2f}",
        "full": range(full),
        "half": half,
        "empty": range(5 - full - half),
    }
