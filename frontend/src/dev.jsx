// Dev-only entry: pull in the shared stylesheet so the local Vite server looks
// like the Django page, then mount. The production build uses mount.jsx, which
// imports no CSS.
import "../../scss/main.scss";
import "./mount.jsx";
