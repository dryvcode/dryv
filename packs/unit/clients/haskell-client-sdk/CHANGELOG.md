# Changelog

## 0.1.4

- Module names come from the pack path; the own file has no relative path, so these templates did not render.

## 0.1.3

- Removed the literal `package.name`, which the manifest contract rejects; the pack could not be planned. Generated output is unchanged.

## 0.1.2

- Several fields bound to the body are sent as one JSON object; only the first one was sent before.

## 0.1.0

- Initial Haskell http-client/Aeson SDK.
