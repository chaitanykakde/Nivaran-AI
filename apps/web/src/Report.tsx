import {
  pendingStart,
  queueStart,
  clearPendingStart,
  pendingSubmission,
  queueSubmission,
  clearPendingSubmission,
} from "./submissionQueue";
import { PolicyFields } from "./PolicyFields";
/// <reference types="vite/client" />
import {
  FormEvent,
  type Ref,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  ArrowUp,
  Mic,
  Square,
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
  HelpCircle,
} from "lucide-react";
import { api, ApiError, Draft, Receipt, Account } from "./api";
import DraftEditor, { DraftChanges } from "./DraftEditor";
import HowToGuide from "./HowToGuide";
import LocationDetails, {
  PlaceDetails,
  locationReply,
} from "./LocationDetails";
import { Lang, translator, local } from "./i18n";
import { Notice, useTask, readStore, saveStore, readable } from "./shared";
import ReplyPlayback from "./ReplyPlayback";
import { useDictation } from "./useDictation";
import {
  AIActionCard,
  AIAttachment,
  AIChatComposer,
  AIMessage,
  AISendButton,
  AIThinkingIndicator,
  VoiceWave,
} from "./components/ui/AIChat";
import { clearSavedDraft, readSavedDraft, saveDraft, Turn } from "./savedDraft";
type PhotoUpload = {
  file: File;
  state: "uploading" | "failed";
  error: string;
};
function PendingPhoto({
  photo: { file, state, error },
  lang,
  busy,
  retry,
  remove,
}: {
  photo: PhotoUpload;
  lang: Lang;
  busy: boolean;
  retry: () => void;
  remove: () => void;
}) {
  const [preview, setPreview] = useState("");
  useEffect(() => {
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return (
    <AIAttachment>
      {preview && <img src={preview} alt={file.name} />}
      {state === "uploading" ? (
        <figcaption role="status">
          {local(
            lang,
            "Checking photo…",
            "फ़ोटो जाँची जा रही है…",
            "फोटो तपासत आहे…",
          )}
        </figcaption>
      ) : (
        <>
          <button
            type="button"
            aria-label={`Remove ${file.name}`}
            disabled={busy}
            onClick={remove}
          >
            <X size={16} />
          </button>
          <figcaption role="alert">
            {error}{" "}
            <a
              href="#retry-photo"
              role="button"
              onClick={(event) => {
                event.preventDefault();
                if (!busy) retry();
              }}
            >
              {local(lang, "Try again", "फिर कोशिश करें", "पुन्हा प्रयत्न करा")}
            </a>
          </figcaption>
        </>
      )}
    </AIAttachment>
  );
}
type LocationFailure =
  | "locationBlocked"
  | "locationUnsupported"
  | "locationUnavailable"
  | "locationTimeout";

function needsExactLocation(fields?: string[] | null) {
  return (
    fields?.some(
      (field) =>
        field === "location_spot" || field === "broad_location_locality",
    ) ?? false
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
  const [reportParams, setReportParams] = useSearchParams();
  const accountDraftId = visible && account && !anonymous ? reportParams.get("draft") : null;
  const owner = anonymous || !account ? "guest" : account.email;
  const [resumeAttempt, setResumeAttempt] = useState(0);
  const [saved] = useState(() => readSavedDraft(owner));
  const pendingTurn = useRef(saved?.pending ?? null);
  const [draft, setDraft] = useState<Draft | null>(saved?.draft ?? null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [turns, setTurns] = useState<Turn[]>(() => {
    const list = saved?.turns ?? [];
    // An unanswered message goes back to the composer so it can be sent again.
    return saved?.pending && list.length > 0 && list[list.length - 1].user
      ? list.slice(0, -1)
      : list;
  });
  const [text, setText] = useState(saved?.pending?.text || saved?.text || "");
  const [privacy, setPrivacy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [showGuide, setShowGuide] = useState(false);
  const [showLocation, setShowLocation] = useState(false);
  const [confirmedMapAddress, setConfirmedMapAddress] = useState<string | null>(
    null,
  );
  const [locating, setLocating] = useState(false);
  const [locationFailure, setLocationFailure] =
    useState<LocationFailure | null>(null);
  const voice = useDictation();
  const listening = voice.phase !== "idle";
  const [sending, setSending] = useState(false);
  const [streamedReply, setStreamedReply] = useState("");
  const [stage, setStage] = useState("");
  const stopLocating = useRef<(() => void) | null>(null);
  const chatRequest = useRef<AbortController | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const source = useRef<{
    language: Lang;
    source: "server_stt" | "client_stt";
  } | null>(null);
  const [pendingPhotos, setPendingPhotos] = useState<PhotoUpload[]>([]);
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
      if (listening) voice.cancel();
    }
  }, [visible]);
  useEffect(
    () => () => {
      chatRequest.current?.abort();
      stopLocating.current?.();
    },
    [],
  );
  const confidential =
    privacy || draft?.draft_card.privacy_mode === "MASKED_RELAY";
  useEffect(() => {
    if (receipt) clearSavedDraft();
    else
      saveDraft(
        { owner, draft, turns, text, pending: pendingTurn.current },
        confidential,
      );
  }, [owner, draft, turns, text, receipt, confidential, sending]);
  useEffect(() => {
    const previous = saved?.draft;
    if (!previous?.stream_token || accountDraftId) return;
    void task.run(async () => {
      let current: Draft;
      try {
        current = await api.resume(previous);
      } catch (error) {
        if (
          error instanceof ApiError &&
          [401, 404, 410].includes(error.status)
        ) {
          setDraft(null);
          setTurns([]);
          pendingTurn.current = null;
          setMessage(
            local(
              lang,
              "Your earlier draft is no longer open. Please describe the issue again.",
              "आपका पिछला मसौदा अब खुला नहीं है। कृपया समस्या फिर से बताएँ।",
              "तुमचा आधीचा मसुदा आता खुला नाही. कृपया समस्या पुन्हा सांगा.",
            ),
          );
        }
        return; // Offline: keep working from the copy saved in this tab.
      }
      setDraft({ ...current, stream_token: previous.stream_token });
      const reply = current.citizen_message;
      setTurns((shown) =>
        reply &&
        ![...shown]
          .reverse()
          .find((turn) => !turn.user)
          ?.text.endsWith(reply)
          ? [...shown, { text: reply, user: false }]
          : shown,
      );
      if (current.google_address_suggestion) {
        if (needsExactLocation(current.missing_required_fields))
          setShowLocation(true);
        else setConfirmedMapAddress(current.google_address_suggestion);
      }
    });
  }, []);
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
  function showReceipt(result: Receipt) {
    clearPendingSubmission(owner);
    setMessage("");
    setReceipt(result);
    setDraft(null);
    onFiled(result);
    const saved = readStore<Receipt[]>("nivaran-react-receipts", []);
    saveStore(
      "nivaran-react-receipts",
      [
        result,
        ...saved.filter((entry) => entry.grievance_id !== result.grievance_id),
      ].slice(0, 20),
    );
  }

  function apply(result: Draft) {
    const updated = {
      ...result,
      stream_token: result.stream_token || draft?.stream_token,
    };
    if (
      updated.draft_id !== draft?.draft_id ||
      updated.draft_card.latitude !== draft?.draft_card.latitude ||
      updated.draft_card.longitude !== draft?.draft_card.longitude ||
      updated.draft_card.address ||
      needsExactLocation(updated.missing_required_fields)
    ) {
      setConfirmedMapAddress(null);
    }
    if (result.receipt) showReceipt(result.receipt);
    else setDraft(updated.intent === "NO_GRIEVANCE" ? null : updated);
    if (
      !updated.ui_actions?.some((action) => action.type === "REQUEST_LOCATION")
    )
      setShowLocation(false);
    setLocationFailure(null);
    const reply = result.citizen_message || result.questions?.join("\n");
    if (reply)
      setTurns((prev) =>
        prev[prev.length - 1]?.text === reply && !prev[prev.length - 1]?.user
          ? prev
          : [...prev, { text: reply, user: false }],
      );
    return updated;
  }
  useEffect(() => {
    let active = true;
    async function recover() {
      const operation = pendingSubmission(owner);
      if (!operation) {
        const opening = pendingStart(owner);
        if (opening)
          try {
            const recovered = await api.recoverStart(opening);
            if (active) {
              clearPendingStart(owner);
              apply(recovered);
            }
          } catch (error) {
            if (error instanceof ApiError && [404, 410].includes(error.status))
              clearPendingStart(owner);
          }
        return;
      }
      try {
        const result = await api.submitRecoverable(operation);
        if (active) showReceipt(result);
      } catch (error) {
        if (!active) return;
        if (
          error instanceof ApiError &&
          [401, 403, 409, 410, 422].includes(error.status)
        ) {
          clearPendingSubmission(owner);
          setMessage(
            "Please reopen your draft and review it before submitting again. Your report has not been submitted twice.",
          );
        } else
          setMessage(
            "We are waiting for a connection to check your submission. Keep this browser's saved data until your receipt appears.",
          );
      }
    }
    void recover();
    window.addEventListener("online", recover);
    return () => {
      active = false;
      window.removeEventListener("online", recover);
    };
  }, [owner]);
  useEffect(() => {
    if (!accountDraftId) return;
    // Submission recovery owns its stream token until the filing outcome is known.
    if (pendingSubmission(owner)) return;
    let current = true;
    function clearDraftLink() {
      if (current) setReportParams(previous => {
        const next = new URLSearchParams(previous);
        next.delete("draft");
        return next;
      }, { replace: true });
    }
    void task.run(async () => {
      try {
        const draft = await api.reopenAccountDraft(accountDraftId);
        if (!current) return;
        setReceipt(null);
        setTurns([]);
        setText("");
        pendingTurn.current = null;
        apply(draft);
        clearDraftLink();
      } catch (error) {
        if (error instanceof ApiError && [403, 404, 410].includes(error.status))
          clearDraftLink();
        throw error;
      }
    });
    return () => { current = false; };
  }, [accountDraftId, owner, resumeAttempt]);
  async function send(value: string) {
    if (!value.trim() || task.busy || receipt) return;
    await task.run(async () => {
      const controller = new AbortController();
      chatRequest.current = controller;
      setStreamedReply("");
      setMessage("");
      setSending(true);
      const submitted = value.trim();
      // A retry of the same words keeps its ID, so the service answers it once.
      // A first message can be replayed for two minutes; a reply at any time.
      const previous = pendingTurn.current;
      const messageId =
        previous?.text === submitted &&
        (draft || Date.now() - previous.at < 110_000)
          ? previous.id
          : crypto.randomUUID();
      pendingTurn.current = {
        id: messageId,
        text: submitted,
        at: messageId === previous?.id ? previous.at : Date.now(),
      };
      setStage("reading");
      const slow = setTimeout(() => setStage("slow"), 12_000);
      setTurns((prev) => [...prev, { text: submitted, user: true }]);
      setText("");
      try {
        const body = { message_id: messageId, text: submitted };
        const result = await api.streamChat(
          draft
            ? { ...body, draft_id: draft.draft_id }
            : {
                ...body,
                channel: "WEB",
                draft_access_token: queueStart(owner, messageId).access_token,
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
          (next) => {
            if (chatRequest.current === controller)
              setStage((current) => (current === "slow" ? current : next));
          },
        );
        if (chatRequest.current !== controller || controller.signal.aborted)
          return;
        clearPendingStart(owner);
        source.current = null;
        pendingTurn.current = null;
        apply(result);
      } catch (error) {
        if (chatRequest.current === controller) {
          setTurns((prev) => prev.slice(0, -1));
          setText(value);
        }
        if (!controller.signal.aborted) throw error;
      } finally {
        clearTimeout(slow);
        if (chatRequest.current === controller) {
          chatRequest.current = null;
          setStreamedReply("");
          setStage("");
          setSending(false);
        }
      }
    });
  }
  function submitComposer() {
    if (task.busy || voice.phase !== "idle") return;
    void send(text);
  }
  function cancelDictation() {
    voice.cancel();
    composer.current?.focus();
  }
  async function saveLocation(place: PlaceDetails, confirmSuggestion: boolean) {
    if (!draft) return;
    await task.run(async () => {
      const details = confirmSuggestion
        ? local(
            lang,
            "Use the suggested location.",
            "सुझाया गया स्थान इस्तेमाल करें।",
            "सुचवलेले ठिकाण वापरा.",
          )
        : locationReply(place);
      const result = await api.draft(
        draft,
        "edit",
        {
          broad_location_taluka: place.taluka,
          ...(confirmSuggestion
            ? { confirm_suggested_location: true }
            : { address: place.address }),
          nearby_landmark: place.landmark,
        },
        "PATCH",
      );
      setTurns((prev) => [...prev, { text: details, user: true }]);
      apply(result);
      setConfirmedMapAddress(
        confirmSuggestion ? (draft.google_address_suggestion ?? null) : null,
      );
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
        setText(combined);
      },
      () => requestAnimationFrame(() => composer.current?.focus()),
    );
  }
  function locate() {
    if (!draft || task.busy) return;
    setLocationFailure(null);
    task.setError("");
    if (!window.isSecureContext || !navigator.geolocation) {
      setLocationFailure("locationUnsupported");
      return;
    }
    setLocating(true);
    void task.run(async () => {
      try {
        const position = await new Promise<GeolocationPosition | null>(
          (resolve) => {
            stopLocating.current = () => resolve(null);
            navigator.geolocation.getCurrentPosition(
              resolve,
              (error) => {
                if (error.code === 1) {
                  setLocationFailure(
                    window.self !== window.top
                      ? "locationUnsupported"
                      : "locationBlocked",
                  );
                } else {
                  setLocationFailure(
                    error.code === 3
                      ? "locationTimeout"
                      : "locationUnavailable",
                  );
                }
                resolve(null);
              },
              {
                timeout: 15000,
                maximumAge: 0,
                enableHighAccuracy: draft.draft_card.location_source === "GPS",
              },
            );
          },
        );
        stopLocating.current = null;
        if (!position) return;
        const result = await api.draft(draft, "location", {
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          accuracy_meters: position.coords.accuracy,
        });
        apply(result);
        if (
          needsExactLocation(result.missing_required_fields) &&
          result.draft_card.broad_location_taluka &&
          result.ui_actions?.some(
            (action) =>
              action.type === "REQUEST_LOCATION" &&
              action.allow_manual !== false,
          )
        ) {
          setShowLocation(true);
        }
      } finally {
        stopLocating.current = null;
        setLocating(false);
      }
    });
  }
  async function uploadToDraft(current: Draft, files: File[]) {
    setPendingPhotos((previous) => [
      ...previous.filter((item) => !files.includes(item.file)),
      ...files.map((file): PhotoUpload => ({
        file,
        state: "uploading",
        error: "",
      })),
    ]);
    await Promise.all(
      files.map(async (file) => {
        try {
          const uploaded = await api.upload(current, file);
          setDraft((latest) =>
            latest && latest.draft_id === current.draft_id
              ? { ...uploaded, stream_token: latest.stream_token }
              : latest,
          );
          setPendingPhotos((previous) =>
            previous.filter((item) => item.file !== file),
          );
        } catch (error) {
          const detail =
            error instanceof Error
              ? error.message
              : local(
                  lang,
                  "Could not upload this photo.",
                  "यह फ़ोटो अपलोड नहीं हो सकी।",
                  "हा फोटो अपलोड होऊ शकला नाही.",
                );
          setPendingPhotos((previous) =>
            previous.map((item) =>
              item.file === file
                ? { ...item, state: "failed", error: detail }
                : item,
            ),
          );
        }
      }),
    );
  }
  async function upload(files: FileList | null) {
    if (!files?.length || task.busy || !draft || !photoAction) return;
    const selected = Array.from(files);
    if (fileInput.current) fileInput.current.value = "";
    await task.run(async () => {
      const limit =
        typeof photoAction.max_files === "number" ? photoAction.max_files : 3;
      if (
        pendingPhotos.length +
          selected.length +
          (draft.attachments?.length || 0) >
        limit
      )
        throw new Error(`You can attach up to ${limit} photos.`);
      if (
        selected.some(
          (file) =>
            !["image/jpeg", "image/png", "image/webp"].includes(file.type) ||
            file.size > 5 * 1024 * 1024,
        )
      )
        throw new Error("Choose a JPG, PNG or WebP photo of 5 MB or less.");
      await uploadToDraft(draft, selected);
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
  const currentStep = receipt ? 2 : reviewing ? 1 : 0;
  function newReport() {
    if (pendingSubmission(owner)) {
      setMessage("Your submission is pending. Reconnect to recover the receipt before starting another report.");
      return false;
    }
    if (task.busy && !chatRequest.current) return false;
    if (
      !receipt &&
      (draft || text.trim() || pendingPhotos.length || listening) &&
      !window.confirm("Discard this draft and start a new grievance?")
    )
      return false;
    cancelDictation();
    stopLocating.current?.();
    chatRequest.current?.abort();
    chatRequest.current = null;
    pendingTurn.current = null;
    clearSavedDraft();
    setSending(false);
    setStreamedReply("");
    setStage("");
    source.current = null;
    setDraft(null);
    setConfirmedMapAddress(null);
    setShowLocation(false);
    setLocationFailure(null);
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
      <section className="chat-shell" aria-labelledby="report-title">
        <div className="chat-heading">
          <div>
            <p className="eyebrow">
              {anonymous || !account
                ? local(lang, "Guest report", "अतिथि शिकायत", "अतिथी तक्रार")
                : local(lang, "Citizen account", "नागरिक खाता", "नागरिक खाते")}
            </p>
            <h1 id="report-title">
              {local(
                lang,
                "Report a civic issue",
                "नागरिक समस्या की शिकायत",
                "नागरी समस्येची तक्रार",
              )}
            </h1>
            <p className="report-intro">
              {local(
                lang,
                "A clear report helps the right department take action.",
                "सही जानकारी से संबंधित विभाग को कार्रवाई करने में मदद मिलती है।",
                "स्पष्ट माहितीमुळे संबंधित विभागाला कार्यवाही करण्यास मदत होते.",
              )}
            </p>
          </div>
          <button
            type="button"
            className="guide-trigger"
            onClick={() => setShowGuide(true)}
          >
            <HelpCircle size={16} />
            <span>{local(lang, "How it works", "कैसे दर्ज करें", "कसे नोंदवावे")}</span>
          </button>
        </div>
        <ol
          className="report-progress"
          aria-label={local(
            lang,
            "Report progress",
            "शिकायत के चरण",
            "तक्रारीचे टप्पे",
          )}
        >
          {[
            local(lang, "Describe", "समस्या बताएँ", "समस्या सांगा"),
            local(lang, "Review", "जाँचें", "तपासा"),
            local(lang, "Get receipt", "रसीद पाएँ", "पावती मिळवा"),
          ].map((label, index) => (
            <li
              key={label}
              aria-current={index === currentStep ? "step" : undefined}
              className={index < currentStep ? "is-complete" : ""}
            >
              <span className="report-step-number" aria-hidden="true">
                {index < currentStep ? <Check size={14} /> : index + 1}
              </span>
              <span>{label}</span>
            </li>
          ))}
        </ol>
        <div className="chat-transcript" aria-busy={task.busy || sending}>
          {!turns.length && (
            <div className="chat-welcome">
              <h2 className="sr-only">
                {local(
                  lang,
                  "What happened, and where?",
                  "आपके मोहल्ले में क्या समस्या है?",
                  "आपल्या परिसरात कोणती समस्या आहे?",
                )}
              </h2>
              <p>
                {local(
                  lang,
                  "Include what happened and a street, area or nearby landmark. You can add photos in the next step.",
                  "अपनी भाषा में समस्या, स्थान और क्या हुआ बताएँ।",
                  "आपल्या शब्दांत समस्या, ठिकाण आणि काय घडले ते सांगा.",
                )}
              </p>
              <details className="intake-examples">
                <summary>
                  {local(lang, "Need an example?", "उदाहरण देखें", "उदाहरण पाहा")}
                </summary>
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
              </details>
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
              <AIMessage
                key={i}
                className={`bubble ${turn.user ? "user" : "agent"}`}
              >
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
              </AIMessage>
            ))}
            {sending && (
              <div role="status" className="bubble agent pending">
                {streamedReply ? (
                  <p>{streamedReply}</p>
                ) : (
                  <AIThinkingIndicator>
                    {stage === "checking"
                      ? local(
                          lang,
                          "Checking location and category…",
                          "स्थान और श्रेणी जाँची जा रही है…",
                          "ठिकाण आणि श्रेणी तपासत आहे…",
                        )
                      : stage === "preparing"
                        ? local(
                            lang,
                            "Preparing your next step…",
                            "अगला चरण तैयार किया जा रहा है…",
                            "पुढील पायरी तयार करत आहे…",
                          )
                        : stage === "slow"
                          ? local(
                              lang,
                              "Still working on your report…",
                              "आपकी शिकायत पर काम जारी है…",
                              "तुमच्या तक्रारीवर काम सुरू आहे…",
                            )
                          : local(
                              lang,
                              "Reading your message…",
                              "आपका संदेश पढ़ा जा रहा है…",
                              "तुमचा संदेश वाचत आहे…",
                            )}
                  </AIThinkingIndicator>
                )}
              </div>
            )}
          </div>
          {draft?.reminders?.map((reminder) => (
            <p key={reminder} className="notice" role="status">
              {reminder}
            </p>
          ))}
          {draft && !receipt && (
            <PolicyFields
              key={`${draft.draft_id}:${draft.policy_version}:${JSON.stringify(draft.policy_answers)}`}
              policy={draft}
              busy={task.busy}
              save={(answers) =>
                task.run(async () => {
                  apply(
                    await api.draft(draft, "policy-answers", {
                      policy_answers: answers,
                      policy_version: draft.policy_version,
                    }),
                  );
                })
              }
            />
          )}
          {draft && !receipt && (
            <>
              {locationAction && (
                <AIActionCard
                  className="intake-action"
                  label="Location requested"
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
                      {locating ? t("locationWaiting") : t("location")}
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
                      needsExactLocation(draft.missing_required_fields) && (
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
                  <p className="caption">
                    {local(
                      lang,
                      "A shared GPS pin can be used to suggest an address.",
                      "साझा किए गए GPS स्थान से पता सुझाया जा सकता है।",
                      "शेअर केलेल्या GPS ठिकाणावरून पत्ता सुचवला जाऊ शकतो.",
                    )}{" "}
                    <Link
                      to="/location-data"
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {local(
                        lang,
                        "Location data and terms",
                        "स्थान डेटा और शर्तें",
                        "स्थान डेटा आणि अटी",
                      )}
                    </Link>
                  </p>
                  {locating && (
                    <div className="actions" role="status">
                      <p className="caption">{t("locationPrompt")}</p>
                      <button
                        type="button"
                        className="text-button"
                        onClick={() => stopLocating.current?.()}
                      >
                        {local(lang, "Cancel", "रद्द करें", "रद्द करा")}
                      </button>
                    </div>
                  )}
                  {locationFailure && (
                    <Notice>
                      <div>
                        <p>{t(locationFailure)}</p>
                        {(locationFailure === "locationBlocked" ||
                          locationFailure === "locationUnsupported" ||
                          locationFailure === "locationTimeout" ||
                          locationFailure === "locationUnavailable") && (
                          <a
                            href="/report"
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            {t("locationOpenTab")}
                          </a>
                        )}
                      </div>
                    </Notice>
                  )}
                  {showLocation && (
                    <LocationDetails
                      key={`${draft.draft_id}:${draft.draft_card.broad_location_taluka ?? ""}:${draft.google_address_suggestion ?? ""}`}
                      card={draft.draft_card}
                      suggestedAddress={draft.google_address_suggestion}
                      lang={lang}
                      busy={task.busy}
                      onSave={saveLocation}
                    />
                  )}
                </AIActionCard>
              )}
              {draft.attachments?.length ? (
                <div className="attachments">
                  {draft.attachments.map((a, i) => (
                    <AIAttachment key={a.attachment_id || a.id || i}>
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
                    </AIAttachment>
                  ))}
                </div>
              ) : null}
              {photoAction && (
                <AIActionCard className="intake-action" label="Optional photos">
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
                  {draft.draft_card.address_from_gps && (
                    <p className="caption">
                      {local(
                        lang,
                        "Suggested address",
                        "सुझाया गया पता",
                        "सुचवलेला पत्ता",
                      )}
                      {" · "}
                      {draft.draft_card.address}{" "}
                      <a
                        href="https://www.openstreetmap.org/copyright"
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        © OpenStreetMap contributors
                      </a>
                    </p>
                  )}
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
                      {local(
                        lang,
                        "Continue without photos",
                        "बिना फ़ोटो के आगे बढ़ें",
                        "फोटोशिवाय पुढे जा",
                      )}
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
                </AIActionCard>
              )}
            </>
          )}
          {reviewing && !receipt && draft && (
            <AIActionCard className="review-card">
              <div className="section-heading">
                <h2>{t("review")}</h2>
                <span className="badge">
                  {readable(draft.draft_card.urgency || "MEDIUM")}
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
                  [
                    "Location",
                    draft.draft_card.broad_location_locality ||
                      [
                        draft.draft_card.address,
                        draft.draft_card.nearby_landmark,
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
              {draft.draft_card.address_from_gps && (
                <p className="caption">
                  {local(
                    lang,
                    "The map suggested this address from your GPS pin. Check it and use Edit details if needed.",
                    "नक्शे ने आपके GPS स्थान से यह पता सुझाया है। इसे जाँचें और ज़रूरत हो तो विवरण बदलें।",
                    "नकाशाने तुमच्या GPS ठिकाणावरून हा पत्ता सुचवला आहे. पत्ता तपासा आणि गरज असल्यास तपशील बदला.",
                  )}
                </p>
              )}
              {confirmedMapAddress && (
                <div className="notice">
                  <p>{confirmedMapAddress}</p>
                  <small translate="no">Google Maps</small>
                </div>
              )}
              {!confirmedMapAddress &&
                draft.draft_card.location_source === "GPS" &&
                !draft.draft_card.address && (
                  <p className="caption">
                    {local(
                      lang,
                      "The map couldn’t find a street address here. Use Edit details to add the address or a nearby landmark.",
                      "नक्शे को यहाँ का पता नहीं मिला। विवरण बदलें और पता या नज़दीकी पहचान जोड़ें।",
                      "नकाशाला इथला पत्ता सापडला नाही. तपशील बदलून पत्ता किंवा जवळची खूण जोडा.",
                    )}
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
                      try {
                        const result = draft.policy_version
                          ? await api.submitRecoverable(
                              queueSubmission(owner, draft),
                            )
                          : await api.confirm(draft);
                        showReceipt(result);
                      } catch (error) {
                        if (
                          error instanceof ApiError &&
                          [401, 403, 409, 410, 422].includes(error.status)
                        )
                          clearPendingSubmission(owner);
                        if (error instanceof ApiError && error.status === 409)
                          apply(await api.resume(draft));
                        if (pendingSubmission(owner)) {
                          setMessage("Submission pending. Keep this browser’s saved data. We’ll retry when you reconnect.");
                          return;
                        }
                        throw error;
                      }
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
            </AIActionCard>
          )}
          {receipt && (
            <AIActionCard className="receipt-card" role="status">
              <div className="receipt-header">
                <div className="receipt-badge" aria-hidden="true">
                  <Check size={20} strokeWidth={2.5} />
                </div>
                <div className="receipt-heading">
                  <p className="eyebrow">GRIEVANCE SUBMITTED</p>
                  <h2>{receipt.grievance_id}</h2>
                </div>
                <span className="receipt-status">
                  {readable(receipt.status)}
                </span>
              </div>
              <p className="receipt-summary">
                Your grievance has been registered. Use this reference number to
                track progress and respond to updates.
              </p>
              <div className="receipt-actions">
                <Link
                  className="button primary"
                  to={`/track?id=${encodeURIComponent(receipt.grievance_id)}`}
                >
                  {t("track")}
                </Link>
                <button
                  className="button secondary"
                  onClick={() =>
                    void task.run(async () => {
                      await navigator.clipboard.writeText(receipt.grievance_id);
                      setCopiedId(receipt.grievance_id);
                      setMessage("Reference number copied.");
                    })
                  }
                >
                  {copiedId === receipt.grievance_id ? (
                    <Check size={16} className="ai-copy-check" />
                  ) : (
                    <Copy size={16} />
                  )}
                  {copiedId === receipt.grievance_id ? "Copied" : "Copy ID"}
                </button>
                <button className="button secondary" onClick={saveReceipt}>
                  <Download size={16} />
                  {t("save")}
                </button>
                <button className="text-button" onClick={newReport}>
                  <Plus size={16} />
                  {t("newReport")}
                </button>
              </div>
            </AIActionCard>
          )}
          {task.error && (
            <Notice>
              {task.error} Your draft has been retained. Please try the action
              again.
              {accountDraftId && !pendingSubmission(owner) && (
                <button className="text-button" type="button" onClick={() => setResumeAttempt(attempt => attempt + 1)}>
                  {t("retry")}
                </button>
              )}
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
          <AIChatComposer
            aria-label={local(
              lang,
              "Report details",
              "शिकायत का विवरण",
              "तक्रारीचे तपशील",
            )}
            aria-busy={task.busy || sending}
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
            <label className="composer-label" htmlFor="message">
              {local(
                lang,
                turns.length ? "Add a detail" : "Describe the issue",
                turns.length ? "विवरण जोड़ें" : "समस्या बताएँ",
                turns.length ? "तपशील जोडा" : "समस्या सांगा",
              )}
            </label>
            <textarea
              id="message"
              aria-describedby="message-guidance"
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
                {pendingPhotos.map((photo, index) => (
                  <PendingPhoto
                    key={`${photo.file.name}-${index}`}
                    photo={photo}
                    lang={lang}
                    busy={task.busy}
                    retry={() => {
                      if (!draft) return;
                      void task.run(() => uploadToDraft(draft, [photo.file]));
                    }}
                    remove={() =>
                      setPendingPhotos((previous) =>
                        previous.filter((item) => item.file !== photo.file),
                      )
                    }
                  />
                ))}
              </div>
            )}
            <p id="message-guidance" className="composer-guidance">
              {local(
                lang,
                "Type or speak in English, हिन्दी or मराठी.",
                "अंग्रेज़ी, हिन्दी या मराठी में लिखें या बोलें।",
                "इंग्रजी, हिंदी किंवा मराठीत लिहा किंवा बोला.",
              )}
            </p>
            <div className="composer-actions">
              <div className="voice-controls">
                <button
                  className={`button composer-mic ${listening ? "recording" : ""}`}
                  type="button"
                  onClick={dictate}
                  aria-label={listening ? t("stop") : t("dictate")}
                  aria-pressed={listening}
                  title={listening ? t("stop") : t("dictate")}
                  disabled={
                    task.busy ||
                    voice.phase === "starting" ||
                    voice.phase === "transcribing"
                  }
                >
                  {listening ? (
                    <Square size={18} aria-hidden="true" />
                  ) : (
                    <Mic size={18} strokeWidth={1.8} aria-hidden="true" />
                  )}
                  <span>
                    {listening
                      ? t("stop")
                      : local(lang, "Speak", "बोलें", "बोला")}
                  </span>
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
                  <VoiceWave level={voice.audioLevel} />
                )}
              </div>
              <AISendButton
                className={`button ${reviewing ? "secondary" : "primary"} composer-send`}
                aria-label={t("send")}
                title={t("send")}
                disabled={task.busy || listening || !text.trim()}
              >
                <ArrowUp size={17} />
                <span>{local(lang, "Continue", "आगे बढ़ें", "पुढे जा")}</span>
              </AISendButton>
            </div>
            {draft?.draft_card.privacy_mode !== "MASKED_RELAY" && (
              <div className="privacy-control">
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
                  <span>
                    {local(
                      lang,
                      "Hide my identity from the department",
                      "विभाग से मेरी पहचान छिपाएँ",
                      "विभागापासून माझी ओळख लपवा",
                    )}
                  </span>
                </label>
                <small className="privacy-hint">
                  {local(
                    lang,
                    "Officers see an anonymous ID only. Sensitive reports are protected automatically.",
                    "अधिकारियों को केवल गुमनाम आईडी दिखती है। संवेदनशील शिकायतें स्वतः सुरक्षित रहती हैं।",
                    "अधिकाऱ्यांना फक्त निनावी आयडी दिसतो. संवेदनशील तक्रारी आपोआप सुरक्षित राहतात.",
                  )}
                </small>
              </div>
            )}
            {voice.notice && (
              <p role="status" className="voice-status">
                {voice.notice}
                {voice.phase === "recording" &&
                  ` ${local(lang, "Stop to review your message.", "संदेश जाँचने के लिए रोकें।", "संदेश तपासण्यासाठी थांबा.")}`}
              </p>
            )}
          </AIChatComposer>
        )}
        {!receipt && (
          <p className="report-assurance">
            <ShieldCheck size={15} aria-hidden="true" />
            {local(
              lang,
              "Nothing is submitted until you review and confirm.",
              "आपकी जाँच और पुष्टि के बाद ही शिकायत दर्ज होगी।",
              "तुम्ही तपासून पुष्टी केल्यानंतरच तक्रार नोंदवली जाईल.",
            )}
          </p>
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
      <HowToGuide
        open={showGuide}
        lang={lang}
        onClose={() => setShowGuide(false)}
      />
    </main>
  );
}
