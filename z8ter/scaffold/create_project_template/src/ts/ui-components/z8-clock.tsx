import { customElement, noShadowDOM } from "@solidjs/element";
import { createSignal, onSettled } from "solid-js";

customElement("z8-clock", {}, () => {
  noShadowDOM();
  const [now, setNow] = createSignal(new Date().toLocaleTimeString());

  onSettled(() => {
    const id = window.setInterval(() => setNow(new Date().toLocaleTimeString()), 1000);
    return () => window.clearInterval(id);
  });

  return <span class="badge badge-ghost">{now()}</span>;
});
