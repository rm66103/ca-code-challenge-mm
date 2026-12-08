// Numbered buttons, not links: the page lives in component state, so there is no
// URL to point at (5d). Hidden when there is only one page.
export default function Pagination({ page, pageCount, onPage }) {
  if (pageCount <= 1) {
    return null;
  }

  const pages = Array.from({ length: pageCount }, (_, index) => index + 1);

  return (
    <nav className="pagination" aria-label="Pagination">
      <button type="button" disabled={page === 1} onClick={() => onPage(page - 1)}>
        {"\u00ab"} Previous
      </button>
      {pages.map((number) => (
        <button
          key={number}
          type="button"
          aria-current={number === page ? "page" : undefined}
          onClick={() => onPage(number)}
        >
          {number}
        </button>
      ))}
      <button type="button" disabled={page === pageCount} onClick={() => onPage(page + 1)}>
        Next {"\u00bb"}
      </button>
    </nav>
  );
}
