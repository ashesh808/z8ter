import { customElement, noShadowDOM } from "@solidjs/element";
import { createSignal, onSettled } from "solid-js";
import { applyTheme, getInitialTheme, type Theme } from "@/utils/theme";

customElement("z8-theme-toggle", {}, () => {
  noShadowDOM();
  const [theme, setTheme] = createSignal<Theme>("cooperate");
  onSettled(() => {
    const initial = getInitialTheme();
    setTheme(initial);
    applyTheme(initial);
  });

  const toggle = () => {
    const next = theme() === "night" ? "cooperate" : "night";
    setTheme(next);
    applyTheme(next);
  };

  return (
    <button type="button" class="btn btn-sm" onClick={toggle}>
      {theme() === "night" ? "Use Light" : "Use Dark"}
    </button>
  );
});
