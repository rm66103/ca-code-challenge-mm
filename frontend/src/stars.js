// Mirrors main_app/brands/templatetags/stars.py: round to the nearest half star,
// never floor. A review rating is a whole number; a brand average has decimals.
export function starCounts(rating) {
  const halfStars = Math.floor(rating * 2 + 0.5);
  const full = halfStars >> 1;
  const half = halfStars & 1;
  return { full, half, empty: 5 - full - half };
}

export function ratingText(rating) {
  return Number.isInteger(rating) ? String(rating) : rating.toFixed(2);
}
