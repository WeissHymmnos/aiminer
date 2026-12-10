import { useEffect, useState } from 'react';
import {
  getBearerlessToken,
  getStoredToken,
  TOKEN_CHANGED_EVENT,
  TOKEN_STORAGE_KEY,
} from './api';

export type SocketEvent = Record<string, unknown>;
export type SocketStatus = 'connecting' | 'open' | 'closed' | 'error';

function trimTrailingSlash(value: string) {
  return value.replace(/\/+$/, '');
}

function getSocketOrigin() {
  const configuredWsBase = import.meta.env.VITE_WS_BASE_URL?.trim();
  if (configuredWsBase) {
    return trimTrailingSlash(configuredWsBase);
  }

  const configuredApiBase = import.meta.env.VITE_API_BASE_URL?.trim();
  if (configuredApiBase) {
    try {
      const apiUrl = new URL(configuredApiBase);
      apiUrl.protocol = apiUrl.protocol === 'https:' ? 'wss:' : 'ws:';
      return apiUrl.origin;
    } catch {
      // Relative API bases should continue to use the current origin.
    }
  }

  const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
  return `${protocol}://${window.location.host}`;
}

function getSocketUrl(token: string) {
  const url = new URL(`${getSocketOrigin()}/ws`);
  const apiKey = getBearerlessToken(token);
  if (apiKey) {
    url.searchParams.set('token', apiKey);
  }
  return url.toString();
}

function useStoredTokenSnapshot() {
  const [token, setToken] = useState(() => getStoredToken());

  useEffect(() => {
    const refreshToken = () => setToken(getStoredToken());
    const handleTokenChange = (event: Event) => {
      const detail = (event as CustomEvent<{ token?: string }>).detail;
      setToken(detail?.token ?? getStoredToken());
    };
    const handleStorage = (event: StorageEvent) => {
      if (event.key === TOKEN_STORAGE_KEY || event.key === null) {
        refreshToken();
      }
    };

    window.addEventListener(TOKEN_CHANGED_EVENT, handleTokenChange);
    window.addEventListener('storage', handleStorage);
    return () => {
      window.removeEventListener(TOKEN_CHANGED_EVENT, handleTokenChange);
      window.removeEventListener('storage', handleStorage);
    };
  }, []);

  return token;
}

export function useSocketFeed() {
  const token = useStoredTokenSnapshot();
  const [events, setEvents] = useState<SocketEvent[]>([]);
  const [status, setStatus] = useState<SocketStatus>('connecting');

  useEffect(() => {
    let active = true;
    let retry = 1000;
    let socket: WebSocket | null = null;
    let pingTimer = 0;
    let reconnectTimer = 0;
    let hadError = false;
    setEvents([]);

    function connect() {
      if (!active) return;
      let currentSocket: WebSocket;
      try {
        currentSocket = new WebSocket(getSocketUrl(token));
      } catch {
        setStatus('error');
        return;
      }

      hadError = false;
      setStatus('connecting');

      socket = currentSocket;

      socket.onmessage = (event) => {
        if (!active || socket !== currentSocket) return;
        if (event.data === 'pong') return;
        try {
          const payload = JSON.parse(event.data) as SocketEvent;
          if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
            return;
          }
          setEvents((previous) => {
            const next = [...previous, payload];
            return next.length > 500 ? next.slice(-500) : next;
          });
          retry = 1000;
        } catch (e) {
          console.warn('[WebSocket] Failed to parse message', e);
        }
      };

      socket.onopen = () => {
        if (!active || socket !== currentSocket) return;
        console.log('[WebSocket] Connection established');
        setStatus('open');
        retry = 1000;
        pingTimer = window.setInterval(() => {
          if (active && currentSocket.readyState === WebSocket.OPEN) {
            currentSocket.send('ping');
          }
        }, 15000);
      };

      socket.onclose = (event) => {
        if (!active || socket !== currentSocket) return;
        setStatus(hadError ? 'error' : 'closed');
        window.clearInterval(pingTimer);

        console.log(
          `[WebSocket] Closed (code: ${event.code}). Retrying in ${retry}ms...`,
        );
        reconnectTimer = window.setTimeout(connect, retry);
        retry = Math.min(retry * 2, 15000);
      };

      socket.onerror = () => {
        if (!active || socket !== currentSocket) return;
        console.error('[WebSocket] Connection error');
        hadError = true;
        setStatus('error');
        currentSocket.close();
      };
    }

    connect();
    return () => {
      active = false;
      window.clearInterval(pingTimer);
      window.clearTimeout(reconnectTimer);
      if (socket) socket.close();
    };
  }, [token]);

  return { events, status };
}
