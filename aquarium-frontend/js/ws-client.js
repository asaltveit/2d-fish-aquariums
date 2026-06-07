export class AquariumWsClient {
  constructor(aquariumId, onMessage) {
    this._id      = aquariumId;
    this._onMsg   = onMessage;
    this._ws      = null;
    this._delay   = 1000;
    this._stopped = false;
  }
  connect() {
    if (this._stopped) return;
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    const ws    = new WebSocket(`${proto}://${location.host}/ws/${this._id}`);
    this._ws    = ws;
    ws.onopen    = () => { this._delay = 1000; };
    ws.onmessage = (ev) => {
      try { this._onMsg(JSON.parse(ev.data)); } catch {}
    };
    ws.onclose   = () => {
      if (this._stopped) return;
      setTimeout(() => { this._delay = Math.min(this._delay*1.5,15000); this.connect(); }, this._delay);
    };
    ws.onerror   = () => ws.close();
  }
  stop() { this._stopped = true; this._ws?.close(); }
}
