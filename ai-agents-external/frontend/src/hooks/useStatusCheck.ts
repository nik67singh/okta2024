import { useState, useEffect } from "react";

export default function useStatusCheck(backendEndpoint: string): {
  loading: boolean;
  reachable: boolean;
} {
  const [loading, setLoading] = useState(true);
  const [reachable, setReachable] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5000);

    fetch(`${backendEndpoint}/v1/status/ping`, {
      credentials: "omit",
      signal: controller.signal,
    })
      .then((res) => {
        if (controller.signal.aborted) return;
        setReachable(res.ok);
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setReachable(false);
      })
      .finally(() => {
        clearTimeout(timeout);
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => {
      clearTimeout(timeout);
      controller.abort();
    };
  }, [backendEndpoint]);

  return { loading, reachable };
}
