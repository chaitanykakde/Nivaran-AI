import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { Lang } from "./i18n";
import { openLiveDictation } from "./liveDictation";

type Recognition = {
  lang: string;
  interimResults: boolean;
  onresult:
    | ((event: {
        results: ArrayLike<ArrayLike<{ transcript: string }>>;
      }) => void)
    | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
};
type Capture = { stop(): void; cancel(): void };
type Result = {
  text: string;
  language: Lang;
  source: "deepgram" | "client_stt";
};
const supportedTypes = [
  "audio/webm;codecs=opus",
  "audio/ogg;codecs=opus",
  "audio/mp4",
];
const locales = { en: "en-IN", hi: "hi-IN", mr: "mr-IN" };

export function useDictation() {
  const [phase, setPhase] = useState<
    "idle" | "starting" | "recording" | "transcribing"
  >("idle");
  const [audioLevel, setAudioLevel] = useState<number | null>(null);
  const [notice, setNotice] = useState("");
  const [liveText, setLiveText] = useState("");
  const active = useRef(false);
  const generation = useRef(0);
  const capture = useRef<Capture | null>(null);
  const stopping = useRef(false);
  const browserOnly = useRef(false);

  useEffect(
    () => () => {
      generation.current++;
      capture.current?.cancel();
    },
    [],
  );

  function cancel() {
    generation.current++;
    capture.current?.cancel();
    capture.current = null;
    active.current = false;
    setPhase("idle");
    setNotice("");
    setLiveText("");
  }

  async function start(
    language: Lang,
    onResult: (result: Result) => void,
    onDone?: () => void,
  ) {
    if (active.current) return;
    active.current = true;
    stopping.current = false;
    const run = ++generation.current;
    const current = () => generation.current === run;
    const finish = (message: string) => {
      if (!current()) return;
      active.current = false;
      capture.current = null;
      setPhase("idle");
      setLiveText("");
      setNotice(message);
      onDone?.();
    };
    setPhase("starting");
    setNotice("Opening microphone…");

    try {
      const mime =
        typeof MediaRecorder !== "undefined"
          ? supportedTypes.find((type) => MediaRecorder.isTypeSupported(type))
          : undefined;
      const status =
        mime && navigator.mediaDevices && !browserOnly.current
          ? await api.speechStatus().catch(() => null)
          : null;
      if (!current()) return;
      browserOnly.current = false;

      if (status?.available) {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: true,
        });
        let stopMeter = () => {};
        const release = () => {
          stopMeter();
          stream.getTracks().forEach(track => track.stop());
        };
        if (!current()) {
          release();
          return;
        }
        try {
          if (typeof AudioContext !== "undefined") {
            try {
              const meter = new AudioContext();
              const analyser = meter.createAnalyser();
              analyser.fftSize = 256;
              meter.createMediaStreamSource(stream).connect(analyser);
              const samples = new Float32Array(analyser.fftSize);
              const timer = window.setInterval(() => {
                analyser.getFloatTimeDomainData(samples);
                const peak = samples.reduce((level, sample) => Math.max(level, Math.abs(sample)), 0);
                if (current()) setAudioLevel(Math.min(1, peak * 2.5));
              }, 90);
              stopMeter = () => {
                window.clearInterval(timer);
                if (meter.state !== "closed") void meter.close().catch(() => {});
                if (current()) setAudioLevel(null);
              };
            } catch {
              // Metering is optional. Continue recording without amplitude data.
            }
          }
          const recorder = new MediaRecorder(stream, { mimeType: mime });
          const chunks: Blob[] = [];
          const live =
            status.live && mime && !mime.startsWith("audio/mp4")
              ? openLiveDictation(language, (text) => {
                  if (current()) setLiveText(text);
                })
              : null;
          const stop = () => {
            clearTimeout(timer);
            if (recorder.state !== "inactive") recorder.stop();
            release();
          };
          const timer = window.setTimeout(stop, 60_000);
          capture.current = {
            stop,
            cancel: () => {
              live?.cancel();
              stop();
            },
          };
          recorder.ondataavailable = ({ data }) => {
            if (data.size) {
              chunks.push(data);
              live?.push(data);
            }
          };
          let failed = false;
          recorder.onerror = () => {
            failed = true;
            live?.cancel();
            stop();
            finish(
              "The recording could not be captured. Try again or type your message.",
            );
          };
          recorder.onstop = async () => {
            clearTimeout(timer);
            release();
            if (!current() || failed) return;
            setPhase("transcribing");
            setNotice("Transcribing with Deepgram…");
            try {
              const streamed = await live?.stop();
              if (!current()) return;
              const result =
                streamed ??
                (await api.transcribe(
                  new Blob(chunks, { type: recorder.mimeType }),
                  language,
                ));
              if (!current()) return;
              const detected = result.language;
              onResult({
                text: result.transcript,
                language:
                  detected === "en" || detected === "hi" || detected === "mr"
                    ? detected
                    : language,
                source: "deepgram",
              });
              finish("Review your transcription before continuing.");
            } catch {
              if (!current()) return;
              browserOnly.current = true;
              finish(
                "Deepgram could not transcribe this recording. Try again with browser dictation or type your message.",
              );
            }
          };
          recorder.start(200);
          setPhase("recording");
          setNotice("Recording with Deepgram…");
        } catch (error) {
          capture.current?.cancel();
          release();
          throw error;
        }
        return;
      }

      const browser = window as Window & {
        SpeechRecognition?: new () => Recognition;
        webkitSpeechRecognition?: new () => Recognition;
      };
      const Recognition =
        browser.SpeechRecognition || browser.webkitSpeechRecognition;
      if (!Recognition) {
        finish(
          "Voice dictation is unavailable in this browser. You can continue typing.",
        );
        return;
      }
      const recognition = new Recognition();
      recognition.lang = locales[language];
      recognition.interimResults = true;
      let spoken = "";
      let failed = false;
      recognition.onresult = ({ results }) => {
        spoken = Array.from(results, (result) => result[0].transcript)
          .join(" ")
          .trim();
        if (current()) setLiveText(spoken);
      };
      recognition.onerror = ({ error }) => {
        failed = true;
        finish(
          error === "not-allowed"
            ? "Microphone permission was denied."
            : "Browser dictation could not capture speech. Try again or type your message.",
        );
      };
      recognition.onend = () => {
        if (!current() || failed) return;
        if (spoken) onResult({ text: spoken, language, source: "client_stt" });
        finish(
          spoken
            ? "Review your transcription before continuing."
            : "No speech was captured.",
        );
      };
      capture.current = {
        stop: () => recognition.stop(),
        cancel: () => recognition.abort(),
      };
      recognition.start();
      setPhase("recording");
      setNotice("Listening with browser dictation.");
    } catch (error) {
      finish(
        error instanceof DOMException && error.name === "NotAllowedError"
          ? "Microphone permission was denied. You can continue typing."
          : "Could not open the microphone. You can continue typing.",
      );
    }
  }

  return {
    phase,
    notice,
    liveText,
    audioLevel,
    clearNotice: () => setNotice(""),
    start,
    cancel,
    stop: () => {
      if (!capture.current || stopping.current) return;
      stopping.current = true;
      setPhase("transcribing");
      setNotice("Finishing transcription…");
      capture.current.stop();
    },
  };
}
