import { useEffect, useRef, useState } from "react";
import { Volume2, Square } from "lucide-react";
import { Lang, local } from "./i18n";

export default function ReplyPlayback({
  text,
  lang,
}: {
  text: string;
  lang: Lang;
}) {
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  const clip = useRef<HTMLAudioElement>(null);
  const stopPlayback = useRef<(() => void) | null>(null);
  useEffect(() => () => stopPlayback.current?.(), []);
  async function toggle() {
    if (stopPlayback.current) {
      stopPlayback.current();
      return;
    }
    const audio = clip.current;
    if (!audio) return;
    const controller = new AbortController();
    let url = "";
    const stop = () => {
      stopPlayback.current = null;
      controller.abort();
      audio.pause();
      audio.removeAttribute("src");
      if (url) URL.revokeObjectURL(url);
      setPlaying(false);
    };
    stopPlayback.current = stop;
    setPlaying(true);
    setFailed(false);
    try {
      const response = await fetch("/api/speech/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: text.slice(0, 1500), language: lang }),
        signal: controller.signal,
      });
      if (!response.ok) throw new Error("Speech unavailable");
      const data = await response.blob();
      if (controller.signal.aborted) return;
      url = URL.createObjectURL(data);
      audio.src = url;
      await audio.play();
    } catch {
      if (controller.signal.aborted) return;
      stop();
      setFailed(true);
    }
  }
  const label = playing
    ? local(lang, "Stop playback", "आवाज़ बंद करें", "आवाज थांबवा")
    : local(lang, "Listen to reply", "जवाब सुनें", "उत्तर ऐका");
  return (
    <div className="reply-playback">
      <audio ref={clip} onEnded={() => stopPlayback.current?.()} />
      <button
        className="text-button"
        type="button"
        aria-label={label}
        title={label}
        onClick={() => void toggle()}
      >
        {playing ? <Square size={15} /> : <Volume2 size={16} />}
      </button>
      {failed && (
        <span role="status">Could not play this reply. Try again.</span>
      )}
    </div>
  );
}
