(function () {
  let socket = null;
  let reconnectTimer = null;
  let shouldReconnect = false;
  let hasConnectedOnce = false;

  function connectWebSocket() {
    const token = window.api?.getToken?.();
    if (!token) {
      return;
    }

    shouldReconnect = true;
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) {
      return;
    }

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws/orders?token=${encodeURIComponent(token)}`;

    socket = new WebSocket(wsUrl);

    socket.addEventListener("open", () => {
      if (typeof setConnectionIndicator === "function") {
        setConnectionIndicator(true, "Live Updates Active");
      }
      if (hasConnectedOnce && typeof window.refreshAllData === "function") {
        window.refreshAllData();
      }
      hasConnectedOnce = true;
    });

    socket.addEventListener("message", (event) => {
      try {
        const payload = JSON.parse(event.data);
        if (typeof window.handleRealtimeEvent === "function") {
          window.handleRealtimeEvent(payload);
        }
      } catch (err) {
        console.error("Invalid WebSocket message:", err);
      }
    });

    socket.addEventListener("close", (event) => {
      socket = null;
      if (event.code === 1008) {
        shouldReconnect = false;
        if (typeof window.handleUnauthorized === "function") {
          window.handleUnauthorized("WebSocket authentication failed");
        }
        return;
      }
      if (typeof setConnectionIndicator === "function") {
        setConnectionIndicator(false, shouldReconnect ? "Reconnecting..." : "Disconnected");
      }
      if (shouldReconnect) {
        if (reconnectTimer) clearTimeout(reconnectTimer);
        reconnectTimer = setTimeout(connectWebSocket, 3000);
      }
    });

    socket.addEventListener("error", () => {
      socket?.close();
    });
  }

  function disconnectWebSocket() {
    shouldReconnect = false;
    hasConnectedOnce = false;
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    if (socket) {
      socket.close();
      socket = null;
    }
  }

  window.connectOrdersWebSocket = connectWebSocket;
  window.disconnectOrdersWebSocket = disconnectWebSocket;
})();
