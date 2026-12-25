import { createRoot } from "react-dom/client";
import App from "./App";
import { savedTheme, StateProvider } from "./lib";
import { layoutOf, savedLook, wear } from "./look";
import "./styles/app.css";

document.documentElement.dataset.theme = savedTheme();
// The first picture is already the chosen look. A look whose file is missing is not worn, but it stays the user's choice
const look = savedLook();
wear(look).then((ok) => ok || wear(layoutOf(look)))
  .finally(() => createRoot(document.getElementById("root")!).render(<StateProvider><App /></StateProvider>));
