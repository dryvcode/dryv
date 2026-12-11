// A browser entry point: it must bundle without any server-only module.
import { listProducts } from "#root/_generated/web/client/index.ts";

const result = await listProducts(
  { baseUrl: "" },
  { search_text: "a", colour: "red" },
);
console.log(result.ok);
