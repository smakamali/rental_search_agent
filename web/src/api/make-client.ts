import type { SearchClient } from "./client";
import { createServiceClient } from "./service-client";

/** The one place that decides where homes come from. The samples are left out of a service build. */
export function makeClient(): SearchClient {
  if (process.env.NEXT_PUBLIC_DATA !== "sample") return createServiceClient();
  const samples = import("@/sample/sample-client").then(({ createSampleClient }) => createSampleClient());
  return {
    list: async () => (await samples).list(),
    create: async () => (await samples).create(),
    get: async (id) => (await samples).get(id),
    async *run(...run) {
      yield* (await samples).run(...run);
    },
    async *send(...sent) {
      yield* (await samples).send(...sent);
    },
    async *follow(...run) {
      yield* (await samples).follow(...run);
    },
    cancel: async (runId) => (await samples).cancel(runId),
    regions: async () => (await samples).regions(),
    summary: async (...home) => (await samples).summary(...home),
    route: async (...trip) => (await samples).route(...trip),
    update: async (...change) => (await samples).update(...change),
    remove: async (id) => (await samples).remove(id),
    exportUrl: () => null,
    account: null,
  };
}
