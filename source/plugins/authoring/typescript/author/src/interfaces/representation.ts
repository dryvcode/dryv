import type {
  RepresentationKind,
  RepresentationState,
} from "#/contracts/index";
import { requireText } from "#/foundation/metadata";

export class Representation {
  readonly #state: RepresentationState;

  constructor(kind: RepresentationKind, mediaType?: string) {
    this.#state = {
      kind,
      ...(mediaType === undefined
        ? {}
        : { mediaType: requireText(mediaType, "media type") }),
    };
  }

  toState(): RepresentationState {
    return { ...this.#state };
  }
}

export function representation(
  kind: RepresentationKind,
  mediaType?: string,
): Representation {
  return new Representation(kind, mediaType);
}

export const json = (mediaType?: string): Representation =>
  representation("json", mediaType);
export const xml = (mediaType?: string): Representation =>
  representation("xml", mediaType);
export const csv = (mediaType?: string): Representation =>
  representation("csv", mediaType);
export const text = (mediaType?: string): Representation =>
  representation("text", mediaType);
export const bytes = (mediaType?: string): Representation =>
  representation("bytes", mediaType);
export const eventStream = (mediaType?: string): Representation =>
  representation("event-stream", mediaType);
export const jsonLines = (mediaType?: string): Representation =>
  representation("json-lines", mediaType);
export const jsonSeq = (mediaType?: string): Representation =>
  representation("json-seq", mediaType);
export const problem = (mediaType?: string): Representation =>
  representation("problem", mediaType);
