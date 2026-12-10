"use strict";

async function render() {
  const panel = document.getElementById("endpoints");
  try {
    const response = await fetch("/openapi.json");
    if (!response.ok) throw new Error("The schema is unavailable.");
    const schema = await response.json();
    panel.replaceChildren();
    for (const [path, operations] of Object.entries(schema.paths)) {
      for (const [method, operation] of Object.entries(operations)) {
        const detail = document.createElement("details");
        detail.className = "record";
        const label = document.createElement("summary");
        label.textContent = method.toUpperCase() + " " + path + " · " + operation.summary;
        const spec = document.createElement("pre");
        spec.textContent = JSON.stringify({
          parameters: operation.parameters, requestBody: operation.requestBody, responses: operation.responses
        }, null, 2);
        spec.tabIndex = 0;
        spec.className = "openapi-json";
        detail.append(label, spec);
        panel.append(detail);
      }
    }
  } catch (error) {
    panel.textContent = error.message;
  }
}

render();
