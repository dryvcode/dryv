# Changelog

## 0.1.4

- Close the input decoder loop and align each generated binding inside its route handler.

## 0.1.3

- Module names come from the pack path; the own file has no relative path, so these templates did not render.

## 0.1.2

- Removed the literal `package.name`, which the manifest contract rejects; the pack could not be planned. Generated output is unchanged.

## 0.1.0

- Initial Scotty 0.30 backend package.
