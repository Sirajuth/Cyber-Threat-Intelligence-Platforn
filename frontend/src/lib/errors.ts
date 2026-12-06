/**
 * Map backend errors to concise, operator-safe messages.
 *
 * Technical details (stack traces, internal hosts, raw exception text) stay in
 * sanitized backend logs; the UI shows only mapped, human-readable text. This
 * never echoes a raw 401 body or internal exception message.
 */

export function mapBackendError(err: unknown): string {
  if (err instanceof TypeError) {
    return "Network error. Check your connection and try again.";
  }
  if (err instanceof Error) {
    const msg = err.message || "";
    // Error messages look like "API <status>: <body>". Map by status code.
    const match = msg.match(/^API (\d{3}):?([\s\S]*)$/);
    if (match) {
      const status = Number(match[1]);
      return mapStatus(status);
    }
    return "Something went wrong. Please try again.";
  }
  return "Something went wrong. Please try again.";
}

function mapStatus(status: number): string {
  switch (status) {
    case 400:
      return "The request was invalid. Please check your input.";
    case 401:
      return "Administrator access denied. Unlock with a valid admin token.";
    case 403:
      return "You do not have permission to perform this action.";
    case 404:
      return "The requested item was not found.";
    case 409:
      return "This action conflicts with the current state.";
    case 422:
      return "Please correct the highlighted fields and try again.";
    case 429:
      return "Too many requests. Please wait a moment and try again.";
    case 503:
      return "This feature is currently unavailable. Contact your administrator.";
    default:
      return "Something went wrong. Please try again.";
  }
}
