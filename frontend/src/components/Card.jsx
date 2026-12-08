import Stars from "./Stars.jsx";

// A brand card. Reuses the shared classes so it matches the Django pages (5e, P5).
export default function Card({ brand }) {
  return (
    <article className="card">
      {brand.industry.length > 0 && (
        <div>
          {brand.industry.map((industry) => (
            <span key={industry.slug} className="badge">
              {industry.name}
            </span>
          ))}
        </div>
      )}
      <h3>
        <a href={`/brand/${brand.slug}/`}>{brand.name}</a>
      </h3>
      <div>
        <Stars rating={brand.average_rating} />{" "}
        <span className="meta review-count">
          ({brand.review_count} review{brand.review_count === 1 ? "" : "s"})
        </span>
      </div>
      <p className="excerpt">{brand.short_description}</p>
    </article>
  );
}
