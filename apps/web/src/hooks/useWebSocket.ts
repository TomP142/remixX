"use client";

import { useEffect, useRef, useCallback } from "react";
import { usePipelineStore } from "@/stores/pipelineStore";
import type { PipelineMessage } from "@/types";

const WS_URL = process.env.NEXT_PUBLIC_API_URL?.replace(/^http/, "ws") || "ws://localhost:8000";

const RECONNECT_DELAY_MS = 3000;
const MAX_RECONNECT_ATTEMPTS = 10;

export function useWebSocket(projectId: string | null) {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectAttemptsRef = useRef(0);
  const reconnectTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const unmountedRef = useRef(false);

  const setMessage = usePipelineStore((s) => s.setMessage);
  const setConnected = usePipelineStore((s) => s.setConnected);
  const reset = usePipelineStore((s) => s.reset);

  const connect = useCallback(() => {
    if (!projectId || unmountedRef.current) return;
    if (reconnectAttemptsRef.current >= MAX_RECONNECT_ATTEMPTS) return;

    const url = `${WS_URL}/ws/${projectId}`;

    try {
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        reconnectAttemptsRef.current = 0;
        setConnected(true);
      };

      ws.onmessage = (event: MessageEvent) => {
        try {
          const data = JSON.parse(event.data as string) as PipelineMessage;
          setMessage(data.stage, data.progress, data.message);
        } catch {
          // Ignore malformed messages
        }
      };

      ws.onclose = () => {
        setConnected(false);
        wsRef.current = null;

        if (!unmountedRef.current && reconnectAttemptsRef.current < MAX_RECONNECT_ATTEMPTS) {
          reconnectAttemptsRef.current += 1;
          reconnectTimeoutRef.current = setTimeout(connect, RECONNECT_DELAY_MS);
        }
      };

      ws.onerror = () => {
        // onclose will fire after onerror, handling reconnect there
        ws.close();
      };
    } catch {
      // WebSocket construction failed
    }
  }, [projectId, setMessage, setConnected]);

  useEffect(() => {
    unmountedRef.current = false;
    reconnectAttemptsRef.current = 0;

    if (projectId) {
      connect();
    }

    return () => {
      unmountedRef.current = true;

      if (reconnectTimeoutRef.current !== null) {
        clearTimeout(reconnectTimeoutRef.current);
        reconnectTimeoutRef.current = null;
      }

      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }

      reset();
    };
  }, [projectId, connect, reset]);
}
