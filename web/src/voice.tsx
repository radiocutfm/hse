import { useEffect, useRef, useState } from "react";
import { useAui, useAuiState } from "@assistant-ui/react";

const MAX_SECONDS = 90;
const TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];

type Stage = "idle" | "recording" | "transcribing";

let player: HTMLAudioElement | null = null;
const spoken = new Map<string, string>(); // texto → audio ya generado: volver a escuchar no repite el pedido.
let status: Promise<boolean> | null = null;

function csrf() {
  return document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? "";
}

function useVoiceEnabled() {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    status ??= fetch("/api/voice").then((r) => (r.ok ? r.json() : { enabled: false }))
      .then((data) => Boolean(data.enabled)).catch(() => false);
    let active = true;
    void status.then((value) => active && setEnabled(value));
    return () => { active = false; };
  }, []);
  return enabled;
}

export function stopPlayback() {
  player?.pause();
}

/** Lee el texto en voz alta; devuelve el audio para seguir su estado. */
async function playText(text: string) {
  let url = spoken.get(text);
  if (!url) {
    const response = await fetch("/api/voice/speak", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
      body: JSON.stringify({ text }),
    });
    if (!response.ok) throw new Error((await response.json().catch(() => ({}))).error ?? "No se pudo leer la respuesta.");
    url = URL.createObjectURL(await response.blob());
    spoken.set(text, url);
  }
  stopPlayback();
  const audio = new Audio(url);
  player = audio;
  await audio.play();
  return audio;
}

/** Botón para escuchar (o volver a escuchar) una respuesta del asistente. */
export function ListenButton() {
  const enabled = useVoiceEnabled();
  const text = useAuiState((s) => s.message.content.map((part) => (part.type === "text" ? part.text : "")).join("\n").trim());
  const running = useAuiState((s) => s.message.status?.type === "running");
  const [stage, setStage] = useState<"idle" | "loading" | "playing">("idle");
  const [error, setError] = useState("");
  if (!enabled || !text || running) return null;

  async function toggle() {
    if (stage === "playing") return stopPlayback();
    setError("");
    setStage("loading");
    try {
      const audio = await playText(text);
      setStage("playing");
      const done = () => setStage("idle");
      audio.addEventListener("pause", done, { once: true });
      audio.addEventListener("ended", done, { once: true });
    } catch (problem) {
      setStage("idle");
      setError(problem instanceof Error ? problem.message : "No se pudo leer la respuesta.");
    }
  }

  const label = stage === "playing" ? "Detener" : stage === "loading" ? "Preparando…" : "Escuchar";
  return (
    <span className="listen">
      <button type="button" className={`btn listen-button ${stage}`} onClick={toggle} disabled={stage === "loading"}
        aria-label={stage === "playing" ? "Detener la lectura" : "Escuchar la respuesta"}>
        {stage === "playing"
          ? <svg aria-hidden="true" viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="2" /></svg>
          : <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M4 9v6h4l5 4V5L8 9H4z" /><path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12" /></svg>}
        {label}
      </button>
      {error && <span className="voice-error" role="status">{error}</span>}
    </span>
  );
}

/** Botón de dictado: graba, transcribe y envía el texto; la respuesta se escucha en voz alta. */
export function VoiceButton({ disabled }: { disabled?: boolean }) {
  const aui = useAui();
  const text = useAuiState((s) => s.composer.text);
  const [stage, setStage] = useState<Stage>("idle");
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const voice = useVoiceEnabled();
  const isRunning = useAuiState((s) => s.thread.isRunning);
  // Última respuesta del asistente: "id\u0000texto". Solo se lee si el mensaje anterior se dictó.
  const reply = useAuiState((s) => {
    const last = s.thread.messages.at(-1);
    if (!last || last.role !== "assistant") return "";
    const text = last.content.map((part) => (part.type === "text" ? part.text : "")).join("\n").trim();
    return text ? `${last.id}\u0000${text}` : "";
  });
  const replyRef = useRef(reply);
  replyRef.current = reply;
  const awaiting = useRef<string | null>(null);

  useEffect(() => {
    if (awaiting.current === null || isRunning || !reply) return;
    const [id, answer] = reply.split("\u0000");
    if (id === awaiting.current) return;
    awaiting.current = null;
    playText(answer).catch((problem) => setError(problem instanceof Error ? problem.message : "No se pudo leer la respuesta."));
  }, [isRunning, reply]);

  const textRef = useRef(text);
  textRef.current = text;

  useEffect(() => () => recorder.current?.stream.getTracks().forEach((track) => track.stop()), []);
  const enabled = voice && typeof MediaRecorder !== "undefined" && !!navigator.mediaDevices;

  useEffect(() => {
    if (stage !== "recording") return;
    const timer = setInterval(() => setSeconds((value) => {
      if (value + 1 >= MAX_SECONDS) recorder.current?.stop();
      return value + 1;
    }), 1000);
    return () => clearInterval(timer);
  }, [stage]);

  if (!enabled) return null;

  async function start() {
    setError("");
    stopPlayback();
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setError("Permití el micrófono para dictar.");
      return;
    }
    const mimeType = TYPES.find((type) => MediaRecorder.isTypeSupported(type));
    const media = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    const chunks: Blob[] = [];
    media.ondataavailable = (event) => event.data.size && chunks.push(event.data);
    media.onstop = () => {
      stream.getTracks().forEach((track) => track.stop());
      recorder.current = null;
      void send(new Blob(chunks, { type: media.mimeType.split(";")[0] }));
    };
    recorder.current = media;
    media.start();
    setSeconds(0);
    setStage("recording");
  }

  async function send(audio: Blob) {
    if (audio.size < 1000) {
      setStage("idle");
      setError("La grabación fue muy corta.");
      return;
    }
    setStage("transcribing");
    try {
      const response = await fetch("/api/voice/transcribe", {
        method: "POST",
        headers: { "Content-Type": audio.type, "X-CSRFToken": csrf() },
        body: audio,
      });
      const result = await response.json().catch(() => ({ error: "El servidor no pudo procesar el audio." }));
      if (!response.ok) throw new Error(result.error);
      const previous = textRef.current.trim();
      aui.composer.setText(previous ? `${previous} ${result.text}` : result.text);
      awaiting.current = replyRef.current.split("\u0000")[0];
      aui.composer.send();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "No se pudo transcribir.");
    } finally {
      setStage("idle");
    }
  }

  const label = stage === "recording" ? "Terminar de dictar" : stage === "transcribing" ? "Transcribiendo" : "Dictar mensaje";
  return (
    <>
      {error && <span className="voice-error" role="status">{error}</span>}
      {stage === "recording" && <span className="voice-timer" aria-live="off">{Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}</span>}
      <button type="button" className={`voice-button ${stage}`} aria-label={label} title={label}
        disabled={disabled || stage === "transcribing"}
        onClick={() => (stage === "recording" ? recorder.current?.stop() : start())}>
        {stage === "recording"
          ? <svg aria-hidden="true" viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="2" /></svg>
          : stage === "transcribing"
            ? <span className="voice-spinner" aria-hidden="true" />
            : <svg aria-hidden="true" viewBox="0 0 24 24"><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></svg>}
      </button>
    </>
  );
}
