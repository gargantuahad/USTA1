import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

// Feature-Sliced Design: a layer may import only from the layers below it.
// app (Next routes) > views > widgets > features > entities > shared.
// ("views" is FSD's "pages" layer: Next reserves src/pages for its old router.)
const LAYERS = ["app", "views", "widgets", "features", "entities", "shared"];

const boundaries = LAYERS.map((layer, index) => {
  const above = LAYERS.slice(0, index);
  const patterns = above.map((upper) => ({
    group: [`@/${upper}`, `@/${upper}/**`],
    message: `"${layer}" sits below "${upper}" and must not import from it.`,
  }));
  if (layer !== "app") {
    // Slices on the same layer stay independent: reach siblings only through a lower layer.
    patterns.push({
      group: [`@/${layer}/**`],
      message: `Import from a lower layer, or use a relative import inside the same "${layer}" slice.`,
    });
  }
  if (layer === "shared") patterns.pop();
  return {
    files: [`src/${layer}/**/*.{ts,tsx}`],
    rules: { "no-restricted-imports": ["error", { patterns }] },
  };
});

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  ...boundaries,
  globalIgnores([".next/**", "out/**", "build/**", "next-env.d.ts", "src/shared/api/schema.d.ts"]),
]);

export default eslintConfig;
