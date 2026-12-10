// The store page, written by hand. Every request goes through the generated clients:
// they know the routes, validate responses with the generated Zod schemas and type
// each declared failure. One client per application.
import {
  addProduct,
  listOrders,
  shipOrder,
} from "#root/_generated/web/office/client/index.ts";
import {
  getMyProfile,
  listMyOrders,
  listProducts,
  placeOrder,
  type ApiResult,
  type ClientOptions,
} from "#root/_generated/web/shop/client/index.ts";
// The generated schemas also validate what the user typed, before it is sent.
import { NewProductSchema } from "#root/_generated/web/office/schemas/index.ts";
import {
  CatalogQuerySchema,
  type Product,
  type Receipt,
} from "#root/_generated/web/shop/schemas/index.ts";

const PAGE_SIZE = 6;
let token = "";
let page = 1;
let role: "customer" | "staff" | null = null;
const basket = new Map<string, { product: Product; quantity: number }>();

const client: ClientOptions = {
  baseUrl: "",
  headers: (): Record<string, string> =>
    token ? { Authorization: `Bearer ${token}` } : {},
};

function element<T extends HTMLElement = HTMLElement>(id: string): T {
  return document.getElementById(id) as T;
}

/** Build an element. Text is set as text, never parsed as HTML. */
function make<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  text = "",
  className = "",
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function money(cents: number): string {
  return `$${(cents / 100).toFixed(2)}`;
}

function say(text: string, bad = false): void {
  const message = element("message");
  message.textContent = text;
  message.className = bad ? "bad" : "";
  message.hidden = false;
}

/** The data of a successful result; otherwise show why and return null. */
function unwrap<Data>(
  result: ApiResult<Data, { kind: "failure"; body: unknown }>,
): Data | null {
  if (result.ok) return result.data;
  const body = result.error.body as {
    detail?: string | { message?: string };
  };
  const detail =
    typeof body?.detail === "string" ? body.detail : body?.detail?.message;
  say(detail ?? "The server refused the request.", true);
  return null;
}

async function showCatalogue(): Promise<void> {
  const form = new FormData(element<HTMLFormElement>("filters"));
  const query = CatalogQuerySchema.safeParse({
    page,
    pageSize: PAGE_SIZE,
    inStockOnly: form.has("inStockOnly"),
    search: form.get("search") || undefined,
    category: form.get("category") || undefined,
  });
  if (!query.success) return say("Those filters are not valid.", true);
  const found = unwrap(await listProducts(client, query.data));
  if (!found) return;
  const pages = Math.max(1, Math.ceil(found.total / PAGE_SIZE));
  element("page-label").textContent =
    `Page ${page} of ${pages} (${found.total} products)`;
  element<HTMLButtonElement>("previous").disabled = page <= 1;
  element<HTMLButtonElement>("next").disabled = page >= pages;
  element("products").replaceChildren(...found.items.map(productCard));
}

function productCard(product: Product): HTMLElement {
  const card = make("article", "", "card");
  const price = make("div", `${money(product.priceCents)} `, "price");
  if (product.listPriceCents > product.priceCents)
    price.append(make("s", money(product.listPriceCents)));
  const add = make("button", product.stock ? "Add to basket" : "Sold out");
  add.disabled = product.stock === 0;
  add.onclick = () => {
    const quantity = (basket.get(product.id)?.quantity ?? 0) + 1;
    basket.set(product.id, { product, quantity });
    showBasket();
  };
  card.append(
    make("h3", product.name),
    make("p", product.description),
    price,
    make("span", `${product.stock} in stock`, "muted"),
    add,
  );
  return card;
}

function showBasket(): void {
  const rows = [...basket.values()].map(({ product, quantity }) => {
    const row = make("div", "", "row");
    const amount = make("input");
    amount.type = "number";
    amount.min = "1";
    amount.max = "100";
    amount.value = String(quantity);
    amount.size = 3;
    amount.setAttribute("aria-label", `Quantity of ${product.name}`);
    amount.onchange = () => {
      basket.set(product.id, { product, quantity: Number(amount.value) });
      showBasket();
    };
    const remove = make("button", "Remove", "quiet");
    remove.onclick = () => {
      basket.delete(product.id);
      showBasket();
    };
    row.append(make("span", product.name), amount, remove);
    return row;
  });
  const total = [...basket.values()].reduce(
    (sum, line) => sum + line.quantity * line.product.priceCents,
    0,
  );
  element("cart").replaceChildren(
    ...(rows.length ? rows : [make("p", "Nothing yet.", "muted")]),
    make("p", `Total ${money(total)}`, "price"),
  );
  const order = element<HTMLButtonElement>("order");
  order.disabled = basket.size === 0 || role !== "customer";
  order.textContent =
    role === "customer" ? "Place order" : "Sign in as a customer to order";
}

function receiptRow(receipt: Receipt, action?: HTMLElement): HTMLElement {
  const row = make("div", "", "row");
  const lines = receipt.lines
    .map((line) => `${line.quantity} x ${line.productName}`)
    .join(", ");
  const text = make("div");
  text.append(
    make(
      "div",
      `${receipt.customerName}: ${money(receipt.totalCents)} (${receipt.status})`,
    ),
    make("div", lines, "muted"),
  );
  row.append(text, ...(action ? [action] : []));
  return row;
}

async function showMyOrders(): Promise<void> {
  const orders = unwrap(await listMyOrders(client));
  if (!orders) return;
  element("mine").replaceChildren(
    ...(orders.length
      ? orders.map((receipt) => receiptRow(receipt))
      : [make("p", "No orders yet.", "muted")]),
  );
}

async function showQueue(): Promise<void> {
  const orders = unwrap(await listOrders(client));
  if (!orders) return;
  element("queue").replaceChildren(
    ...(orders.length
      ? orders.map((receipt) => {
          if (receipt.status !== "placed") return receiptRow(receipt);
          const ship = make("button", "Mark shipped");
          ship.onclick = async () => {
            if (unwrap(await shipOrder(client, { id: receipt.id }))) {
              say("Order marked as shipped.");
              await showQueue();
            }
          };
          return receiptRow(receipt, ship);
        })
      : [make("p", "No orders yet.", "muted")]),
  );
}

async function signIn(): Promise<void> {
  token = element<HTMLSelectElement>("who").value;
  role = null;
  element("message").hidden = true;
  if (token) role = unwrap(await getMyProfile(client))?.role ?? null;
  element("mine-panel").hidden = role !== "customer";
  element("cart-panel").hidden = role === "staff";
  element("office").hidden = role !== "staff";
  element("add-panel").hidden = role !== "staff";
  showBasket();
  if (role === "customer") await showMyOrders();
  if (role === "staff") await showQueue();
}

element("who").onchange = () => void signIn();
element("filters").onsubmit = (event) => {
  event.preventDefault();
  page = 1;
  void showCatalogue();
};
element("previous").onclick = () => {
  page -= 1;
  void showCatalogue();
};
element("next").onclick = () => {
  page += 1;
  void showCatalogue();
};
element("order").onclick = async () => {
  const lines = [...basket.values()].map(({ product, quantity }) => ({
    productId: product.id,
    quantity,
  }));
  const result = await placeOrder(client, { lines });
  // A declared failure is typed: the page can react to this one in particular.
  if (!result.ok && result.error.kind === "failure") {
    if (result.error.failure === "out_of_stock") await showCatalogue();
  }
  if (!unwrap(result)) return;
  basket.clear();
  showBasket();
  say("Thank you. Your order is placed.");
  await Promise.all([showCatalogue(), showMyOrders()]);
};
element<HTMLFormElement>("add").onsubmit = async (event) => {
  event.preventDefault();
  const form = element<HTMLFormElement>("add");
  const values = new FormData(form);
  const cents = Math.round(Number(values.get("price")) * 100);
  const product = NewProductSchema.safeParse({
    sku: values.get("sku"),
    name: values.get("name"),
    description: values.get("description"),
    category: values.get("category"),
    priceCents: cents,
    listPriceCents: cents,
    stock: Number(values.get("stock")),
  });
  if (!product.success) {
    const issue = product.error.issues[0];
    return say(`${issue?.path.join(".")}: ${issue?.message}`, true);
  }
  if (!unwrap(await addProduct(client, product.data))) return;
  form.reset();
  say("Product added.");
  await showCatalogue();
};

void showCatalogue();
showBasket();
