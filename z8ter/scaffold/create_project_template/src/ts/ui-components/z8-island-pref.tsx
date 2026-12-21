import { customElement, noShadowDOM } from "@solidjs/element";
import { createSignal, onSettled } from "solid-js";

customElement(
  "z8-island-pref",
  { storageKey: "z8_island_pref", label: "Remember I like islands" },
  (props) => {
    noShadowDOM();
    const [checked, setChecked] = createSignal(false);
    onSettled(() => {
      try {
        setChecked(localStorage.getItem(props.storageKey) === "1");
      } catch {
        // The checkbox also works when browser storage is unavailable.
      }
    });
    const onChange = (event: Event) => {
      const value = (event.currentTarget as HTMLInputElement).checked;
      setChecked(value);
      try {
        localStorage.setItem(props.storageKey, value ? "1" : "0");
      } catch {
        // The preference lasts for this page only.
      }
    };

    return (
      <label class="label cursor-pointer mt-2">
        <span class="label-text">{props.label}</span>
        <input type="checkbox" class="toggle toggle-primary" checked={checked()} onChange={onChange} />
      </label>
    );
  }
);
