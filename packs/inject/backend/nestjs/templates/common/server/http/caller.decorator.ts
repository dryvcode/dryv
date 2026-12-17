import { createParamDecorator, type ExecutionContext } from "@nestjs/common";

/**
 * Who is calling: the values the operation's policies produced for this request, by policy and
 * name. Whatever authenticates the request (a guard or middleware) sets `request.caller`; a request
 * nobody authenticated has no trusted values, so a use case that needs one refuses it.
 */
export interface Caller {
  readonly trusted: Readonly<
    Record<string, Readonly<Record<string, string | number | boolean>>>
  >;
}

export const CallerOf = createParamDecorator(
  (_data: unknown, context: ExecutionContext): Caller => {
    const request = context.switchToHttp().getRequest<{ caller?: Caller }>();
    return request.caller ?? { trusted: {} };
  },
);
