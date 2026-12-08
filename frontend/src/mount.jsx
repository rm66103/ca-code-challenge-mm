import { createRoot } from "react-dom/client";

import BrandList from "./BrandList.jsx";

// The production entry. The Django page at /brand/ provides this element and
// the stylesheet; this file ships only the component.
const container = document.getElementById("brand-list-root");
if (container) {
  createRoot(container).render(<BrandList />);
}
