// JSON log lines on stdout with the same fields as the API: timestamp, level, service, message,
// request_id. Never pass a password, a token or an email address in `fields`.

export type Level = "INFO" | "WARNING" | "ERROR";

export function formatLog(
  level: Level,
  message: string,
  fields: Record<string, unknown> = {},
  now = new Date(),
): string {
  return JSON.stringify({
    timestamp: now.toISOString(),
    level,
    service: process.env.SERVICE_NAME ?? "web",
    message,
    ...fields,
  });
}

export function log(level: Level, message: string, fields: Record<string, unknown> = {}): void {
  const line = formatLog(level, message, fields);
  if (level === "ERROR") console.error(line);
  else console.log(line);
}
