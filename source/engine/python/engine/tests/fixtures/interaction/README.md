# UI and theme vocabulary proof

This research fixture asks what portable meaning is missing when the same Dryv interaction is represented by Next.js, Flutter and SwiftUI. It does not define Runtime IR and is not a production pack.

The semantic source is [`source/engine/python/engine/tests/fixtures/ir/flagship.ir.yaml`](../ir/flagship.ir.yaml), especially `UsersView`, its `present` and `collect` parts, `ListUsers`/`CreateUser`, and the `AdminWeb` surface. [`semantic-intent.yaml`](semantic-intent.yaml) records only proof questions that current Runtime IR cannot express. Framework names occur only in target probes, never in that intent sheet.

[`theme.tokens.json`](theme.tokens.json) is a DTCG-style source with foundation values, semantic roles, light/dark and contrast modes, density, motion, focus, icon sizing and elevation. Each target maps the same role names to native representation:

- [`targets/next/app/page.tsx`](targets/next/app/page.tsx) uses CSS custom-property role names and web interaction structure;
- [`targets/flutter/lib/main.dart`](targets/flutter/lib/main.dart) maps roles to `ThemeData` and adapts navigation to available width;
- [`targets/swiftui/DryvProofApp.swift`](targets/swiftui/DryvProofApp.swift) maps roles through environment-aware SwiftUI values.

Run:

```bash
python3 source/engine/python/engine/tests/fixtures/interaction/tests/check.py
bun build source/engine/python/engine/tests/fixtures/interaction/targets/next/app/page.tsx --external react --outdir /tmp/dryv-next-proof
(cd source/engine/python/engine/tests/fixtures/interaction/targets/flutter && flutter pub get && flutter analyze)
```

The checker validates the shared inputs, required role/mode coverage and that every target probe exercises the same interaction/state inventory. It does not claim framework compilation. Flutter formatting is checked separately with `dart format --output=none --set-exit-if-changed` when the SDK is available. SwiftUI compilation requires Xcode and remains an explicit limitation in the guess log.
