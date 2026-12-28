/// <reference types="vite/client" />
import {
  FormEvent,
  type Ref,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import { Link } from "react-router-dom";
import {
  ArrowUp,
  Mic,
  Square,
  LoaderCircle,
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
  locationReply,
} from "./LocationDetails";
import { Lang, translator, local } from "./i18n";
import { Notice, useTask, readStore, saveStore, readable } from "./shared";
import ReplyPlayback from "./ReplyPlayback";
import { useDictation } from "./useDictation";
function PendingPhoto({ file, remove }: { file: File; remove: () => void }) {
  const [preview, setPreview] = useState("");
  useEffect(() => {
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return (
    <figure>
      {preview && <img src={preview} alt={file.name} />}
      <button type="button" aria-label={`Remove ${file.name}`} onClick={remove}>
        <X size={16} />
      </button>
    </figure>
  );
}
export default function Report({
  lang,
  anonymous,
  account,
  onFiled,
  newReportRef,
  visible,
}: {
  lang: Lang;
  anonymous: boolean;
  account: Account | null;
  onFiled: (receipt: Receipt) => void;
  newReportRef: Ref<() => boolean>;
  visible: boolean;
}) {
  const t = translator(lang);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [turns, setTurns] = useState<{ text: string; user: boolean }[]>([]);
  const [text, setText] = useState("");
  const [privacy, setPrivacy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [showLocation, setShowLocation] = useState(false);
  const voice = useDictation();
  const listening = voice.phase !== "idle";
  const [sending, setSending] = useState(false);
  const [streamedReply, setStreamedReply] = useState("");
  const chatRequest = useRef<AbortController | null>(null);
  const [sendingVoice, setSendingVoice] = useState(false);
  const sendAfterCapture = useRef(false);
  const resumeAfterVoice = useRef(false);
  const source = useRef<{
    language: Lang;
    source: "server_stt" | "client_stt";
  } | null>(null);
  const [pendingPhotos, setPendingPhotos] = useState<File[]>([]);
  const [uploading, setUploading] = useState("");
  const [message, setMessage] = useState("");
  const task = useTask();
  const thread = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const input = composer.current;
    if (!input) return;
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 180)}px`;
  }, [text, voice.liveText]);
  useEffect(() => {
    if (!visible) {
      chatRequest.current?.abort();
      sendAfterCapture.current = false;
      if (listening) voice.cancel();
      setSendingVoice(false);
    }
  }, [visible]);
  useEffect(() => () => chatRequest.current?.abort(), []);
  useEffect(() => {
    if (!visible || !thread.current?.offsetParent) return;
    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    thread.current.scrollIntoView({
      block: "nearest",
      behavior: reducedMotion ? "instant" : "smooth",
    });
  }, [turns.length, draft?.status, receipt, visible]);
  function apply(result: Draft) {
    const updated = {
      ...result,
      stream_token: result.stream_token || draft?.stream_token,
    };
    setDraft(updated);
    if (
      !updated.ui_actions?.some((action) => action.type === "REQUEST_LOCATION")
    )
      setShowLocation(false);
    const reply = result.citizen_message || result.questions?.join("\n");
    if (reply) setTurns((prev) => [...prev, { text: reply, user: false }]);
    return updated;
  }
  async function send(value: string) {
    if (!value.trim() || task.busy || receipt) return;
    await task.run(async () => {
      const controller = new AbortController();
      chatRequest.current = controller;
      setStreamedReply("");
      setMessage("");
      setSending(true);
      const submitted = value.trim();
      setTurns((prev) => [...prev, { text: submitted, user: true }]);
      setText("");
      try {
        const body = { message_id: crypto.randomUUID(), text: submitted };
        const result = await api.streamChat(
          draft
            ? { ...body, draft_id: draft.draft_id }
            : {
                ...body,
                channel: "WEB",
                language_code: source.current?.language || lang,
                transcript_source: source.current?.source || "client_stt",
                privacy_requested: privacy,
              },
          {
            auth: !draft && !anonymous && !!account,
            token: draft?.stream_token,
            signal: controller.signal,
          },
          (delta) => {
            if (chatRequest.current === controller)
              setStreamedReply((current) => current + delta);
          },
        );
        if (chatRequest.current !== controller || controller.signal.aborted)
          return;
        source.current = null;
        apply(result);
      } catch (error) {
        if (chatRequest.current === controller) {
          setTurns((prev) => prev.slice(0, -1));
          setText(value);
        }
        if (!controller.signal.aborted) throw error;
      } finally {
        if (chatRequest.current === controller) {
          chatRequest.current = null;
          setStreamedReply("");
          setSending(false);
        }
      }
    });
  }
  function submitComposer() {
    if (task.busy || sendAfterCapture.current || voice.phase === "starting")
      return;
    if (voice.phase === "recording" || voice.phase === "transcribing") {
      sendAfterCapture.current = true;
      setSendingVoice(true);
      if (voice.phase === "recording") voice.stop();
      return;
    }
    void send(text);
  }
  function cancelDictation() {
    sendAfterCapture.current = false;
    setSendingVoice(false);
    voice.cancel();
    composer.current?.focus();
  }
  async function saveLocation(place: PlaceDetails) {
    if (!draft) return;
    await task.run(async () => {
      const details = locationReply(place);
      const result = await api.draft(
        draft,
        "edit",
        {
          broad_location_taluka: place.taluka,
          address: place.address,
          nearby_landmark: place.landmark,
        },
        "PATCH",
      );
      setTurns((prev) => [...prev, { text: details, user: true }]);
      apply(result);
      setShowLocation(false);
    });
  }
  async function saveChanges(change: DraftChanges) {
    if (!draft) return;
    await task.run(async () => {
      const before = draft.draft_card;
      const patch: Record<string, string> = {};
      if (
        change.place.taluka !== (before.broad_location_taluka || "") ||
        change.place.address !==
          (before.address ||
            (!before.nearby_landmark ? before.broad_location_locality : "") ||
            "") ||
        change.place.landmark !== (before.nearby_landmark || "")
      ) {
        patch.broad_location_taluka = change.place.taluka;
        patch.address = change.place.address;
        patch.nearby_landmark = change.place.landmark;
      }
      if (change.summary !== (before.scrubbed_summary || ""))
        patch.scrubbed_summary = change.summary;
      if (change.urgency && change.urgency !== before.urgency)
        patch.urgency = change.urgency;
      if (Object.keys(patch).length)
        apply(await api.draft(draft, "edit", patch, "PATCH"));
      setEditing(false);
      setMessage("Draft updated. Review the latest details before submission.");
    });
  }
  function dictate() {
    if (voice.phase === "recording") {
      voice.stop();
      return;
    }
    setMessage("");
    const original = text;
    void voice.start(
      lang,
      ({ text: transcript, language, source: provider }) => {
        if (!transcript.trim()) return;
        source.current = {
          language,
          source: provider === "deepgram" ? "server_stt" : "client_stt",
        };
        const combined = [original.trim(), transcript.trim()]
          .filter(Boolean)
          .join(" ");
        if (sendAfterCapture.current) {
          resumeAfterVoice.current = true;
          void send(combined);
        } else {
          setText(combined);
        }
      },
      () => {
        sendAfterCapture.current = false;
        setSendingVoice(false);
        if (resumeAfterVoice.current) voice.clearNotice();
        else requestAnimationFrame(() => composer.current?.focus());
        resumeAfterVoice.current = false;
      },
    );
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
  async function uploadToDraft(current: Draft, files: File[]) {
    let next = current;
    try {
      for (const [index, file] of files.entries()) {
        setUploading(`Uploading photo ${index + 1} of ${files.length}…`);
        const uploaded = await api.upload(next, file);
        next = { ...uploaded, stream_token: next.stream_token };
        setDraft(next);
        setPendingPhotos((previous) =>
          previous.filter((item) => item !== file),
        );
      }
    } finally {
      setUploading("");
    }
  }
  async function upload(files: FileList | null) {
    if (!files?.length || task.busy || !draft || !photoAction) return;
    const selected = Array.from(files);
    if (fileInput.current) fileInput.current.value = "";
    await task.run(async () => {
      const all = [...pendingPhotos, ...selected];
      const limit =
        typeof photoAction.max_files === "number" ? photoAction.max_files : 3;
      if (all.length + (draft.attachments?.length || 0) > limit)
        throw new Error(`You can attach up to ${limit} photos.`);
      if (
        all.some(
          (file) =>
            !["image/jpeg", "image/png", "image/webp"].includes(file.type) ||
            file.size > 5 * 1024 * 1024,
        )
      )
        throw new Error("Choose a JPG, PNG or WebP photo of 5 MB or less.");
      setPendingPhotos(all);
      await uploadToDraft(draft, all);
    });
  }
  const actions = draft?.ui_actions ?? [];
  const locationAction = actions.find(
    (action) => action.type === "REQUEST_LOCATION",
  );
  const photoAction = actions.find(
    (action) => action.type === "REQUEST_IMAGES",
  );
  const reviewing = draft?.status === "AWAITING_CONFIRM";
  function newReport() {
    if (task.busy && !chatRequest.current) return false;
    if (
      !receipt &&
      (draft || text.trim() || pendingPhotos.length || listening) &&
      !window.confirm("Discard this draft and start a new grievance?")
    )
      return false;
    cancelDictation();
    chatRequest.current?.abort();
    chatRequest.current = null;
    setSending(false);
    setStreamedReply("");
    source.current = null;
    setDraft(null);
    setShowLocation(false);
    setReceipt(null);
    setTurns([]);
    setText("");
    setPrivacy(false);
    setPendingPhotos([]);
    setMessage("");
    task.setError("");
    requestAnimationFrame(() => composer.current?.focus());
    return true;
  }
  useImperativeHandle(newReportRef, () => newReport);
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
                  local(
                    lang,
                    "Water pipe leaking near Shivaji Chowk, Nanded",
                    "शिवाजी चौक, नांदेड़ के पास पाइप लीक है",
                    "नांदेडच्या शिवाजी चौकाजवळ पाण्याची गळती",
                  ),
                  local(
                    lang,
                    "Streetlights out near Hadgaon bus stand",
                    "हदगांव बस स्टैंड के पास स्ट्रीट लाइट बंद हैं",
                    "हदगाव बसस्थानकाजवळ पथदिवे बंद आहेत",
                  ),
                  local(
                    lang,
                    "Garbage piling up outside the market",
                    "बाज़ार के बाहर कचरा जमा है",
                    "बाजाराबाहेर कचरा साचला आहे",
                  ),
                  local(
                    lang,
                    "Report a confidential safety issue",
                    "सुरक्षा की गोपनीय शिकायत",
                    "सुरक्षेबद्दल गोपनीय तक्रार",
                  ),
                ].map((item) => (
                  <button
                    key={item}
                    onClick={() => {
                      setText(item);
                      if (
                        item.startsWith(
                          local(
                            lang,
                            "Report a confidential",
                            "सुरक्षा की गोपनीय",
                            "सुरक्षेबद्दल गोपनीय",
                          ),
                        )
                      )
                        setPrivacy(true);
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
                {!turn.user && <ReplyPlayback text={turn.text} lang={lang} />}
              </div>
            ))}
            {sending && (
              <div role="status" className="bubble agent pending">
                {streamedReply ? (
                  <p>{streamedReply}</p>
                ) : (
                  <span className="typing-dots" aria-hidden="true">
                    <i />
                    <i />
                    <i />
                  </span>
                )}
                <span className="sr-only">Assistant is responding</span>
              </div>
            )}
          </div>
          {draft && !receipt && (
            <>
              {locationAction && (
                <section
                  className="intake-action"
                  aria-label="Location requested"
                >
                  <div className="intake-action-heading">
                    <MapPin size={18} />
                    <h2>
                      {local(
                        lang,
                        "Incident location",
                        "घटना का स्थान",
                        "घटनेचे ठिकाण",
                      )}
                    </h2>
                  </div>
                  <div className="actions">
                    <button
                      type="button"
                      className="button secondary"
                      disabled={task.busy}
                      onClick={locate}
                    >
                      {t("location")}
                    </button>
                    {locationAction.allow_manual !== false && (
                      <button
                        type="button"
                        className="text-button"
                        aria-expanded={showLocation}
                        disabled={task.busy}
                        onClick={() => setShowLocation((open) => !open)}
                      >
                        {local(
                          lang,
                          "Enter manually",
                          "स्थान लिखें",
                          "ठिकाण लिहा",
                        )}
                      </button>
                    )}
                    {draft.draft_card.broad_location_taluka &&
                      draft.missing_required_fields?.includes(
                        "location_spot",
                      ) && (
                        <button
                          type="button"
                          className="text-button"
                          disabled={task.busy}
                          onClick={() =>
                            void task.run(async () => {
                              apply(await api.draft(draft, "location-review"));
                            })
                          }
                        >
                          {local(
                            lang,
                            "I don’t know the exact location",
                            "मुझे सही स्थान नहीं पता",
                            "मला नेमके ठिकाण माहीत नाही",
                          )}
                        </button>
                      )}
                  </div>
                  {showLocation && (
                    <LocationDetails
                      key={draft.draft_id}
                      card={draft.draft_card}
                      lang={lang}
                      busy={task.busy}
                      onSave={saveLocation}
                    />
                  )}
                </section>
              )}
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
              {photoAction && (
                <section className="intake-action" aria-label="Optional photos">
                  <div className="intake-action-heading">
                    <ImagePlus size={18} />
                    <h2>
                      {local(
                        lang,
                        "Optional photos",
                        "वैकल्पिक फ़ोटो",
                        "ऐच्छिक फोटो",
                      )}
                    </h2>
                  </div>
                  <div className="actions">
                    <button
                      type="button"
                      className="button secondary"
                      disabled={task.busy}
                      onClick={() => fileInput.current?.click()}
                    >
                      {t("photos")}
                    </button>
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
                    {!!draft.attachments?.length && (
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
                    )}
                  </div>
                </section>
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
                  {draft.draft_card.anon_relay_token && (
                    <span>{draft.draft_card.anon_relay_token}</span>
                  )}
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
                      draft.draft_card.broad_location_locality ||
                        [
                          draft.draft_card.address,
                          draft.draft_card.nearby_landmark,
                        ]
                          .filter(Boolean)
                          .join(", "),
                      draft.draft_card.broad_location_taluka,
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
              {typeof draft.draft_card.latitude === "number" &&
                typeof draft.draft_card.longitude === "number" && (
                  <p className="caption">
                    <MapPin size={14} /> GPS pin ·{" "}
                    {draft.draft_card.latitude.toFixed(5)},{" "}
                    {draft.draft_card.longitude.toFixed(5)}
                  </p>
                )}
              {draft.needs_location_triage && (
                <p className="caption">
                  An officer will confirm the taluka from the location you
                  provided.
                </p>
              )}
              <div className="actions">
                <button
                  className="button primary"
                  disabled={task.busy}
                  onClick={() =>
                    void task.run(async () => {
                      const result = await api.confirm(draft);
                      setReceipt(result);
                      onFiled(result);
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
                <button className="text-button" onClick={newReport}>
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
            onDragOver={(event) => {
              if (event.dataTransfer.types.includes("Files"))
                event.preventDefault();
            }}
            onDrop={(event) => {
              if (!event.dataTransfer.files.length) return;
              event.preventDefault();
              void upload(event.dataTransfer.files);
            }}
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              submitComposer();
            }}
          >
            {draft?.draft_card.privacy_mode !== "MASKED_RELAY" && (
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={privacy}
                  disabled={task.busy}
                  onChange={(event) => {
                    if (!draft) {
                      setPrivacy(event.target.checked);
                    } else if (event.target.checked) {
                      void task.run(async () =>
                        apply(
                          await api.draft(
                            draft,
                            "edit",
                            { privacy_requested: true },
                            "PATCH",
                          ),
                        ),
                      );
                    }
                  }}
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
              value={
                listening && voice.liveText
                  ? [text, voice.liveText].filter(Boolean).join(" ")
                  : text
              }
              readOnly={listening}
              disabled={task.busy}
              onChange={(e) => {
                if (!e.target.value) source.current = null;
                setText(e.target.value);
              }}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  submitComposer();
                }
              }}
              maxLength={12000}
              placeholder={t("placeholder")}
              rows={1}
            />
            <input
              ref={fileInput}
              type="file"
              hidden
              multiple
              accept="image/jpeg,image/png,image/webp"
              onChange={(event) => void upload(event.target.files)}
            />
            {pendingPhotos.length > 0 && (
              <div className="attachments">
                {pendingPhotos.map((file, index) => (
                  <PendingPhoto
                    key={`${file.name}-${index}`}
                    file={file}
                    remove={() =>
                      setPendingPhotos((previous) =>
                        previous.filter((item) => item !== file),
                      )
                    }
                  />
                ))}
              </div>
            )}
            {uploading && (
              <p role="status" className="caption">
                {uploading}
              </p>
            )}
            <div className="composer-actions">
              <div className="voice-controls">
                <button
                  className={`button composer-mic ${listening ? "recording" : ""}`}
                  type="button"
                  onClick={dictate}
                  aria-label={listening ? t("stop") : t("dictate")}
                  title={listening ? t("stop") : t("dictate")}
                  disabled={
                    task.busy ||
                    voice.phase === "starting" ||
                    voice.phase === "transcribing"
                  }
                >
                  {listening ? <Square size={17} /> : <Mic size={19} />}
                </button>
                {listening && (
                  <button
                    className="text-button voice-cancel"
                    type="button"
                    onClick={cancelDictation}
                  >
                    {t("cancel")}
                  </button>
                )}
                {voice.phase === "recording" && (
                  <span className="voice-meter" aria-hidden="true">
                    <i />
                    <i />
                    <i />
                    <i />
                    <i />
                  </span>
                )}
              </div>
              <button
                className="button primary composer-send"
                aria-label={t("send")}
                title={
                  listening
                    ? local(
                        lang,
                        "Finish recording and send",
                        "रिकॉर्डिंग पूरी करके भेजें",
                        "रेकॉर्डिंग पूर्ण करून पाठवा",
                      )
                    : t("send")
                }
                disabled={
                  task.busy ||
                  sendingVoice ||
                  voice.phase === "starting" ||
                  (!listening && !text.trim())
                }
              >
                {sendingVoice ? (
                  <LoaderCircle className="voice-spinner" size={19} />
                ) : (
                  <ArrowUp size={21} />
                )}
              </button>
            </div>
            {(voice.notice || sendingVoice) && (
              <p role="status" className="voice-status">
                {sendingVoice
                  ? local(
                      lang,
                      "Finishing your recording…",
                      "रिकॉर्डिंग पूरी हो रही है…",
                      "रेकॉर्डिंग पूर्ण होत आहे…",
                    )
                  : voice.notice}
                {voice.phase === "recording" &&
                  !sendingVoice &&
                  ` ${local(
                    lang,
                    "Send when ready, or stop to review.",
                    "तैयार होने पर भेजें, या जाँचने के लिए रोकें।",
                    "तयार झाल्यावर पाठवा किंवा तपासण्यासाठी थांबा.",
                  )}`}
              </p>
            )}
          </form>
        )}
      </section>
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
