import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import BrandList from "./BrandList.jsx";

const INDUSTRIES = [
  { slug: "insurance", name: "Insurance" },
  { slug: "retail", name: "Retail" },
];

function brandPage(overrides = {}) {
  return {
    count: 1,
    next: null,
    previous: null,
    results: [
      {
        name: "Acme Insurance Co.",
        slug: "acme-insurance",
        industry: [{ slug: "insurance", name: "Insurance" }],
        average_rating: 3.92,
        review_count: 12,
        short_description: "A long-running general-lines insurer.",
        top_review: null,
      },
    ],
    ...overrides,
  };
}

// Resolve industries immediately; let each test decide how the brands call settles.
function mockFetch(brandsHandler) {
  return vi.fn((url) => {
    if (url.startsWith("/api/v1/industries/")) {
      return Promise.resolve({ ok: true, json: () => Promise.resolve(INDUSTRIES) });
    }
    return brandsHandler(url);
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("<BrandList />", () => {
  it("shows a loading status while the request is pending", () => {
    global.fetch = mockFetch(() => new Promise(() => {}));
    render(<BrandList />);
    expect(screen.getByRole("status")).toHaveTextContent(/loading/i);
  });

  it("shows the empty message when no brands match", async () => {
    global.fetch = mockFetch(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve(brandPage({ count: 0, results: [] })) }),
    );
    render(<BrandList />);
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(/no brands match/i));
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
  });

  it("shows an error status when the request fails", async () => {
    global.fetch = mockFetch(() => Promise.reject(new Error("network")));
    render(<BrandList />);
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(/went wrong/i));
  });

  it("renders a card per brand on success", async () => {
    global.fetch = mockFetch(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve(brandPage()) }),
    );
    render(<BrandList />);
    const heading = await screen.findByRole("link", { name: "Acme Insurance Co." });
    expect(heading).toHaveAttribute("href", "/brand/acme-insurance/");
    const card = screen.getByRole("article");
    expect(within(card).getByText("Insurance")).toBeInTheDocument();
    expect(within(card).getByText(/Rated 3.92 out of 5/)).toBeInTheDocument();
  });

  it("refetches with ?industry= when a filter box is checked", async () => {
    const fetchMock = mockFetch(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve(brandPage()) }),
    );
    global.fetch = fetchMock;
    render(<BrandList />);

    await screen.findByRole("link", { name: "Acme Insurance Co." });
    await userEvent.click(screen.getByRole("checkbox", { name: "Insurance" }));

    await waitFor(() => {
      const brandCalls = fetchMock.mock.calls.map(([url]) => url).filter((url) => url.startsWith("/api/v1/brands/"));
      expect(brandCalls.some((url) => url.includes("industry=insurance"))).toBe(true);
    });
  });

  it("refetches with ?ordering= when the sort changes", async () => {
    const fetchMock = mockFetch(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve(brandPage()) }),
    );
    global.fetch = fetchMock;
    render(<BrandList />);

    await screen.findByRole("link", { name: "Acme Insurance Co." });
    await userEvent.selectOptions(screen.getByRole("combobox"), "review_count");

    await waitFor(() => {
      const brandCalls = fetchMock.mock.calls.map(([url]) => url).filter((url) => url.startsWith("/api/v1/brands/"));
      expect(brandCalls.some((url) => url.includes("ordering=review_count"))).toBe(true);
    });
  });
});
