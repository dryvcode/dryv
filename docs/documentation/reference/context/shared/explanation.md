# NoteContext

`NoteContext` carries advisory notes attached to semantic subjects or structural metadata.

## Fields

| Path   | Type                                                                                                        | Meaning            |
| ------ | ----------------------------------------------------------------------------------------------------------- | ------------------ |
| `kind` | `summary\|explanation\|note\|warning\|important\|advice\|comment\|example\|security\|usage\|implementation` | Advisory category. |
| `text` | `string`                                                                                                    | Human explanation. |

Explanations are documentation and generation guidance. They are not hidden policy, validation, ownership or routing rules.
