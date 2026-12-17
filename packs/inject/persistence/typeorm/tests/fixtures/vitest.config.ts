import { defineConfig } from "vitest/config";
export default defineConfig({ test: { include: ["behavior.spec.ts"] }, esbuild: { target: "es2022", tsconfigRaw: { compilerOptions: { experimentalDecorators: true, emitDecoratorMetadata: true } } } });
