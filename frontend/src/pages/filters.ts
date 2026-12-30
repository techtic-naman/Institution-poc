/** Starting filters from the address, for example #/cases?severity=critical */
export function startFilters<T extends Record<string, string>>(defaults: T): T {
  const params = new URLSearchParams(window.location.hash.split("?")[1] ?? "");
  return Object.fromEntries(Object.entries(defaults).map(([k, v]) => [k, params.get(k) ?? v])) as T;
}
