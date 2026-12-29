// Точка входа консоли.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { LeaveGuardProvider } from "./components/LeaveGuard";
import { applySavedTheme } from "./components/layout/theme";
import "./index.css";

applySavedTheme();

const container = document.getElementById("root");
if (container === null) {
  throw new Error("Нет элемента #root");
}
createRoot(container).render(
  <StrictMode>
    <LeaveGuardProvider>
      <App />
    </LeaveGuardProvider>
  </StrictMode>,
);
