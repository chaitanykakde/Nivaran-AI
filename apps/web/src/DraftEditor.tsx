import { useDictation } from "./useDictation";
import { FormEvent, useEffect, useRef, useState } from "react";
import { Mic, MicOff, Check, X, ShieldCheck } from "lucide-react";
import { Draft } from "./api";
import { Lang, local, translator } from "./i18n";
import { PlaceDetails, useTalukas } from "./LocationDetails";
import { Notice } from "./shared";
export type DraftChanges = {
  summary: string;
  urgency: string;
  place: PlaceDetails;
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
  const urgencyLabels: Record<string, string> = {
    LOW: c("Low", "कम", "कमी"),
    MEDIUM: c("Normal", "सामान्य", "सामान्य"),
    HIGH: c("High", "अधिक", "जास्त"),
    CRITICAL: c("Emergency", "आपातकालीन", "आपत्कालीन"),
  };
  const { items } = useTalukas();
  const original = useRef<DraftChanges>({
    summary: card.scrubbed_summary || "",
    urgency: card.urgency || "",
    place: {
      taluka: card.broad_location_taluka || "",
      address:
        card.address ||
        (!card.nearby_landmark ? card.broad_location_locality : "") ||
        "",
      landmark: card.nearby_landmark || "",
    },
  });
  const [value, setValue] = useState(original.current);
  const [field, setField] = useState("");
  const voice = useDictation();
  const notice = voice.notice;
  const dialog = useRef<HTMLDialogElement>(null);
  const changed =
    JSON.stringify({ ...value, summary: value.summary.trim() }) !==
    JSON.stringify(original.current);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  function update(key: string, text: string) {
    if (key === "address" || key === "landmark" || key === "taluka")
      setValue((v) => ({ ...v, place: { ...v.place, [key]: text } }));
    else setValue((v) => ({ ...v, [key]: text }));
  }
  function dictate(key: "summary" | "address" | "landmark") {
    if (field) {
      voice.stop();
      return;
    }
    setField(key);
    const initial = key === "summary" ? value.summary : value.place[key];
    void voice.start(
      lang,
      ({ text }) =>
        update(key, [initial.trim(), text].filter(Boolean).join(" ")),
      () => setField(""),
    );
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
          <label className="wide-field">
            {c("Urgency", "तात्कालिकता", "तातडी")}
            <select
              value={value.urgency}
              disabled={busy || Boolean(field)}
              onChange={(event) => update("urgency", event.target.value)}
            >
              {!value.urgency && <option value="">{c("Select urgency", "तात्कालिकता चुनें", "तातडी निवडा")}</option>}
              {Object.entries(urgencyLabels).map(([key, label]) => (
                <option key={key} value={key}>{label}</option>
              ))}
            </select>
          </label>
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
          <div role="status" className="notice">
            {notice}
            {field && (
              <button
                type="button"
                className="text-button"
                onClick={() => {
                  voice.cancel();
                  setField("");
                }}
              >
                Cancel recording
              </button>
            )}
          </div>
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
