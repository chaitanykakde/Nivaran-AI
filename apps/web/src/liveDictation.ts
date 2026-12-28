import { Lang } from "./i18n";

type Transcript = { transcript: string; language?: string };

export function openLiveDictation(
  language: Lang,
  onPreview: (text: string) => void,
) {
  const url = new URL("/api/speech/stt/live", window.location.origin);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.search = new URLSearchParams({
    language_hint: language,
    format: "container",
  }).toString();
  const socket = new WebSocket(url);
  const queued: Blob[] = [];
  const finals: string[] = [];
  let interim = "";
  let detectedLanguage: string | undefined;
  let ready = false;
  let ending = false;
  let finished = false;
  let timer: number | undefined;
  let resolve: (result: Transcript | null) => void;
  const result = new Promise<Transcript | null>((done) => {
    resolve = done;
  });
  const fullText = () => [...finals, interim].filter(Boolean).join(" ");

  function finish(transcript: Transcript | null) {
    if (finished) return;
    finished = true;
    window.clearTimeout(timer);
    queued.length = 0;
    if (socket.readyState < WebSocket.CLOSING) socket.close();
    resolve(transcript);
  }
  function flush() {
    if (!ready || socket.readyState !== WebSocket.OPEN) return;
    for (const chunk of queued.splice(0)) socket.send(chunk);
    if (ending) socket.send(JSON.stringify({ type: "CloseStream" }));
  }
  socket.onmessage = ({ data }) => {
    if (finished || typeof data !== "string") return;
    const event = JSON.parse(data);
    if (event.type === "ready") {
      ready = true;
      flush();
    } else if (
      event.type === "transcript" &&
      typeof event.transcript === "string"
    ) {
      if (event.language) detectedLanguage = event.language;
      if (event.is_final) {
        if (event.transcript) finals.push(event.transcript);
        interim = "";
      } else interim = event.transcript;
      onPreview(fullText());
    } else if (event.type === "complete") {
      const transcript = fullText();
      finish(transcript ? { transcript, language: detectedLanguage } : null);
    } else if (event.type === "error") {
      finish(null);
    }
  };
  socket.onerror = () => finish(null);
  socket.onclose = () => finish(null);
  return {
    push(chunk: Blob) {
      if (finished) return;
      queued.push(chunk);
      flush();
    },
    stop() {
      if (!finished && !ending) {
        ending = true;
        flush();
        timer = window.setTimeout(() => finish(null), 4500);
      }
      return result;
    },
    cancel: () => finish(null),
  };
}
