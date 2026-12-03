export function openPrinter({ serverContext }) {
  const params = new URLSearchParams({
    model: serverContext.model,
    item: String(serverContext.item_id)
  });
  window.location.assign(`/__fichero__/print?${params}`);
}
