import { useEffect, useRef, useState } from "react";

import { fetchBrands, fetchIndustries } from "./api.js";
import Card from "./components/Card.jsx";
import IndustryFilter from "./components/IndustryFilter.jsx";
import Pagination from "./components/Pagination.jsx";
import SortControl, { SORT_OPTIONS } from "./components/SortControl.jsx";

// Matches BrandPagination.page_size in the API.
const PAGE_SIZE = 20;
const DEFAULT_ORDERING = SORT_OPTIONS[0].value;

export default function BrandList() {
  const [industries, setIndustries] = useState([]);
  const [selected, setSelected] = useState([]);
  const [ordering, setOrdering] = useState(DEFAULT_ORDERING);
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("loading");
  const [data, setData] = useState(null);

  const headingRef = useRef(null);
  const pageChanged = useRef(false);

  useEffect(() => {
    fetchIndustries()
      .then(setIndustries)
      .catch(() => setIndustries([]));
  }, []);

  // Hand-written fetch, no AbortController (5b): a late response can win, which
  // does not matter for this list.
  useEffect(() => {
    setStatus("loading");
    fetchBrands({ industries: selected, ordering, page })
      .then((payload) => {
        setData(payload);
        setStatus("success");
      })
      .catch(() => setStatus("error"));
  }, [selected, ordering, page]);

  // When the page changes, move focus to the results heading (5d).
  useEffect(() => {
    if (status === "success" && pageChanged.current) {
      headingRef.current?.focus();
      pageChanged.current = false;
    }
  }, [status]);

  function toggleIndustry(slug) {
    setPage(1);
    setSelected((current) =>
      current.includes(slug) ? current.filter((value) => value !== slug) : [...current, slug],
    );
  }

  function changeOrdering(value) {
    setPage(1);
    setOrdering(value);
  }

  function goToPage(next) {
    pageChanged.current = true;
    setPage(next);
  }

  const results = data?.results ?? [];
  const count = data?.count ?? 0;
  const pageCount = Math.ceil(count / PAGE_SIZE);

  let statusMessage;
  if (status === "loading") {
    statusMessage = "Loading brands\u2026";
  } else if (status === "error") {
    statusMessage = "Something went wrong loading brands. Please try again.";
  } else if (count === 0) {
    statusMessage = "No brands match your filter.";
  } else {
    statusMessage = `Showing ${results.length} of ${count} brand${count === 1 ? "" : "s"}, page ${page} of ${pageCount}.`;
  }

  return (
    <>
      <section className="hero hero-compact">
        <div className="container">
          <h1 tabIndex={-1} ref={headingRef}>
            Brands
          </h1>
          <p>Browse every brand in our reviews directory.</p>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="brand-controls">
            <IndustryFilter industries={industries} selected={selected} onToggle={toggleIndustry} />
            <SortControl value={ordering} onChange={changeOrdering} />
          </div>

          <p className="meta" role="status" aria-live="polite">
            {statusMessage}
          </p>

          {status === "success" && count > 0 && (
            <div className="grid">
              {results.map((brand) => (
                <Card key={brand.slug} brand={brand} />
              ))}
            </div>
          )}

          <Pagination page={page} pageCount={pageCount} onPage={goToPage} />
        </div>
      </section>
    </>
  );
}
