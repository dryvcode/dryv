import {
  type ActivityEvent,
  ActivityStreamRef,
} from "#root/src/contracts/session.js";
import { projectSessionId } from "#root/src/workspace/session.js";
import { DryvApiClient } from "./client.ts";
import { type ActivityListener, DryvClientSession } from "./session.ts";

export interface ConnectedProjectSession {
  readonly client: DryvApiClient;
  readonly session: DryvClientSession;
  readonly projectSessionId: string;
  readonly subscriptionId: string;
}

export interface ConnectProjectSessionOptions {
  readonly onActivity?: ActivityListener;
  readonly afterSequence?: number | null;
}

export async function connectProjectSession(
  apiUrl: string,
  root: string,
  options: ConnectProjectSessionOptions = {},
): Promise<ConnectedProjectSession> {
  const client = new DryvApiClient(apiUrl);
  const projectId = await projectSessionId(root);
  const session = await DryvClientSession.connect(apiUrl);
  if (options.onActivity !== undefined) session.onActivity(options.onActivity);

  try {
    const subscription = await session.subscribe(
      new ActivityStreamRef("project", projectId),
      options.afterSequence ?? null,
    );
    client.bindActivity({
      clientSessionId: session.sessionId,
      projectSessionId: projectId,
    });
    return {
      client,
      session,
      projectSessionId: projectId,
      subscriptionId: subscription.subscriptionId,
    };
  } catch (error: unknown) {
    await session.close();
    throw error;
  }
}

export function activitySummary(event: ActivityEvent): string {
  const details: string[] = [];
  if (event.state !== null) details.push(event.state);
  if (event.artifactCount !== null)
    details.push(`${event.artifactCount} artifacts`);
  if (event.recordCount !== null) details.push(`${event.recordCount} records`);
  if (event.serverName !== null) details.push(event.serverName);
  if (event.message !== null) details.push(event.message);
  return details.length === 0
    ? event.kind
    : `${event.kind} — ${details.join(" · ")}`;
}
