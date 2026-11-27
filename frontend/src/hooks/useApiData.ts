import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "../api/client";

interface ApiState<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
}

/** Small data-fetching hook with loading/error states and manual retry.
Requests are aborted when the path changes or the component unmounts. */
export function useApiData<T>(path: string | null): ApiState<T> & { retry: () => void } {
  const [state, setState] = useState<ApiState<T>>({ data: null, error: null, loading: path !== null });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (path === null) {
      setState({ data: null, error: null, loading: false });
      return;
    }
    const controller = new AbortController();
    setState({ data: null, error: null, loading: true });
    api
      .get<T>(path, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setState({ data, error: null, loading: false });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({
          data: null,
          error:
            error instanceof ApiError
              ? error
              : new ApiError(0, "unexpected_error", "Unexpected error while loading data."),
          loading: false,
        });
      });
    return () => controller.abort();
  }, [path, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { ...state, retry };
}
