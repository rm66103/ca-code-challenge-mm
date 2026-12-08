// The four orderings the API whitelists (BRAND_ORDERINGS).
export const SORT_OPTIONS = [
  { value: "-average_rating", label: "Highest rated" },
  { value: "average_rating", label: "Lowest rated" },
  { value: "-review_count", label: "Most reviewed" },
  { value: "review_count", label: "Fewest reviews" },
];

export default function SortControl({ value, onChange }) {
  return (
    <label className="sort">
      Sort by{" "}
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {SORT_OPTIONS.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}
