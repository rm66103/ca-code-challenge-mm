const BRANDS_URL = "/api/v1/brands/";
const INDUSTRIES_URL = "/api/v1/industries/";

export async function fetchIndustries() {
  const response = await fetch(INDUSTRIES_URL);
  if (!response.ok) {
    throw new Error(`Industries request failed: ${response.status}`);
  }
  return response.json();
}

export async function fetchBrands({ industries = [], ordering, page = 1 } = {}) {
  const params = new URLSearchParams();
  // Repeat ?industry= per slug: the API reads it as "in any of these".
  industries.forEach((slug) => params.append("industry", slug));
  if (ordering) {
    params.set("ordering", ordering);
  }
  if (page > 1) {
    params.set("page", String(page));
  }
  const query = params.toString();
  const response = await fetch(query ? `${BRANDS_URL}?${query}` : BRANDS_URL);
  if (!response.ok) {
    throw new Error(`Brands request failed: ${response.status}`);
  }
  return response.json();
}
