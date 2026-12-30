export const $ = (id) => document.getElementById(id);

export function element(tag, properties = {}, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

export function showError(node, error) {
  node.textContent = error ? (error.message ?? String(error)) : "";
  node.hidden = !error;
}

export function fillSelect(select, options, value) {
  select.replaceChildren(
    ...options.map((option) => element("option", { value: option.value, textContent: option.label })),
  );
  select.value = String(value);
}

/** Draw a group of radio buttons and call `onPick` with the new value. */
export function fillSwitch(container, name, options, value, onPick) {
  container.replaceChildren(
    ...options.map((option) => {
      const input = element("input", {
        type: "radio",
        name,
        value: option.value,
        checked: option.value === value,
        onchange: () => onPick(option.value),
      });
      return element("label", {}, input, option.label);
    }),
  );
}
