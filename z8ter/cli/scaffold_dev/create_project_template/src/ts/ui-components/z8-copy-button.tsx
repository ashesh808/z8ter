import { customElement, noShadowDOM } from "@solidjs/element";
import { createSignal, onCleanup } from "solid-js";

customElement(
  "z8-copy-button",
  { text: "pip install z8ter", label: "Copy install", copiedLabel: "Copied!" },
  (props) => {
    noShadowDOM();
    const [feedback, setFeedback] = createSignal<string | null>(null);
    let timer: number | undefined;
    let disposed = false;
    onCleanup(() => {
      disposed = true;
      window.clearTimeout(timer);
    });

    const copy = async () => {
      let message: string;
      try {
        await navigator.clipboard.writeText(props.text);
        message = props.copiedLabel;
      } catch {
        message = "Copy failed";
      }
      if (disposed) return;
      setFeedback(message);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setFeedback(null), 1200);
    };

    return (
      <button type="button" class="btn btn-sm btn-outline" onClick={copy}>
        {feedback() ?? props.label}
      </button>
    );
  }
);
