import { FormEvent, useEffect, useRef, useState } from "react";
import { Mic, MicOff, Check, X, ShieldCheck } from "lucide-react";
import { Draft } from "./api";
import { Lang, local, translator } from "./i18n";
import { PlaceDetails, useTalukas } from "./LocationDetails";
import { Notice } from "./shared";
export type DraftChanges = {
  summary: string;
  place: PlaceDetails;
};
type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult:
    | ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void)
    | null;
  onend: (() => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};
export default function DraftEditor({
  draft,
  lang,
  busy,
  error,
  onSave,
  onCancel,
}: {
  draft: Draft;
  lang: Lang;
  busy: boolean;
  error: string;
  onSave: (change: DraftChanges) => Promise<void>;
  onCancel: () => void;
}) {
  const card = draft.draft_card;
  const t = translator(lang);
  const c = (en: string, hi: string, mr: string) => local(lang, en, hi, mr);
  const { items } = useTalukas();
  const original = useRef<DraftChanges>({
    summary: card.scrubbed_summary || "",
    place: {
      taluka: card.broad_location_taluka || "",
      address: card.address || card.broad_location_locality || "",
      landmark: card.nearby_landmark || "",
    },
  });
  const [value, setValue] = useState(original.current);
  const [field, setField] = useState("");
  const [notice, setNotice] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const recognition = useRef<Recognition | null>(null);
  const changed =
    JSON.stringify({ ...value, summary: value.summary.trim() }) !==
    JSON.stringify(original.current);
  useEffect(() => {
    dialog.current?.showModal();
    return () => {
      if (recognition.current) {
        recognition.current.onend = null;
        recognition.current.onresult = null;
        recognition.current.onerror = null;
        recognition.current.abort();
      }
    };
  }, []);
  function update(key: string, text: string) {
    if (key === "address" || key === "landmark" || key === "taluka")
      setValue((v) => ({ ...v, place: { ...v.place, [key]: text } }));
    else setValue((v) => ({ ...v, [key]: text }));
  }
  function dictate(key: string) {
    if (field) {
      recognition.current?.stop();
      return;
    }
    const browser = window as unknown as {
      SpeechRecognition?: new () => Recognition;
      webkitSpeechRecognition?: new () => Recognition;
    };
    const Ctor = browser.SpeechRecognition || browser.webkitSpeechRecognition;
    if (!Ctor) {
      setNotice(
        c(
          "Dictation is not available in this browser. You can edit every field by typing.",
          "इस ब्राउज़र में श्रुतलेखन उपलब्ध नहीं है। लिखकर विवरण बदलें।",
          "या ब्राउझरमध्ये श्रुतलेखन उपलब्ध नाही. लिहून तपशील बदला.",
        ),
      );
      return;
    }
    const r = new Ctor();
    r.lang = { en: "en-IN", hi: "hi-IN", mr: "mr-IN" }[lang];
    r.continuous = false;
    r.interimResults = true;
    const initial =
      key === "address" || key === "landmark" || key === "taluka"
        ? value.place[key]
        : value.summary;
    r.onresult = (e) =>
      update(
        key,
        [
          initial.trim(),
          Array.from(e.results)
            .map((result) => result[0].transcript)
            .join(" "),
        ]
          .filter(Boolean)
          .join(" "),
      );
    r.onend = () => {
      setField("");
      setNotice(
        c(
          "Review the dictated field before saving.",
          "सहेजने से पहले बोला गया विवरण जाँचें।",
          "जतन करण्यापूर्वी बोललेला तपशील तपासा.",
        ),
      );
    };
    r.onerror = () => {
      setField("");
      setNotice(
        c(
          "Could not capture speech. Your typed changes are safe.",
          "आवाज़ नहीं मिली। आपके लिखे बदलाव सुरक्षित हैं।",
          "आवाज नोंदवता आला नाही. लिहिलेले बदल सुरक्षित आहेत.",
        ),
      );
    };
    recognition.current = r;
    try {
      r.start();
      setField(key);
      setNotice(
        c(
          "Listening — speech fills this field only. Nothing is saved automatically.",
          "सुन रहे हैं — केवल यह फ़ील्ड भरेगा। अपने आप कुछ नहीं सहेजा जाएगा।",
          "ऐकत आहोत — फक्त हा तपशील भरला जाईल. आपोआप काही जतन होणार नाही.",
        ),
      );
    } catch {
      setNotice("Could not start dictation. Please type your correction.");
    }
  }
  function textField(
    key: "summary" | "address" | "landmark",
    title: string,
    required = false,
  ) {
    return (
      <div className={`editor-field ${key === "summary" ? "wide-field" : ""}`}>
        <label>
          {title}
          {key === "summary" ? (
            <textarea
              autoFocus={key === "summary"}
              value={value[key]}
              required={required}
              rows={key === "summary" ? 3 : 2}
              maxLength={2000}
              disabled={busy || field === key}
              onChange={(e) => update(key, e.target.value)}
            />
          ) : (
            <input
              value={value.place[key]}
              maxLength={500}
              disabled={busy || field === key}
              onChange={(e) => update(key, e.target.value)}
            />
          )}
        </label>
        <button
          type="button"
          className={`editor-mic ${field === key ? "recording" : ""}`}
          aria-label={
            field === key ? `Stop dictation for ${title}` : `Dictate ${title}`
          }
          disabled={busy || Boolean(field && field !== key)}
          onClick={() => dictate(key)}
        >
          {field === key ? <MicOff size={17} /> : <Mic size={17} />}
          <span>
            {field === key
              ? c("Stop", "रोकें", "थांबा")
              : c("Dictate", "बोलें", "बोला")}
          </span>
        </button>
      </div>
    );
  }
  function submit(e: FormEvent) {
    e.preventDefault();
    if (!changed || field) return;
    void onSave({
      ...value,
      summary: value.summary.trim(),
    });
  }
  return (
    <dialog
      ref={dialog}
      className="modal draft-editor"
      aria-labelledby="edit-title"
      onCancel={(e) => {
        if (busy || field) e.preventDefault();
        else onCancel();
      }}
    >
      <header className="editor-heading">
        <div>
          <p className="eyebrow">
            {c(
              "YOUR DRAFT · NOT YET SUBMITTED",
              "आपका मसौदा · अभी दर्ज नहीं",
              "आपला मसुदा · अद्याप नोंदवलेला नाही",
            )}
          </p>
          <h2 id="edit-title">{t("edit")}</h2>
        </div>
        <button
          type="button"
          className="icon-button"
          aria-label={c("Close editor", "संपादक बंद करें", "संपादक बंद करा")}
          disabled={busy || Boolean(field)}
          onClick={onCancel}
        >
          <X size={20} />
        </button>
      </header>
      <p>
        {c(
          "Change a field by typing, or use its microphone to dictate. Review every change before saving.",
          "लिखकर या माइक्रोफ़ोन से बोलकर विवरण बदलें। सहेजने से पहले बदलाव जाँचें।",
          "लिहून किंवा मायक्रोफोनवर बोलून तपशील बदला. जतन करण्यापूर्वी बदल तपासा.",
        )}
      </p>
      <form onSubmit={submit}>
        <div className="editor-grid">
          {textField(
            "summary",
            c("Issue description", "समस्या का विवरण", "समस्येचे वर्णन"),
            true,
          )}
          <label>
            {c("Taluka", "तालुका", "तालुका")}
            {items.length ? (
              <select
                value={value.place.taluka}
                disabled={busy || Boolean(field)}
                onChange={(e) => update("taluka", e.target.value)}
              >
                <option value="">
                  {c("Select taluka", "तालुका चुनें", "तालुका निवडा")}
                </option>
                {value.place.taluka && !items.includes(value.place.taluka) && (
                  <option>{value.place.taluka}</option>
                )}
                {items.map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            ) : (
              <input
                value={value.place.taluka}
                disabled={busy || Boolean(field)}
                onChange={(e) => update("taluka", e.target.value)}
              />
            )}
          </label>
          {textField(
            "address",
            c("Exact address / place", "सटीक पता / स्थान", "अचूक पत्ता / ठिकाण"),
          )}
          {textField(
            "landmark",
            c("Nearby landmark", "पास की पहचान", "जवळची खूण"),
          )}
        </div>
        <p className="caption">
          <ShieldCheck size={14} />
          {c(
            "Priority, category and department are assigned by the service.",
            "प्राथमिकता, श्रेणी और विभाग सेवा द्वारा तय होते हैं।",
            "प्राधान्य, प्रकार आणि विभाग सेवा ठरवते.",
          )}
        </p>
        {(notice || field) && (
          <p role="status" className="notice">
            {notice}
          </p>
        )}
        {error && <Notice>{error}</Notice>}
        <footer className="editor-actions">
          <button
            className="button secondary"
            type="button"
            disabled={busy || Boolean(field)}
            onClick={onCancel}
          >
            {t("cancel")}
          </button>
          <button
            className="button primary"
            disabled={
              busy || Boolean(field) || !changed || !value.summary.trim()
            }
          >
            <Check size={18} />
            {busy
              ? c("Updating…", "बदल रहे हैं…", "बदलत आहोत…")
              : c("Update draft", "मसौदा अपडेट करें", "मसुदा अद्ययावत करा")}
          </button>
        </footer>
      </form>
    </dialog>
  );
}
