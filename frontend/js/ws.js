(function () {
  let socket = null;
  let reconnectTimer = null;

  function connectWebSocket() {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws/orders`;

    socket = new WebSocket(wsUrl);

    socket.addEventListener("open", () => {
      if (typeof setConnectionIndicator === "function") {
        setConnectionIndicator(true, "Live Updates Active");
      }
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

    socket.addEventListener("close", () => {
      if (typeof setConnectionIndicator === "function") {
        setConnectionIndicator(false, "Reconnecting...");
      }
      if (reconnectTimer) clearTimeout(reconnectTimer);
      reconnectTimer = setTimeout(connectWebSocket, 3000);
    });

    socket.addEventListener("error", () => {
      socket?.close();
    });
  }

  window.connectOrdersWebSocket = connectWebSocket;
})();
