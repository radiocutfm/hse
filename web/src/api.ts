export type Source = { code: string; title: string; revision: string; text: string };
export const roleLabels = { responsable: "Responsable", campo: "Responsable de operación en campo" };
export type User = { username: string; role: keyof typeof roleLabels };

export type Change = { step: string; title: string; before: string; after: string; quote: string };

// Un cambio informado puede tocar varios pasos. Se decide todo junto.
export type Proposal = {
  id: number;
  version: number;
  reason: string;
  site: string;
  previous_site: string;
  changes: Change[];
  decision: "pending" | "accepted" | "edited" | "rejected";
  decided_by: string;
  result_version: number | null;
};

type Reply = {
  text?: string;
  error?: string;
  proposal?: Proposal | null;
  sources?: Source[];
  ats_target?: string | null;
  ats_excerpt?: { title: string; markdown: string } | null;
  operation_started?: number;
  operation_closing?: number;
};

export type ChatTurn = {
  id: number;
  author: string;
  role: User["role"];
  message: string;
  reply: Reply | null;
};

export type Verification = {
  id: number;
  step_id: string;
  site: string;
  question: string;
  state: "pending" | "verified" | "failed";
  checked_by: string;
  checked_at: string | null;
  evidence: string;
};

export type Operation = {
  id: number;
  revision: number;
  site: string;
  started_by: string;
  phase: "checking" | "comments" | "closed";
  checks: (Verification & { title: string })[];
};

export type AtsReference = { markdown: string; targets: Record<string, string> };

export type Work = {
  code: string;
  task: string;
  site: string;
  state: Verification["state"] | null;
  scope: string;
  version: { number: number; steps: { id: string; description: string }[] } | null;
  verifications: Verification[];
  sources: Source[];
  pending_proposals: Proposal[];
  chat: ChatTurn[];
  operation: Operation | null;
  ats_reference: AtsReference | null;
};

export type WorkSummary = {
  code: string;
  task: string;
  scope: string;
  site: string;
  revision: number | null;
  state: Verification["state"] | null;
};

export async function post(url: string, body: unknown, signal?: AbortSignal) {
  const csrf = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? "";
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.headers.get("content-type")?.includes("application/json")) {
    throw new Error("El servidor no pudo procesar el pedido.");
  }
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

// Lens antepone el título y la línea con el código del fragmento al texto.
export function sourceBody(source: Source) {
  return source.text.split(/\n{2,}/)
    .filter((part) => part.trim() !== source.title && !part.trim().startsWith(source.code))
    .join("\n\n").trim();
}
