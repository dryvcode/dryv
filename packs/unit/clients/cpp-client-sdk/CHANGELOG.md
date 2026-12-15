# Changelog

## 0.1.4

- Removed the literal `package.name`, which the manifest contract rejects; the pack could not be planned. Generated output is unchanged.

## 0.1.3

- Several fields bound to the body are sent as one JSON object; only the last one was sent before.

## 0.1.2

- Input types of operations that share a name across groups carry the group name.

## 0.1.0

- Initial C++20 cpr/nlohmann-json client SDK.
