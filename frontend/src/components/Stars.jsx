import { ratingText, starCounts } from "../stars.js";

// Mirrors brands/partials/stars.html: glyphs are decorative; the real rating is
// visible text and screen-reader text.
export default function Stars({ rating }) {
  if (rating === null || rating === undefined) {
    return <span className="meta">No ratings yet</span>;
  }

  const { full, half, empty } = starCounts(rating);
  const text = ratingText(rating);

  return (
    <span className="stars">
      <span aria-hidden="true">
        {Array.from({ length: full }).map((_, index) => (
          <span key={`full-${index}`} className="star-full">
            {"\u2605"}
          </span>
        ))}
        {half ? <span className="star-half">{"\u2605"}</span> : null}
        {Array.from({ length: empty }).map((_, index) => (
          <span key={`empty-${index}`} className="star-empty">
            {"\u2606"}
          </span>
        ))}
      </span>{" "}
      <span className="rating-value" aria-hidden="true">
        {text}
      </span>
      <span className="visually-hidden">Rated {text} out of 5</span>
    </span>
  );
}
