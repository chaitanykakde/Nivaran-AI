import { FormEvent, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowUp,
  Mic,
  MicOff,
  MapPin,
  ImagePlus,
  ShieldCheck,
  Check,
  Edit3,
  Download,
  Copy,
  Plus,
  X,
  UserRound,
  MessageCircle,
} from "lucide-react";
import { api, Draft, Receipt, Account } from "./api";
import DraftEditor, { DraftChanges } from "./DraftEditor";
import LocationDetails, {
  PlaceDetails,
  hasExactPlace,
  locationReply,
  useTalukas,
} from "./LocationDetails";
import { Lang, translator, local } from "./i18n";
import { Notice, useTask, readStore, saveStore, readable } from "./shared";
type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult:
    | ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void)
    | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};
export default function Report({
  lang,
  anonymous,
  account,
}: {
  lang: Lang;
  anonymous: boolean;
  account: Account | null;
}) {
  const t = translator(lang);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [turns, setTurns] = useState<{ text: string; user: boolean }[]>([]);
  const [text, setText] = useState("");
  const [privacy, setPrivacy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [showLocation, setShowLocation] = useState(false);
  const [talukaConfirmed, setTalukaConfirmed] = useState(false);
  const { items: talukas } = useTalukas();
  const [listening, setListening] = useState(false);
  const [message, setMessage] = useState("");
  const task = useTask();
  const thread = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const speech = useRef<Recognition | null>(null);

  const fileInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    return () => {
      if (speech.current) {
        speech.current.onend = null;
        speech.current.onresult = null;
        speech.current.onerror = null;
        speech.current.abort();
      }
    };
  }, []);
  useEffect(() => {
    if (thread.current?.offsetParent)
      thread.current.scrollIntoView({ block: "end", behavior: "instant" });
  }, [turns.length, draft?.status, receipt]);
  function apply(result: Draft) {
    setDraft((prev) => ({
      ...result,
      stream_token: result.stream_token || prev?.stream_token,
    }));
    const reply = result.citizen_message || result.questions?.join("\n");
    if (reply) setTurns((prev) => [...prev, { text: reply, user: false }]);
  }
  async function send(value: string) {
    if (!value.trim() || task.busy || receipt) return;
    await task.run(async () => {
      setMessage("");
      const result = draft
        ? await api.reply(draft, value.trim())
        : await api.start(value.trim(), lang, anonymous || !account, privacy);
      setTurns((prev) => [...prev, { text: value.trim(), user: true }]);
      apply(result);
      const normalized = value.normalize("NFKC").toLocaleLowerCase();
      if (
        talukas.some((name) =>
          normalized.includes(name.normalize("NFKC").toLocaleLowerCase()),
        )
      )
        setTalukaConfirmed(true);
      setText("");
    });
  }
  async function saveLocation(place: PlaceDetails) {
    if (!draft) return;
    await task.run(async () => {
      const result = await api.reply(draft, locationReply(place));
      apply(result);
      const confirmed =
        result.draft_card.broad_location_taluka?.trim().toLocaleLowerCase() ===
        place.taluka.trim().toLocaleLowerCase();
      setTalukaConfirmed(confirmed);
      setShowLocation(!confirmed);
      setTurns((prev) => [...prev, { text: locationReply(place), user: true }]);
      if (!confirmed)
        setMessage(
          "Please review the service response: the taluka has not yet been confirmed.",
        );
    });
  }
  async function saveChanges(change: DraftChanges) {
    if (!draft) return;
    await task.run(async () => {
      let next = draft;
      const before = draft.draft_card;
      const placeChanged =
        change.place.taluka !== (before.broad_location_taluka || "") ||
        change.place.address !==
          (before.address || before.broad_location_locality || "") ||
        change.place.landmark !== (before.nearby_landmark || "");
      if (
        placeChanged &&
        (!change.place.taluka.trim() ||
          (!change.place.address.trim() && !change.place.landmark.trim()))
      )
        throw new Error(
          "Enter the taluka and an exact place or named nearby landmark.",
        );
      if (placeChanged) {
        const updated = await api.reply(next, locationReply(change.place));
        next = {
          ...updated,
          stream_token: updated.stream_token || next.stream_token,
        };
        setDraft(next);
        setTalukaConfirmed(
          next.draft_card.broad_location_taluka?.trim().toLocaleLowerCase() ===
            change.place.taluka.trim().toLocaleLowerCase(),
        );
        if (
          next.draft_card.broad_location_taluka?.trim().toLocaleLowerCase() !==
          change.place.taluka.trim().toLocaleLowerCase()
        )
          throw new Error(
            "The service has not yet confirmed this taluka. Please review the location and try again.",
          );
      }
      const patch: Record<string, string> = {};
      if (change.summary !== (before.scrubbed_summary || ""))
        patch.scrubbed_summary = change.summary;
      if (Object.keys(patch).length) {
        const updated = await api.draft(next, "edit", patch, "PATCH");
        next = {
          ...updated,
          stream_token: updated.stream_token || next.stream_token,
        };
      }
      apply(next);
      setEditing(false);
      setMessage("Draft updated. Review the latest details before submission.");
    });
  }
  function dictate() {
    if (listening) {
      speech.current?.stop();
      return;
    }
    const Ctor =
      (
        window as unknown as {
          SpeechRecognition?: new () => Recognition;
          webkitSpeechRecognition?: new () => Recognition;
        }
      ).SpeechRecognition ||
      (window as unknown as { webkitSpeechRecognition?: new () => Recognition })
        .webkitSpeechRecognition;
    if (!Ctor) {
      setMessage(
        "Voice dictation is not supported in this browser. You can continue typing.",
      );
      return;
    }
    const recognition = new Ctor();
    recognition.lang = { en: "en-IN", hi: "hi-IN", mr: "mr-IN" }[lang];
    recognition.continuous = false;
    recognition.interimResults = true;
    const original = text.trim();
    recognition.onresult = (e) => {
      const words = Array.from(e.results)
        .map((r) => r[0].transcript)
        .join(" ");
      setText([original, words].filter(Boolean).join(" "));
    };
    recognition.onerror = (e) => {
      setListening(false);
      setMessage(
        e.error === "not-allowed"
          ? "Microphone permission was denied. You can continue typing."
          : "Dictation stopped. Review your draft or continue typing.",
      );
    };
    recognition.onend = () => {
      setListening(false);
      setMessage("Review or edit your dictated text, then press Send.");
      composer.current?.focus();
    };
    speech.current = recognition;
    try {
      recognition.start();
      setListening(true);
      setMessage(
        "Listening. Your words will appear in the draft; nothing is sent automatically.",
      );
    } catch {
      setMessage("Could not start dictation. You can continue typing.");
    }
  }
  function locate() {
    if (!draft) return;
    if (!navigator.geolocation) {
      setMessage(
        "Location is unavailable. Type the address or landmark in chat.",
      );
      return;
    }
    void task.run(
      () =>
        new Promise<void>((resolve, reject) =>
          navigator.geolocation.getCurrentPosition(
            (position) => {
              api
                .draft(draft, "location", {
                  latitude: position.coords.latitude,
                  longitude: position.coords.longitude,
                  accuracy_meters: position.coords.accuracy,
                })
                .then((result) => {
                  apply(result);
                  setTalukaConfirmed(
                    Boolean(result.draft_card.broad_location_taluka),
                  );
                  resolve();
                }, reject);
            },
            () =>
              reject(
                new Error(
                  "Could not access your location. Type the exact address and nearby landmark instead.",
                ),
              ),
            { timeout: 15000, enableHighAccuracy: true },
          ),
        ),
    );
  }
  async function upload(files: FileList | null) {
    if (!files || !draft) return;
    await task.run(async () => {
      let next = draft;
      for (const file of Array.from(files)) {
        if (
          !["image/jpeg", "image/png", "image/webp"].includes(file.type) ||
          file.size > 10 * 1024 * 1024
        )
          throw new Error("Choose a JPG, PNG or WebP photo under 10 MB.");
        next = {
          ...(await api.upload(next, file)),
          stream_token: next.stream_token,
        };
      }
      apply(next);
    });
    if (fileInput.current) fileInput.current.value = "";
  }
  const reviewing =
    draft?.status === "AWAITING_CONFIRM" &&
    ![
      "RESOLUTION_FEEDBACK",
      "STATUS_INQUIRY",
      "OUT_OF_JURISDICTION",
      "OUT_OF_SCOPE",
      "UNCLEAR_OR_NON_CIVIC",
      "OTHER",
    ].includes(draft.intent || "");
  function saveReceipt() {
    if (!receipt) return;
    const blob = new Blob([JSON.stringify(receipt, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${receipt.grievance_id}-receipt.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <main className="wrap report-workspace">
      <section className="chat-shell">
        <div className="chat-heading">
          <div>
            <p className="eyebrow">
              {anonymous || !account
                ? t("anonymous")
                : local(lang, "Citizen account", "नागरिक खाता", "नागरिक खाते")}
            </p>
            <h1>{t("chat")}</h1>
            <p className="chat-heading-description">
              {local(
                lang,
                "Describe the issue. Review your draft. Submit when you are ready.",
                "समस्या बताएँ। मसौदा जाँचें। तैयार होने पर दर्ज करें।",
                "समस्या सांगा. मसुदा तपासा. तयार झाल्यावर नोंदवा.",
              )}
            </p>
          </div>
        </div>
        <div className="chat-transcript" aria-busy={task.busy}>
          {!turns.length && (
            <div className="chat-welcome">
              <h2>
                {local(
                  lang,
                  "What needs attention in your neighbourhood?",
                  "आपके मोहल्ले में क्या समस्या है?",
                  "आपल्या परिसरात कोणती समस्या आहे?",
                )}
              </h2>
              <p>
                {local(
                  lang,
                  "Describe the issue in your own words. Start with the location and what happened.",
                  "अपनी भाषा में समस्या, स्थान और क्या हुआ बताएँ।",
                  "आपल्या शब्दांत समस्या, ठिकाण आणि काय घडले ते सांगा.",
                )}
              </p>
              <div className="suggestions">
                {[
                  local(lang, "Water supply", "पानी की समस्या", "पाणीपुरवठा"),
                  local(lang, "Roads & potholes", "सड़क और गड्ढे", "रस्ते व खड्डे"),
                  local(lang, "Waste collection", "कचरा संकलन", "कचरा संकलन"),
                  local(lang, "Drainage", "जल निकासी", "जलनिस्सारण"),
                  local(lang, "Streetlights", "सड़क की रोशनी", "पथदिवे"),
                ].map((item) => (
                  <button
                    key={item}
                    onClick={() => {
                      setText(item + ": ");
                      composer.current?.focus();
                    }}
                  >
                    {item}
                  </button>
                ))}
              </div>
              <p className="caption">
                {local(
                  lang,
                  "Choose a topic, or describe the issue below.",
                  "विषय चुनें या नीचे अपनी समस्या लिखें।",
                  "विषय निवडा किंवा खाली आपली समस्या लिहा.",
                )}
              </p>
            </div>
          )}
          <div
            className="conversation"
            role="log"
            aria-label={local(lang, "Conversation", "बातचीत", "संभाषण")}
            aria-live="polite"
            aria-relevant="additions text"
          >
            {turns.map((turn, i) => (
              <div key={i} className={`bubble ${turn.user ? "user" : "agent"}`}>
                <div className="bubble-caption">
                  {turn.user ? (
                    <UserRound size={14} />
                  ) : (
                    <MessageCircle size={14} />
                  )}
                  <small>
                    {turn.user
                      ? local(lang, "You", "आप", "आपण")
                      : local(
                          lang,
                          "Citizen assistant",
                          "नागरिक सहायक",
                          "नागरिक सहाय्यक",
                        )}
                  </small>
                </div>
                <p>{turn.text}</p>
              </div>
            ))}
            {task.busy && (
              <div role="status" className="bubble agent pending">
                <span className="dots">● ● ●</span> Working on your request…
              </div>
            )}
          </div>
          {draft && !receipt && (
            <>
              {(showLocation ||
                !talukaConfirmed ||
                !draft.draft_card.broad_location_taluka ||
                !hasExactPlace(draft.draft_card)) && (
                <LocationDetails
                  key={draft.draft_id}
                  card={draft.draft_card}
                  lang={lang}
                  busy={task.busy}
                  onSave={saveLocation}
                  onGps={locate}
                />
              )}
              <div className="draft-tools">
                <button
                  className="button secondary"
                  disabled={task.busy}
                  onClick={() => setShowLocation((value) => !value)}
                >
                  <MapPin size={18} />
                  {local(
                    lang,
                    "Location details",
                    "स्थान का विवरण",
                    "ठिकाणाचे तपशील",
                  )}
                </button>
                <button
                  className="button secondary"
                  disabled={task.busy}
                  onClick={locate}
                >
                  <MapPin size={18} />
                  {t("location")}
                </button>
                <button
                  className="button secondary"
                  disabled={task.busy}
                  onClick={() => fileInput.current?.click()}
                >
                  <ImagePlus size={18} />
                  {t("photos")}
                </button>
                <input
                  ref={fileInput}
                  type="file"
                  hidden
                  multiple
                  accept="image/jpeg,image/png,image/webp"
                  onChange={(e) => void upload(e.target.files)}
                />
              </div>
              {draft.attachments?.length ? (
                <div className="attachments">
                  {draft.attachments.map((a, i) => (
                    <figure key={a.attachment_id || a.id || i}>
                      <img
                        src={api.attachment(
                          a.preview_url || a.preview_path || "",
                          draft,
                        )}
                        alt={a.filename || `Attached photo ${i + 1}`}
                        loading="lazy"
                      />
                      <button
                        aria-label={`Remove photo ${i + 1}`}
                        disabled={task.busy}
                        onClick={() =>
                          void task.run(async () =>
                            apply(
                              await api.draft(
                                draft,
                                `attachments/${encodeURIComponent(a.attachment_id || a.id || "")}`,
                                {},
                                "DELETE",
                              ),
                            ),
                          )
                        }
                      >
                        <X size={16} />
                      </button>
                    </figure>
                  ))}
                </div>
              ) : null}
              {draft.ui_actions?.some((a) => a.type === "REQUEST_IMAGES") && (
                <div className="actions">
                  <button
                    className="button secondary"
                    disabled={task.busy}
                    onClick={() =>
                      void task.run(async () =>
                        apply(await api.draft(draft, "attachments/skip")),
                      )
                    }
                  >
                    Continue without photos
                  </button>
                  <button
                    className="button primary"
                    disabled={task.busy}
                    onClick={() =>
                      void task.run(async () =>
                        apply(await api.draft(draft, "attachments/done")),
                      )
                    }
                  >
                    {t("continue")}
                  </button>
                </div>
              )}
            </>
          )}
          {reviewing && !receipt && draft && (
            <section className="review-card">
              <div className="section-heading">
                <h2>{t("review")}</h2>
                <span className="badge">
                  {draft.draft_card.urgency || "MEDIUM"}
                </span>
              </div>
              {(privacy ||
                draft.draft_card.privacy_mode === "MASKED_RELAY") && (
                <div className="notice">
                  <ShieldCheck />
                  Identity protected · Human officer review
                </div>
              )}
              <dl className="details-grid">
                {[
                  [
                    "Issue",
                    draft.draft_card.category_label ||
                      draft.draft_card.category_id,
                  ],
                  ["Department", draft.draft_card.responsible_department_id],
                  [
                    "Location",
                    [
                      draft.draft_card.broad_location_locality,
                      draft.draft_card.broad_location_taluka,
                      draft.draft_card.address,
                      draft.draft_card.nearby_landmark,
                    ]
                      .filter(Boolean)
                      .join(", "),
                  ],
                  ["Summary", draft.draft_card.scrubbed_summary],
                ].map(([label, value]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{value || "Not provided"}</dd>
                  </div>
                ))}
              </dl>
              <p className="caption">
                Check every detail before submission. Confirm your taluka and
                exact location above. A draft is not a filed grievance.
              </p>
              <div className="actions">
                <button
                  className="button primary"
                  disabled={
                    task.busy ||
                    !talukaConfirmed ||
                    !draft.draft_card.broad_location_taluka ||
                    !hasExactPlace(draft.draft_card)
                  }
                  onClick={() =>
                    void task.run(async () => {
                      if (
                        !talukaConfirmed ||
                        !draft.draft_card.broad_location_taluka ||
                        !hasExactPlace(draft.draft_card)
                      )
                        throw new Error(
                          "Please confirm the taluka and exact problem location before submitting.",
                        );
                      const result = await api.confirm(draft);
                      setReceipt(result);
                      const saved = readStore<Receipt[]>(
                        "nivaran-react-receipts",
                        [],
                      );
                      saveStore(
                        "nivaran-react-receipts",
                        [
                          result,
                          ...saved.filter(
                            (r) => r.grievance_id !== result.grievance_id,
                          ),
                        ].slice(0, 20),
                      );
                    })
                  }
                >
                  <Check size={18} />
                  {t("confirm")}
                </button>
                <button
                  className="button secondary"
                  disabled={task.busy}
                  onClick={() => setEditing(true)}
                >
                  <Edit3 size={17} />
                  {t("edit")}
                </button>
              </div>
            </section>
          )}
          {receipt && (
            <section className="receipt-card" role="status">
              <Check size={30} />
              <p className="eyebrow">GRIEVANCE SUBMITTED</p>
              <h2>{receipt.grievance_id}</h2>
              <p>
                {readable(receipt.status)}. Save this receipt to track and
                respond to the outcome.
              </p>
              <label>
                {t("receipt")}
                <input
                  readOnly
                  value={receipt.receipt_token || ""}
                  aria-label="Your receipt token"
                />
              </label>
              <div className="actions">
                <button className="button secondary" onClick={saveReceipt}>
                  <Download size={17} />
                  {t("save")}
                </button>
                <button
                  className="button secondary"
                  onClick={() =>
                    void task.run(async () => {
                      await navigator.clipboard.writeText(
                        JSON.stringify(receipt, null, 2),
                      );
                      setMessage("Receipt copied.");
                    })
                  }
                >
                  <Copy size={17} />
                  Copy
                </button>
                <Link
                  className="button primary"
                  to={`/track?id=${encodeURIComponent(receipt.grievance_id)}`}
                >
                  {t("track")}
                </Link>
                <button
                  className="text-button"
                  onClick={() => {
                    setDraft(null);
                    setTalukaConfirmed(false);
                    setShowLocation(false);
                    setReceipt(null);
                    setTurns([]);
                    setText("");
                    setPrivacy(false);
                    setMessage("");
                  }}
                >
                  <Plus size={17} />
                  {t("newReport")}
                </button>
              </div>
            </section>
          )}
          {task.error && (
            <Notice>
              {task.error} Your draft has been retained. Please try the action
              again.
            </Notice>
          )}
          {message && (
            <p role="status" className="notice">
              {message}
            </p>
          )}
          <div ref={thread} />
        </div>
        {!receipt && (
          <form
            className="composer"
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              void send(text);
            }}
          >
            {!draft && (
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={privacy}
                  disabled={task.busy}
                  onChange={(e) => setPrivacy(e.target.checked)}
                />
                <ShieldCheck size={16} />
                {t("privacy")}
              </label>
            )}
            <label className="sr-only" htmlFor="message">
              {t("placeholder")}
            </label>
            <textarea
              id="message"
              ref={composer}
              value={text}
              disabled={task.busy || listening}
              onChange={(e) => setText(e.target.value)}
              maxLength={12000}
              placeholder={t("placeholder")}
              rows={3}
            />
            <div className="composer-actions">
              <button
                className={`button secondary ${listening ? "recording" : ""}`}
                type="button"
                onClick={dictate}
                disabled={task.busy}
              >
                {listening ? <MicOff size={18} /> : <Mic size={18} />}{" "}
                {listening ? t("stop") : t("dictate")}
              </button>
              <button
                className="button primary"
                disabled={!text.trim() || task.busy || listening}
              >
                {t("send")}
                <ArrowUp size={18} />
              </button>
            </div>
            <small>
              {local(
                lang,
                "Review your message before sending. You can type or dictate a draft.",
                "भेजने से पहले संदेश जाँचें। आप लिख सकते हैं या बोलकर मसौदा बना सकते हैं।",
                "पाठवण्यापूर्वी संदेश तपासा. आपण लिहू शकता किंवा बोलून मसुदा तयार करू शकता.",
              )}
            </small>
          </form>
        )}
      </section>
      <aside className="report-guide" aria-label="Filing guidance">
        <p className="eyebrow">
          {local(
            lang,
            "A CLEAR PATH FORWARD",
            "समाधान की स्पष्ट राह",
            "निराकरणाची स्पष्ट वाट",
          )}
        </p>
        <h2>
          {local(
            lang,
            "Your report, step by step",
            "आपकी शिकायत, कदम दर कदम",
            "आपली तक्रार, टप्प्याटप्प्याने",
          )}
        </h2>
        <ol>
          <li>
            <strong>
              {local(lang, "Describe", "समस्या बताएँ", "समस्या सांगा")}
            </strong>
            <p>
              {local(
                lang,
                "Tell us the issue, taluka and exact spot.",
                "समस्या, तालुका और सटीक जगह बताएँ।",
                "समस्या, तालुका आणि अचूक ठिकाण सांगा.",
              )}
            </p>
          </li>
          <li>
            <strong>{local(lang, "Review", "जाँचें", "तपासा")}</strong>
            <p>
              {local(
                lang,
                "Edit any detail before confirming.",
                "पुष्टि करने से पहले विवरण बदलें।",
                "पुष्टीपूर्वी कोणताही तपशील बदला.",
              )}
            </p>
          </li>
          <li>
            <strong>
              {local(lang, "Keep your receipt", "रसीद सहेजें", "पावती जतन करा")}
            </strong>
            <p>
              {local(
                lang,
                "Track progress and respond to the outcome.",
                "प्रगति देखें और परिणाम पर प्रतिक्रिया दें।",
                "प्रगती पाहा आणि निकालावर प्रतिक्रिया द्या.",
              )}
            </p>
          </li>
        </ol>
        <Link className="button secondary" to="/track">
          {t("track")}
          <ArrowUp size={16} />
        </Link>
        <p className="caption">
          {local(
            lang,
            "Drafts are not submitted until you confirm.",
            "आपकी पुष्टि तक मसौदा दर्ज नहीं होता।",
            "आपल्या पुष्टीशिवाय मसुदा नोंदवला जात नाही.",
          )}
        </p>
      </aside>
      {editing && draft && (
        <DraftEditor
          draft={draft}
          lang={lang}
          busy={task.busy}
          error={task.error}
          onSave={saveChanges}
          onCancel={() => setEditing(false)}
        />
      )}
    </main>
  );
}
