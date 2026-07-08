import { useEffect, useRef, useCallback, useState } from "react";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import { WebLinksAddon } from "@xterm/addon-web-links";
import "@xterm/xterm/css/xterm.css";

interface SSHTerminalProps {
  host: string;
  username: string;
  password: string;
  port?: number;
  /** Called when the SSH connection closes or errors */
  onDisconnect?: (reason: string) => void;
}

export default function SSHTerminal({
  host,
  username,
  password,
  port = 22,
  onDisconnect,
}: SSHTerminalProps) {
  const termRef = useRef<HTMLDivElement>(null);
  const terminalRef = useRef<Terminal | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const fitRef = useRef<FitAddon | null>(null);
  const [status, setStatus] = useState<"connecting" | "connected" | "disconnected">("connecting");

  const connect = useCallback(() => {
    if (!termRef.current) return;

    // Create terminal
    const term = new Terminal({
      cursorBlink: true,
      fontSize: 14,
      fontFamily: "'JetBrains Mono', 'Fira Code', 'Cascadia Code', monospace",
      theme: {
        background: "#1a1b26",
        foreground: "#a9b1d6",
        cursor: "#c0caf5",
        selectionBackground: "#33467c",
        black: "#32344a",
        red: "#f7768e",
        green: "#9ece6a",
        yellow: "#e0af68",
        blue: "#7aa2f7",
        magenta: "#ad8ee6",
        cyan: "#449dab",
        white: "#787c99",
        brightBlack: "#444b6a",
        brightRed: "#ff7a93",
        brightGreen: "#b9f27c",
        brightYellow: "#ff9e64",
        brightBlue: "#7da6ff",
        brightMagenta: "#bb9af7",
        brightCyan: "#0db9d7",
        brightWhite: "#acb0d0",
      },
      convertEol: true,
      scrollback: 5000,
    });

    const fitAddon = new FitAddon();
    const webLinksAddon = new WebLinksAddon();
    term.loadAddon(fitAddon);
    term.loadAddon(webLinksAddon);
    term.open(termRef.current);
    fitAddon.fit();

    terminalRef.current = term;
    fitRef.current = fitAddon;

    term.writeln("\x1b[33mConnecting to " + username + "@" + host + ":" + port + "...\x1b[0m");

    // WebSocket connection
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws/ssh`;
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      // Send connection params
      ws.send(
        JSON.stringify({
          host,
          username,
          password,
          port,
          cols: term.cols,
          rows: term.rows,
        })
      );
    };

    ws.onmessage = (event) => {
      const data = event.data;
      // Check for JSON control messages
      if (typeof data === "string" && data.startsWith("{")) {
        try {
          const msg = JSON.parse(data);
          if (msg.type === "connected") {
            setStatus("connected");
            term.writeln("\x1b[32mConnected!\x1b[0m\r\n");
            return;
          }
          if (msg.type === "error") {
            setStatus("disconnected");
            term.writeln("\r\n\x1b[31mError: " + msg.message + "\x1b[0m");
            onDisconnect?.(msg.message);
            return;
          }
        } catch {
          // Not JSON, treat as terminal output
        }
      }
      term.write(data);
    };

    ws.onclose = () => {
      setStatus("disconnected");
      term.writeln("\r\n\x1b[33mConnection closed.\x1b[0m");
      onDisconnect?.("Connection closed");
    };

    ws.onerror = () => {
      setStatus("disconnected");
      term.writeln("\r\n\x1b[31mWebSocket error.\x1b[0m");
      onDisconnect?.("WebSocket error");
    };

    // Forward keystrokes to WebSocket
    term.onData((data) => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(data);
      }
    });

    // Handle terminal resize
    term.onResize(({ cols, rows }) => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "resize", cols, rows }));
      }
    });

    // Window resize handler
    const handleResize = () => {
      fitAddon.fit();
    };
    window.addEventListener("resize", handleResize);

    return () => {
      window.removeEventListener("resize", handleResize);
      ws.close();
      term.dispose();
    };
  }, [host, username, password, port, onDisconnect]);

  useEffect(() => {
    const cleanup = connect();
    return () => cleanup?.();
  }, [connect]);

  // Refit when container becomes visible
  useEffect(() => {
    const observer = new ResizeObserver(() => {
      fitRef.current?.fit();
    });
    if (termRef.current) {
      observer.observe(termRef.current);
    }
    return () => observer.disconnect();
  }, []);

  return (
    <div className="relative rounded-lg overflow-hidden border border-gray-700">
      {/* Status bar */}
      <div className="flex items-center justify-between px-3 py-1.5 bg-gray-900 border-b border-gray-700">
        <div className="flex items-center gap-2">
          <div
            className={`w-2 h-2 rounded-full ${
              status === "connected"
                ? "bg-green-400"
                : status === "connecting"
                ? "bg-yellow-400 animate-pulse"
                : "bg-red-400"
            }`}
          />
          <span className="text-xs font-mono text-gray-400">
            {status === "connected"
              ? `${username}@${host}`
              : status === "connecting"
              ? "Connecting..."
              : "Disconnected"}
          </span>
        </div>
        <span className="text-xs text-gray-500">SSH Terminal</span>
      </div>
      {/* Terminal container */}
      <div
        ref={termRef}
        className="w-full"
        style={{ height: "400px", backgroundColor: "#1a1b26" }}
      />
    </div>
  );
}
