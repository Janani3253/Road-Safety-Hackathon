export function createSingleFlight<T>(
  operation: () => Promise<T>,
): () => Promise<T | undefined> {
  let inFlight: Promise<T> | undefined;

  return () => {
    if (inFlight) return Promise.resolve(undefined);

    const request = Promise.resolve().then(operation);
    inFlight = request;

    return request.finally(() => {
      if (inFlight === request) inFlight = undefined;
    });
  };
}
