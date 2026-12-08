import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { AssistantRuntimeProvider, useLocalRuntime, type ChatModelAdapter } from "@assistant-ui/react";
import { MarkdownTextPrimitive } from "@assistant-ui/react-markdown";
import { PendingActivity } from "./activity_view";
import { Thread } from "./components/assistant-ui/thread";
import { remarkTables } from "./remark-tables";
import "./style.css";

type Source = { code: string; title: string; revision: string; text: string };
type Work = {
  code: string;
  task: string;
  site: string;
  scope: string;
  version: { number: number; steps: { id: string; title: string; description: string }[] } | null;
  observations: { kind: string; description: string }[];
  verifications: { step_id: string; site: string; question: string; state: string }[];
  sources: Source[];
};

const NoPart = () => null;
function TextPart() {
  return <MarkdownTextPrimitive
    remarkPlugins={[remarkTables]}
    skipHtml
    components={{ a: ({ children }) => <span>{children}</span>, img: () => null }}
  />;
}

function Evidence({ sources }: { sources: Source[] }) {
  return sources.map((source) => (
    <details key={source.code} className="evidence">
      <summary>{source.title} <small>{source.code} · {source.revision}</small></summary>
      <p>{source.text}</p>
    </details>
  ));
}

function App() {
  const [work, setWork] = useState<Work>();
  const [workError, setWorkError] = useState("");
  const [chatError, setChatError] = useState("");
  const [cited, setCited] = useState<Source[]>([]);
  const [waiting, setWaiting] = useState(false);

  useEffect(() => {
    fetch("/api/work/W-01")
      .then((response) => {
        if (!response.ok) throw new Error();
        return response.json();
      })
      .then(setWork)
      .catch(() => setWorkError("No se pudo cargar el trabajo de demostración."));
  }, []);

  const adapter: ChatModelAdapter = {
    async run({ messages, abortSignal }) {
      const last = messages.at(-1);
      const message = last?.content.map((part) => part.type === "text" ? part.text : "").join("");
      const csrf = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? "";
      setChatError("");
      setCited([]);
      setWaiting(true);
      try {
        const response = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
          body: JSON.stringify({ message }),
          signal: abortSignal,
        });
        if (!response.headers.get("content-type")?.includes("application/json")) {
          throw new Error("El servidor no pudo procesar el mensaje.");
        }
        const result = await response.json();
        if (!response.ok) throw new Error(result.error);
        setCited(result.sources);
        return { content: [{ type: "text", text: result.text }] };
      } catch (error) {
        if (!abortSignal.aborted) {
          setChatError(error instanceof Error ? error.message : "El agente no respondió.");
        }
        throw error;
      } finally {
        setWaiting(false);
      }
    },
  };
  const runtime = useLocalRuntime(adapter);
  return (
    <main className="layout">
      <header className="page-title">
        <h1>Revisión de ATS</h1>
        <span>Caso de demostración</span>
      </header>
      <section className="conversation" aria-label="Conversación">
        <AssistantRuntimeProvider runtime={runtime}>
          <Thread Text={TextPart} Reasoning={NoPart} ToolFallback={NoPart} ToolGroup={NoPart}
            permissions={null} attachments={null} addAttachment={null}
            welcomeText="Describí la tarea o contá qué cambió en campo."
            inputPlaceholder="Contá qué cambió en el trabajo…"
            notices={chatError && <p className="error" role="alert">{chatError}</p>}
            messageExtras={undefined}
            composerNotice={waiting && <PendingActivity label="Consultando al agente…" />}
          />
        </AssistantRuntimeProvider>
      </section>
      <aside className="work" aria-label="Trabajo y evidencia">
        {workError && <p role="alert">{workError}</p>}
        {!work && !workError && <p role="status">Cargando trabajo…</p>}
        {work && <>
          <h2>{work.task}</h2>
          <p>{work.code} · {work.site}{work.version && <> · ATS rev. {work.version.number}</>}</p>
          <ol className="steps">{work.version?.steps.map((step) => (
            <li key={step.id}><strong>{step.title}</strong><p>{step.description}</p></li>
          ))}</ol>
          {work.observations.filter((item) => item.kind === "simulated").map((item) => (
            <p key={item.description} className="weather">{item.description}</p>
          ))}
          {work.verifications.map((item) => (
            <p key={item.step_id + item.site} className="verification">
              <strong>{item.state === "pending" ? "Pendiente" : item.state === "verified" ? "Verificada" : "Con desvío"} · {item.site}</strong>
              {item.question}
            </p>
          ))}
          <h3>{cited.length ? "Fuentes citadas" : "Fuentes del trabajo"}</h3>
          <Evidence sources={cited.length ? cited : work.sources} />
        </>}
      </aside>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
