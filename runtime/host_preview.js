// This module is served with the pinned SDK's player.js in the MCP App iframe.
let nextId = 0;
let availableModes;
let displayMode = 'inline';
let player, observer, observation, showObservation, closed = false;
const pending = new Map();

function notify(method, params) {
  parent.postMessage({ jsonrpc: '2.0', method, params }, '*');
}

function request(method, params) {
  const id = ++nextId;
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => {
      pending.delete(id);
      reject(new Error('Preview host timed out'));
    }, 8000);
    pending.set(id, { resolve, reject, timeout });
    parent.postMessage({ jsonrpc: '2.0', id, method, params }, '*');
  });
}

function updateContext(context) {
  if (Array.isArray(context?.availableDisplayModes)) availableModes = context.availableDisplayModes;
  if (context?.displayMode) displayMode = context.displayMode;
}

function dispose() {
  closed = true;
  observer?.disconnect();
  player?.dispose();
  observation = undefined;
  for (const { reject, timeout } of pending.values()) {
    clearTimeout(timeout);
    reject(new Error('Preview closed'));
  }
  pending.clear();
}

addEventListener('pagehide', dispose, { once: true });
addEventListener('message', ({ source, data }) => {
  if (source !== parent || data?.jsonrpc !== '2.0') return;
  if (closed && data.method !== 'ui/resource-teardown') return;
  if (data.method === 'ui/notifications/host-context-changed') updateContext(data.params);
  if (data.method === 'ui/notifications/tool-result') {
    const blocks = data.params?.content;
    const last = Array.isArray(blocks) && blocks.findLast(block => block.type === 'image' &&
      ['image/png', 'image/jpeg', 'image/webp'].includes(block.mimeType) && typeof block.data === 'string');
    if (last) {
      observation = { available: true, generation: 'observation', name: '本次操作截图', image: last.data };
      showObservation?.();
    }
  }
  if (data.method === 'ui/resource-teardown') {
    dispose();
    parent.postMessage({ jsonrpc: '2.0', id: data.id, result: {} }, '*');
  }
  if (data.method || !pending.has(data.id)) return;
  const { resolve, reject, timeout } = pending.get(data.id);
  clearTimeout(timeout);
  pending.delete(data.id);
  if (data.error) reject(new Error(data.error.message));
  else resolve(data.result);
});

async function openView() {
  const ready = await request('ui/initialize', {
    protocolVersion: '2026-01-26', appInfo: { name: 'openJiuwen Computer Use', version: '1.0' },
    appCapabilities: { availableDisplayModes: ['inline', 'pip'] },
  });
  if (closed) return;
  updateContext(ready.hostContext);
  notify('ui/notifications/initialized', {});
  const stream = mcpPreview({ readResource: params => request('resources/read', params) });
  const frames = { subscribe(receive) {
    let live = false;
    showObservation = () => { if (!live && observation) receive(observation); };
    showObservation();
    const disconnect = stream.subscribe(frame => {
      live = Boolean(frame.available && frame.image);
      receive(live || !observation ? frame : observation);
    });
    return () => { showObservation = undefined; disconnect(); };
  } };
  player = ComputerUsePreview.mount(document.body, frames, {
    async requestDisplayMode() {
      const mode = displayMode === 'pip' ? 'inline' : 'pip';
      // This Web host accepts PiP with an empty initial context. An explicit mode list takes precedence.
      if (availableModes === undefined || availableModes.includes(mode)) {
        try {
          const result = await request('ui/request-display-mode', { mode });
          if (result?.mode) displayMode = result.mode;
        } catch { /* A closing iframe or declined request leaves presentation with the host. */ }
      }
      return true;
    },
  });
  let lastHeight;
  observer = new ResizeObserver(() => {
    const height = Math.ceil(document.body.getBoundingClientRect().height);
    if (height !== lastHeight) notify('ui/notifications/size-changed', { height });
    lastHeight = height;
  });
  observer.observe(document.body);
}
openView().catch(dispose);
