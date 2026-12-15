import { dryv, field, property } from "@dryvcode/author";
const domain = dryv.group({ name: "uniontypes" });
const values = domain.properties({
  AddressKind: property.literal("address"),
  EmailKind: property.literal("email"),
  PickupKind: property.literal("pickup"),
  Text: property.string(),
});
const variants = domain.properties({
  Address: property.composite({
    kind: field(values.AddressKind),
    value: field(values.Text),
  }),
  Email: property.composite({
    kind: field(values.EmailKind),
    value: field(values.Text),
  }),
  Pickup: property.composite({
    kind: field(values.PickupKind),
    value: field(values.Text),
  }),
});
domain.properties({
  Destination: property.union({
    discriminant: "kind",
    members: {
      address: variants.Address,
      email: variants.Email,
      pickup: variants.Pickup,
    },
  }),
});
const missing = domain.properties({ Missing: property.literal("missing") });
const generics = domain.properties({
  Maybe: property.generic.define((T) =>
    property.union({
      discriminant: "kind",
      members: { item: T, missing: missing.Missing },
    }),
  ),
});
domain.properties({
  MaybeText: property.generic.apply(generics.Maybe, [values.Text]),
});
export default dryv.app({ name: "uniontypes" }).groups(domain);
