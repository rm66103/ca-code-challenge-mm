// Native checkboxes, one per industry (5c). No box checked means every brand.
export default function IndustryFilter({ industries, selected, onToggle }) {
  return (
    <fieldset className="filter">
      <legend>Industry</legend>
      {industries.map((industry) => (
        <label key={industry.slug} className="filter-option">
          <input
            type="checkbox"
            checked={selected.includes(industry.slug)}
            onChange={() => onToggle(industry.slug)}
          />{" "}
          {industry.name}
        </label>
      ))}
    </fieldset>
  );
}
