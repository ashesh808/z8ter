import { customElement, noShadowDOM } from "@solidjs/element";
import { createSignal, onSettled } from "solid-js";

customElement("z8-online-badge", {}, () => {
  noShadowDOM();
  const [online, setOnline] = createSignal(navigator.onLine);

  onSettled(() => {
    const up = () => setOnline(true);
    const down = () => setOnline(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => {
      window.removeEventListener("online", up);
      window.removeEventListener("offline", down);
    };
  });

  return (
    <span class={online() ? "badge badge-success" : "badge badge-error"}>
      {online() ? "Online" : "Offline"}
    </span>
  );
});
