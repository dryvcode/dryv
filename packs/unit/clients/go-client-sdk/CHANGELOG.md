# Changelog

## 0.1.3

- An operation whose name is also a model it uses is generated with a `Call` suffix, and same-named operations of different groups carry the group name; the package did not compile before.

## 0.1.2

- Several fields bound to the body are sent as one JSON object; only the last one was sent before.

## 0.1.0

- Initial Go client SDK pack.
