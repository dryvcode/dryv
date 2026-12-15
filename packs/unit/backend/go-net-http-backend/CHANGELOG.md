# Changelog

## 0.1.3

- Handlers that parse no value no longer fail to compile on an unused `fmt` import.

## 0.1.2

- Several fields bound to the body are decoded from one JSON object; the body was read once per field before.

## 0.1.0

- Initial standard-library Go net/http backend package.
