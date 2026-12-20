import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "./index.css";

// Note: StrictMode is intentionally omitted — its double-mount in dev would
// launch two research runs for a single submit.
createRoot(document.getElementById("root")).render(<App />);
