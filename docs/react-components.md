# Interactive Islands

Z8ter 0.3.2 renders pages with Jinja and uses **Solid 2** for interactive custom elements. You can add a button or a live clock to one part of a page while keeping the rest in HTML. The page remains readable before JavaScript loads. Provide a fallback for essential interactions.

## How page modules load

The starter's `templates/base.jinja` sets the page ID on the body and loads a single entry point. Here is a shortened version.

```jinja
<body data-page="{{ page_id|default('default') }}">
  {% block content %}{% endblock %}
  {{ vite_script_tag("src/ts/app.ts") }}
</body>
```

On `DOMContentLoaded`, `src/ts/app.ts` runs the optional `src/ts/pages/common.ts` module first. It then reads `document.body.dataset.page` and uses Vite's dynamic import map to find the page module. Dots become directories, so `app.dashboard` selects `src/ts/pages/app/dashboard.ts`.

An import is enough to register a custom element. If the module also exports a default initializer, it receives `{ pageId, id, body }`. Both IDs equal the module's ID, such as `common` or `hello`. The loader skips a missing common module silently and warns if the page-specific module is missing.

## Create a Solid custom element

Start from a [0.3.2 project](getting-started.md). From its root, generate a page for the counter.

```bash
uv run z8 create_page hello
```

The starter already includes Solid and its Vite plugin. Create `src/ts/ui-components/demo-counter.tsx`.

```tsx
// src/ts/ui-components/demo-counter.tsx
import { customElement, noShadowDOM } from "@solidjs/element";
import { createSignal } from "solid-js";

customElement("demo-counter", {}, () => {
  noShadowDOM();
  const [count, setCount] = createSignal(0);
  return (
    <button type="button" class="btn" onClick={() => setCount((value) => value + 1)}>
      Clicks: {count()}
    </button>
  );
});
```

Replace the generated `src/ts/pages/hello.ts` with this import.

```typescript
// src/ts/pages/hello.ts
import "@/ui-components/demo-counter";
```

Use the custom element in the matching template.

```jinja
{# templates/pages/hello.jinja #}
{% extends "base.jinja" %}
{% block content %}
  <h1>{{ page_content.headings.heading }}</h1>
  <demo-counter></demo-counter>
{% endblock %}
```

The generated `endpoints/views/hello.py` sets the page ID through its module name. [Build and start the project](#build-and-development), open `/hello`, and click the button. The heading comes from `content/hello.yaml`. Solid mounts the button in the browser and updates the count without a server request.

Use a hyphen in custom element names. Calling `noShadowDOM()` lets the button inherit the page's styles. If you use a shadow root, provide styles inside it.

## Attributes and server data

Declare a default prop to accept an HTML attribute.

```tsx
// src/ts/ui-components/demo-greeting.tsx
import { customElement, noShadowDOM } from "@solidjs/element";

customElement("demo-greeting", { name: "World" }, (props) => {
  noShadowDOM();
  return <p>Hello, {props.name}!</p>;
});
```

Add `import "@/ui-components/demo-greeting";` to `src/ts/pages/hello.ts`. Set `display_name: Ada` in `content/hello.yaml` alongside `headings`. Inside the template's content block, add the tag.

```jinja
<demo-greeting name="{{ page_content.display_name }}"></demo-greeting>
```

Z8ter 0.3.2 [autoescapes template values](views.md#escaping-template-values) in `.jinja`, `.jinja2` and `.j2` files. Keep the attribute quoted and pass ordinary strings. Avoid `safe` and `innerHTML` for untrusted content.

## Page-specific behavior

A page module can also contain ordinary TypeScript. For example, add a button with `data-show-details` and a section with `data-details` to the about page.

```typescript
// src/ts/pages/about.ts
export default function init({ body }: { body: HTMLElement }): void {
  const button = body.querySelector<HTMLButtonElement>("[data-show-details]");
  const details = body.querySelector<HTMLElement>("[data-details]");
  button?.addEventListener("click", () => {
    if (details) details.hidden = !details.hidden;
  });
}
```

Put shared imports in `pages/common.ts` when you want them on every page.

### Timers and cleanup

For work that should start once the component settles, use Solid 2's `onSettled`. Return a function that stops the timer or removes the listener when the component is disposed. This example follows the starter's `z8-clock`.

```tsx
// src/ts/ui-components/demo-clock.tsx
import { customElement, noShadowDOM } from "@solidjs/element";
import { createSignal, onSettled } from "solid-js";

customElement("demo-clock", {}, () => {
  noShadowDOM();
  const [now, setNow] = createSignal(new Date().toLocaleTimeString());

  onSettled(() => {
    const id = window.setInterval(() => setNow(new Date().toLocaleTimeString()), 1000);
    return () => window.clearInterval(id);
  });

  return <span>{now()}</span>;
});
```

Import `@/ui-components/demo-clock` in the page module and place `<demo-clock></demo-clock>` in the template.

## API calls

The starter's `z8-ping` component calls `/api/hello/` with `fetch`. It passes an `AbortController` signal to the request and registers `onCleanup(() => controller.abort())` in the component. Removing the element cancels a pending request. Check the response status and handle failures before displaying API results.

For unsafe methods protected by CSRF, include a valid `X-CSRF-Token` header or a `csrf_token` form field. The CSRF cookie is HttpOnly. Expose the token from the server's template context for JavaScript to use. See [Security](security.md).

## Build and development

Use Node.js 22.12 or later. From the generated project root, install the locked dependencies, check the types and build the assets.

```bash
uv sync
npm ci
npm run typecheck
npm run build
uv run npm run dev
```

Tailwind writes `static/css/output.css`. Vite writes assets under `static/js`, including `.vite/manifest.json`. The last command runs the Python server and both build watchers. Refresh the browser after a rebuild. Leave `VITE_DEV_SERVER` unset unless you run a separate Vite development server. See [CLI Reference](cli.md).

### Upgrade the 0.3.1 starter to Solid 2

[Upgrading Z8ter](getting-started.md#updating-an-existing-project) leaves your frontend files in place. To compare with a fresh 0.3.2 starter, run this command in the parent directory of your existing project.

```bash
uvx --from z8ter==0.3.2 z8 new solid_reference
```

1. **Dependencies.** In `package.json`, replace `vite-plugin-solid` with `@solidjs/vite-plugin` and `solid-element` with `@solidjs/element`. Use `solid-js` 2 and `@solidjs/web` 2. Match the reference versions, including Vite 8 and TypeScript 7, and set `"type": "module"`.
2. **Vite.** Import `solid` from `@solidjs/vite-plugin` in `vite.config.ts` and keep `plugins: [solid()]`. Move the entry point to `build.rolldownOptions.input`. The starter resolves paths from `import.meta.dirname`. The manifest key stays `src/ts/app.ts`.
3. **TypeScript.** Set `"jsx": "preserve"` and `"jsxImportSource": "@solidjs/web"` under `compilerOptions`. Remove `baseUrl` and use `"paths": { "@/*": ["./src/ts/*"] }`.
4. **Components.** Import `customElement` and `noShadowDOM` from `@solidjs/element`. For startup work such as the clock and online badge, migrate `onMount` to [`onSettled` with cleanup](#timers-and-cleanup). Keep `onCleanup` for resources created directly in component setup.
5. **Lockfile.** If you adopt the starter's exact `package.json`, take its `package-lock.json` too. If you merge your own dependencies, run `npm install` once to refresh the lockfile. Commit both files together. Then run the [clean install, type check and build](#build-and-development) in your project.

## Using React instead

Z8ter's Python routing and Jinja rendering work with other browser frameworks. To use React, configure a React-compatible Vite plugin and TypeScript settings, install the matching React packages, and mount and clean up React roots in your application. The generated JSX configuration targets Solid.

## Next steps

- [Views & Pages](views.md)
- [API Endpoints](api-endpoints.md)
- [Project Structure](project-structure.md)
