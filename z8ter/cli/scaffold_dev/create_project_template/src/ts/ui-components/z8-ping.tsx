import { customElement, noShadowDOM } from "@solidjs/element";
import { createSignal, onCleanup } from "solid-js";

customElement("z8-ping", { endpoint: "/api/hello/" }, (props) => {
  noShadowDOM();
  const [status, setStatus] = createSignal<number | null>(null);
  const [ms, setMs] = createSignal<number | null>(null);
  const [body, setBody] = createSignal("");
  const [loading, setLoading] = createSignal(false);
  const controller = new AbortController();
  onCleanup(() => controller.abort());

  const bench = async () => {
    setLoading(true);
    setBody("");
    setStatus(null);
    setMs(null);

    const start = performance.now();
    try {
      const res = await fetch(props.endpoint, {
        headers: { Accept: "application/json" },
        signal: controller.signal,
      });
      const text = await res.text();
      setStatus(res.status);
      if (res.headers.get("content-type")?.includes("application/json")) {
        try {
          setBody(JSON.stringify(JSON.parse(text), null, 2));
        } catch {
          setBody(text);
        }
      } else {
        setBody(text);
      }
    } catch {
      if (controller.signal.aborted) return;
      setStatus(-1);
      setBody("Network error");
    } finally {
      if (!controller.signal.aborted) {
        setMs(Math.round(performance.now() - start));
        setLoading(false);
      }
    }
  };

  return (
    <div>
      <button type="button" class="btn btn-primary btn-sm" disabled={loading()} onClick={bench}>
        {loading() ? "Pinging…" : `Benchmark ${props.endpoint}`}
      </button>
      <div class="mt-3 text-sm" aria-live="polite">
        {status() !== null ? (
          <div class="flex items-center gap-2">
            <span class={status()! >= 200 && status()! < 400 ? "badge badge-success" : "badge badge-error"}>
              {status() === -1 ? "ERR" : status()}
            </span>
            {ms() !== null ? <span class="badge badge-ghost">{ms()} ms</span> : null}
          </div>
        ) : null}
        {body() ? (
          <pre class="bg-base-300 mt-2 p-3 rounded overflow-x-auto text-xs">{body()}</pre>
        ) : null}
      </div>
    </div>
  );
});
