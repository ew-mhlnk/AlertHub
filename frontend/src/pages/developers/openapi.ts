// Разбор контракта OpenAPI для страницы «Справочник API»: список методов и пример тела запроса по схеме.
import { parse } from "yaml";

type Json = Record<string, unknown>;

export interface Parameter {
  name: string;
  in: "path" | "query" | "header";
  required: boolean;
  description: string;
}

export interface Operation {
  id: string;
  method: string;
  path: string;
  tag: string;
  summary: string;
  description: string;
  scope: string | null;
  parameters: Parameter[];
  body: unknown;
  responses: { code: string; description: string }[];
}

const METHODS = ["get", "post", "put", "delete", "patch"];

export function parseContract(text: string): Operation[] {
  const document = parse(text) as Json;
  const operations: Operation[] = [];
  for (const [path, item] of Object.entries((document["paths"] ?? {}) as Record<string, Json>)) {
    for (const method of METHODS.filter((name) => name in item)) {
      operations.push(operation(document, path, method, item[method] as Json));
    }
  }
  return operations;
}

function operation(document: Json, path: string, method: string, raw: Json): Operation {
  const tags = (raw["tags"] ?? ["other"]) as string[];
  const parameters = ((raw["parameters"] ?? []) as Json[]).map((item) => resolve(document, item) as Json);
  const content = (resolve(document, raw["requestBody"]) as Json | undefined)?.["content"] as Json | undefined;
  const schema = (content?.["application/json"] as Json | undefined)?.["schema"];
  const responses = Object.entries((raw["responses"] ?? {}) as Record<string, Json>).map(([code, value]) => ({
    code,
    description: String((resolve(document, value) as Json)["description"] ?? ""),
  }));
  return {
    id: String(raw["operationId"] ?? `${method} ${path}`),
    method: method.toUpperCase(),
    path,
    tag: tags[0] ?? "other",
    summary: String(raw["summary"] ?? ""),
    description: String(raw["description"] ?? ""),
    scope: typeof raw["x-scope"] === "string" ? raw["x-scope"] : null,
    parameters: parameters.map((item) => ({
      name: String(item["name"]),
      in: item["in"] as Parameter["in"],
      required: item["required"] === true,
      description: String(item["description"] ?? ""),
    })),
    body: schema === undefined ? undefined : sample(document, schema, 0),
    responses,
  };
}

function resolve(document: Json, value: unknown): unknown {
  if (typeof value !== "object" || value === null || !("$ref" in value)) {
    return value;
  }
  const ref = String((value as Json)["$ref"]);
  if (!ref.startsWith("#/")) {
    return {};
  }
  return ref
    .slice(2)
    .split("/")
    .reduce<unknown>((node, key) => (node as Json | undefined)?.[key], document);
}

/** Пример значения по схеме: example/default/enum, иначе заглушка по типу. Внешние схемы ($ref на файл) пропускаются. */
export function sample(document: Json, raw: unknown, depth: number): unknown {
  const schema = resolve(document, raw) as Json | undefined;
  if (schema === undefined || depth > 6) {
    return null;
  }
  const examples = schema["examples"];
  if (Array.isArray(examples) && examples.length > 0) {
    return examples[0];
  }
  for (const key of ["example", "default", "const"]) {
    if (key in schema) {
      return schema[key];
    }
  }
  if (Array.isArray(schema["enum"])) {
    return schema["enum"][0];
  }
  const variants = (schema["oneOf"] ?? schema["anyOf"] ?? schema["allOf"]) as unknown[] | undefined;
  if (variants !== undefined) {
    return sample(document, variants[0], depth + 1);
  }
  return byType(document, schema, depth);
}

function byType(document: Json, schema: Json, depth: number): unknown {
  const type = Array.isArray(schema["type"]) ? schema["type"][0] : schema["type"];
  if (type === "object" || "properties" in schema) {
    const properties = (schema["properties"] ?? {}) as Record<string, unknown>;
    return Object.fromEntries(
      Object.entries(properties).map(([key, value]) => [key, sample(document, value, depth + 1)]),
    );
  }
  if (type === "array") {
    return [sample(document, schema["items"], depth + 1)];
  }
  if (type === "integer" || type === "number") {
    return 0;
  }
  if (type === "boolean") {
    return false;
  }
  return schema["format"] === "uuid" ? "00000000-0000-0000-0000-000000000000" : "";
}
