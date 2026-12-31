import { PolicyFields } from "./PolicyFields";
import { FormEvent, useEffect, useRef, useState } from "react";
import { useSearchParams, Link } from "react-router-dom";
import {
  Search,
  ShieldCheck,
  RefreshCw,
  FileText,
  Copy,
  Check,
  ArrowRight,
  MapPin,
  KeyRound,
  Eye,
  EyeOff,
} from "lucide-react";
import { api, ApiError, CaseMessage, CaseStatus, Receipt, caseId } from "./api";
import GrievanceTimeline from "./GrievanceTimeline";
import { Lang, translator, local } from "./i18n";
import { Notice, Skeleton, useTask, readStore, readable } from "./shared";
function ProofPhoto({
  path,
  receipt,
  label,
}: {
  path: string;
  receipt: string;
  label: string;
}) {
  const [source, setSource] = useState("");
  const [error, setError] = useState(false);
  useEffect(() => {
    setSource("");
    setError(false);
    let active = true,
      url = "";
    const controller = new AbortController();
    const safe = api.attachment(path);
    if (!safe) {
      setError(true);
      return;
    }
    const headers = new Headers();
    if (api.token) headers.set("Authorization", `Bearer ${api.token}`);
    if (receipt) headers.set("X-Case-Receipt", receipt);
    fetch(safe, { headers, signal: controller.signal, cache: "no-store" })
      .then((r) => {
        if (!r.ok) throw new Error();
        return r.blob();
      })
      .then((blob) => {
        url = URL.createObjectURL(blob);
        if (active) setSource(url);
        else URL.revokeObjectURL(url);
      })
      .catch(() => {
        if (active) setError(true);
      });
    return () => {
      active = false;
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [path, receipt]);
  return error ? (
    <p>This photo requires the linked account or private receipt.</p>
  ) : source ? (
    <a href={source} target="_blank" rel="noreferrer">
      <img src={source} alt={label} loading="lazy" />
    </a>
  ) : (
    <div
      className="skeleton proof-placeholder"
      role="status"
      aria-label="Loading photo"
    />
  );
}
function Clarifications({ id, receipt }: { id: string; receipt: string }) {
  const [messages, setMessages] = useState<CaseMessage[]>([]);
  const [reply, setReply] = useState("");
  const [unavailable, setUnavailable] = useState(false);
  const [loading, setLoading] = useState(true);
  const task = useTask();
  const load = async () =>
    setMessages((await api.messages(id, receipt)).messages);
  useEffect(() => {
    let active = true;
    void api
      .messages(id, receipt)
      .then((response) => {
        if (active) setMessages(response.messages);
      })
      .catch((error) => {
        if (!active) return;
        if (error instanceof ApiError && [403, 404].includes(error.status))
          setUnavailable(true);
        else
          task.setError(
            error instanceof Error ? error.message : "Could not load messages.",
          );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [id, receipt]);
  if (unavailable) return null;
  return (
    <section className="clarifications">
      <h3>Officer messages</h3>
      {task.error && <Notice>{task.error}</Notice>}
      {messages.length ? (
        <ol className="message-thread">
          {messages.map((message) => (
            <li key={message.id}>
              <strong>
                {message.sender_role === "CITIZEN" ? "You" : "Officer"}
              </strong>
              <time dateTime={message.created_at}>
                {new Date(message.created_at).toLocaleString()}
              </time>
              <p>{message.body}</p>
            </li>
          ))}
        </ol>
      ) : (
        <p>{loading ? "Loading messages…" : "No officer messages yet."}</p>
      )}
      {messages.some((message) => message.sender_role === "HUMAN_OFFICER") && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void task.run(async () => {
              await api.sendMessage(id, reply.trim(), receipt);
              setReply("");
              await load();
            });
          }}
        >
          <label>
            Reply to the officer
            <textarea
              value={reply}
              onChange={(event) => setReply(event.target.value)}
              maxLength={1500}
            />
          </label>
          <button
            className="button primary"
            disabled={task.busy || reply.trim().length < 3}
          >
            Send reply
          </button>
        </form>
      )}
    </section>
  );
}
export default function Track({ lang }: { lang: Lang }) {
  const t = translator(lang);
  const c = (en: string, hi: string, mr: string) => local(lang, en, hi, mr);
  const [params, setParams] = useSearchParams();
  const initial = params.get("id") || params.get("account_case") || "";
  const [id, setId] = useState(initial);
  const receipts = readStore<Receipt[]>("nivaran-react-receipts", []);
  const [receipt, setReceipt] = useState(
    receipts.find((r) => r.grievance_id === initial)?.receipt_token || "",
  );
  const [loadedReceipt, setLoadedReceipt] = useState("");
  const [showReceipt, setShowReceipt] = useState(false);
  const [result, setResult] = useState<CaseStatus | null>(null);
  const [note, setNote] = useState("");
  const [message, setMessage] = useState("");
  const [copied, setCopied] = useState(false);
  const [departmentNames, setDepartmentNames] = useState<
    Record<string, string>
  >({});
  const task = useTask();
  const action = useTask();
  const mounted = useRef(false);
  const currentRoute = useRef(initial);
  const handledRoute = useRef<string>();
  currentRoute.current = initial;
  async function load(raw = id, proof = receipt.trim()) {
    if (task.busy) return;
    const startedFrom = currentRoute.current;
    setMessage("");
    if (raw.trim().replace(/^#/, "").toUpperCase() !== result?.grievance_id)
      setResult(null);
    await task.run(async () => {
      const normalized = caseId(raw);
      const response = await api.status(normalized, proof).catch((error) => {
        if (
          proof &&
          error instanceof ApiError &&
          [403, 422].includes(error.status)
        )
          throw new Error(
            c(
              "This receipt token does not match this grievance ID. Check it, or clear it to see the public status.",
              "यह रसीद टोकन इस शिकायत क्रमांक से मेल नहीं खाता। इसे जाँचें, या सार्वजनिक स्थिति देखने के लिए हटाएँ।",
              "हे पावती टोकन या तक्रार क्रमांकाशी जुळत नाही. ते तपासा, किंवा सार्वजनिक स्थिती पाहण्यासाठी काढून टाका.",
            ),
          );
        throw error;
      });
      if (!mounted.current || currentRoute.current !== startedFrom) return;
      handledRoute.current = normalized;
      setId(normalized);
      setLoadedReceipt(proof);
      setResult(response);
      setCopied(false);
      setParams({ id: normalized }, { replace: true });
    });
  }
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    if (task.busy || handledRoute.current === initial) return;
    handledRoute.current = initial;
    const token =
      receipts.find((item) => item.grievance_id === initial)?.receipt_token ||
      "";
    setId(initial);
    setReceipt(token);
    setLoadedReceipt("");
    setNote("");
    setMessage("");
    if (initial) void load(initial, token);
    else setResult(null);
  }, [initial, task.busy]);
  useEffect(() => {
    if (!result?.responsible_department_id) return;
    let active = true;
    void api
      .request<{
        departments?: { department_id: string; department_name: string }[];
      }>("/api/reference/departments")
      .then(({ departments }) => {
        if (active)
          setDepartmentNames(
            Object.fromEntries(
              (departments ?? []).map((department) => [
                department.department_id,
                department.department_name,
              ]),
            ),
          );
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [result?.responsible_department_id]);
  async function feedback(decision: string) {
    if (!result) return;
    await action.run(async () => {
      await api.feedback(result.grievance_id, decision, loadedReceipt, note);
      setMessage("Your response has been recorded.");
      setResult(await api.status(result.grievance_id, loadedReceipt));
      setNote("");
    });
  }
  const before = (result?.citizen_photos || []) as {
    id: string;
    preview_url: string;
  }[];
  const proof = (result?.resolution_photos || []) as {
    id: string;
    preview_url: string;
    caption?: string;
  }[];
  const statusText: Record<string, string> = {
    SUBMITTED: c(
      "Your grievance has been received. Check this page for department updates.",
      "आपकी शिकायत प्राप्त हुई है। विभागीय अपडेट यहाँ देखें।",
      "आपली तक्रार मिळाली आहे. विभागाचे अद्यतन येथे पाहा.",
    ),
    IN_REVIEW: c(
      "The department is reviewing your grievance.",
      "विभाग आपकी शिकायत की समीक्षा कर रहा है।",
      "विभाग आपल्या तक्रारीचे परीक्षण करत आहे.",
    ),
    RESOLVED_PENDING_ACK: c(
      "The department has reported a resolution. Review the outcome and tell us whether the issue is fixed.",
      "विभाग ने समाधान बताया है। परिणाम जाँचकर अपनी प्रतिक्रिया दें।",
      "विभागाने निराकरण नोंदवले आहे. निकाल तपासून प्रतिक्रिया द्या.",
    ),
    RESOLVED: c(
      "Review the department’s resolution and any completion evidence below.",
      "नीचे विभाग का समाधान और उपलब्ध प्रमाण देखें।",
      "खाली विभागाचे निराकरण आणि उपलब्ध पुरावे पाहा.",
    ),
    CLOSED: c(
      "This grievance is closed. Your case details remain available here.",
      "यह शिकायत बंद है। विवरण यहाँ उपलब्ध हैं।",
      "ही तक्रार बंद आहे. तपशील येथे उपलब्ध आहेत.",
    ),
    DISPUTED: c(
      "A dispute has been recorded. Check here for the department’s next update.",
      "आपत्ति दर्ज है। विभाग का अगला अपडेट यहाँ देखें।",
      "आक्षेप नोंदवला आहे. विभागाचे पुढील अद्यतन येथे पाहा.",
    ),
  };
  const workStage: Record<string, [string, string]> = {
    work: [
      c("With the department", "विभाग के पास", "विभागाकडे"),
      c(
        "The assigned department is working on your grievance.",
        "संबंधित विभाग आपकी शिकायत पर काम कर रहा है।",
        "संबंधित विभाग आपल्या तक्रारीवर काम करत आहे.",
      ),
    ],
    verification: [
      c(
        "Department work submitted",
        "विभाग ने काम जमा किया",
        "विभागाने काम सादर केले",
      ),
      c(
        "The department’s submission is being checked.",
        "विभाग की रिपोर्ट की जाँच हो रही है।",
        "विभागाच्या अहवालाची पडताळणी होत आहे.",
      ),
    ],
    addressal_approval: [
      c(
        "Awaiting officer approval",
        "अधिकारी की मंज़ूरी की प्रतीक्षा",
        "अधिकाऱ्याच्या मंजुरीची प्रतीक्षा",
      ),
      c(
        "An Addressal Officer will review the department’s work before asking you to confirm the outcome.",
        "समाधान की पुष्टि माँगने से पहले निवारण अधिकारी विभाग के काम की समीक्षा करेंगे।",
        "निकालाची पुष्टी मागण्यापूर्वी निवारण अधिकारी विभागाच्या कामाचा आढावा घेतील.",
      ),
    ],
  };
  const currentWorkStage = workStage[result?.current_stage ?? ""];
  return (
    <main className="wrap workspace tracking-workspace">
      <header className="tracking-intro">
        <div>
          <p className="eyebrow">
            {c(
              "EVERY STEP, IN ONE PLACE",
              "हर कदम, एक जगह",
              "प्रत्येक टप्पा, एकाच ठिकाणी",
            )}
          </p>
          <h1>{t("track")}</h1>
          <p>
            {c(
              "Follow your report from submission to resolution. Enter your grievance ID to see the latest available update.",
              "दर्ज होने से समाधान तक अपनी शिकायत देखें। नवीनतम अपडेट के लिए शिकायत क्रमांक दर्ज करें।",
              "नोंदणीपासून निराकरणापर्यंत आपल्या तक्रारीचा मागोवा घ्या. ताज्या अद्यतनासाठी तक्रार क्रमांक द्या.",
            )}
          </p>
        </div>
      </header>
      <section
        className="panel tracking-search"
        aria-label={c(
          "Find your grievance",
          "अपनी शिकायत खोजें",
          "आपली तक्रार शोधा",
        )}
      >
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            void load();
          }}
          className="tracking-form"
          aria-busy={task.busy}
        >
          <div className="tracking-row">
            <label>
              Grievance ID
              <input
                id="track-grievance-id"
                autoComplete="off"
                autoCapitalize="characters"
                spellCheck={false}
                required
                placeholder="GRV-2026-000123"
                value={id}
                onChange={(e) => {
                  const next = e.target.value;
                  const saved = receipts.find(
                    (r) => r.grievance_id === next.trim().toUpperCase(),
                  );
                  setId(next);
                  // A saved token belongs to one case; never carry it to another.
                  if (saved) setReceipt(saved.receipt_token || "");
                  else if (receipts.some((r) => r.receipt_token === receipt))
                    setReceipt("");
                }}
              />
            </label>
            <button
              className={`button ${result ? "secondary" : "primary"}`}
              disabled={task.busy}
            >
              <Search size={18} />
              {t("lookup")}
            </button>
          </div>
          <div className="token-box">
            <span className="token-icon" aria-hidden="true">
              <KeyRound size={18} />
            </span>
            <div className="token-body">
              <div className="token-heading">
                <label htmlFor="track-receipt">{t("receipt")}</label>
                <span className="token-tag">
                  {c("Optional", "वैकल्पिक", "ऐच्छिक")}
                </span>
                {result &&
                  loadedReceipt &&
                  loadedReceipt === receipt.trim() && (
                    <span className="token-tag token-verified" role="status">
                      <ShieldCheck size={13} />
                      {c("Verified", "सत्यापित", "पडताळले")}
                    </span>
                  )}
              </div>
              <p id="track-receipt-hint">
                {c(
                  "Add it to see protected details, read officer messages and give feedback.",
                  "सुरक्षित विवरण, अधिकारी के संदेश और प्रतिक्रिया के लिए इसे भरें।",
                  "सुरक्षित तपशील, अधिकाऱ्यांचे संदेश आणि प्रतिसादासाठी हे भरा.",
                )}
              </p>
              <div className="token-input">
                <input
                  id="track-receipt"
                  aria-describedby="track-receipt-hint"
                  type={showReceipt ? "text" : "password"}
                  autoComplete="off"
                  spellCheck={false}
                  value={receipt}
                  onChange={(e) => setReceipt(e.target.value)}
                  placeholder={c(
                    "Paste your receipt token",
                    "अपना रसीद टोकन पेस्ट करें",
                    "आपले पावती टोकन पेस्ट करा",
                  )}
                />
                <button
                  type="button"
                  aria-pressed={showReceipt}
                  aria-label={
                    showReceipt
                      ? c("Hide token", "टोकन छिपाएँ", "टोकन लपवा")
                      : c("Show token", "टोकन दिखाएँ", "टोकन दाखवा")
                  }
                  onClick={() => setShowReceipt((shown) => !shown)}
                >
                  {showReceipt ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </div>
          </div>
        </form>
        <p className="tracking-security">
          <ShieldCheck size={16} />
          {c(
            "Your ID shows public progress. Sign in or use your private receipt to access protected details and respond to a resolution.",
            "क्रमांक से सार्वजनिक स्थिति दिखती है। सुरक्षित विवरण और प्रतिक्रिया के लिए साइन इन करें या निजी रसीद दें।",
            "क्रमांकाने सार्वजनिक प्रगती दिसते. सुरक्षित तपशील व प्रतिसादासाठी प्रवेश करा किंवा खाजगी पावती वापरा.",
          )}
        </p>
      </section>
      {task.error && <Notice>{task.error}</Notice>}
      {task.busy && !result && <Skeleton />}
      {task.busy && result && (
        <p role="status" className="tracking-refresh-status">
          {c(
            "Refreshing the latest update…",
            "नवीनतम स्थिति लाई जा रही है…",
            "ताजी स्थिती आणत आहे…",
          )}
        </p>
      )}
      {!result && !task.busy && !task.error && (
        <section className="tracking-empty">
          <MapPin size={30} />
          <h2>
            {c(
              "Stay connected to your report",
              "अपनी शिकायत से जुड़े रहें",
              "आपल्या तक्रारीशी जोडलेले राहा",
            )}
          </h2>
          <p>
            {c(
              "You will find your grievance ID on the submission receipt. Any receipts saved during this browser session are listed below.",
              "शिकायत क्रमांक जमा करने की रसीद पर है। इस ब्राउज़र सत्र की सहेजी रसीदें नीचे हैं।",
              "तक्रार क्रमांक नोंदणीच्या पावतीवर मिळेल. या ब्राउझर सत्रातील जतन केलेल्या पावत्या खाली आहेत.",
            )}
          </p>
          <Link className="button secondary" to="/report">
            {c("Report a new issue", "नई शिकायत करें", "नवीन तक्रार नोंदवा")}
            <ArrowRight size={17} />
          </Link>
        </section>
      )}
      {result &&
        !["RESOLVED", "CLOSED"].includes(result.status) &&
        !!result.field_errors?.length && (
          <PolicyFields
            key={`${result.grievance_id}:${result.policy_version}:${JSON.stringify(result.policy_answers)}`}
            policy={result}
            busy={task.busy}
            save={(answers) =>
              task.run(async () => {
                setResult(
                  await api.casePolicyAnswers(
                    result.grievance_id,
                    answers,
                    receipt,
                  ),
                );
              })
            }
          />
        )}
      {result && (
        <section className="panel status-panel" aria-busy={task.busy}>
          <div className="section-heading">
            <div>
              <div className="tracking-case-id">
                <span>{result.grievance_id}</span>
                <button
                  type="button"
                  aria-label={c(
                    "Copy grievance ID",
                    "शिकायत क्रमांक कॉपी करें",
                    "तक्रार क्रमांक कॉपी करा",
                  )}
                  onClick={() =>
                    void action.run(async () => {
                      await navigator.clipboard.writeText(result.grievance_id);
                      setCopied(true);
                      setMessage(
                        c(
                          "Grievance ID copied.",
                          "शिकायत क्रमांक कॉपी किया गया।",
                          "तक्रार क्रमांक कॉपी केला.",
                        ),
                      );
                    })
                  }
                >
                  {copied ? (
                    <Check size={16} aria-hidden="true" />
                  ) : (
                    <Copy size={16} aria-hidden="true" />
                  )}
                </button>
              </div>
              <h2
                className={`current-status status-${result.status.toLowerCase()}`}
              >
                <span aria-hidden="true" />
                {result.status === "RESOLVED_PENDING_ACK"
                  ? c(
                      "Awaiting your confirmation",
                      "आपकी पुष्टि की प्रतीक्षा",
                      "आपल्या पुष्टीची प्रतीक्षा",
                    )
                  : currentWorkStage?.[0] || readable(result.status)}
              </h2>
            </div>
            <button
              className="button secondary"
              onClick={() => void load(result.grievance_id, loadedReceipt)}
              disabled={task.busy}
            >
              <RefreshCw size={17} />
              {c("Refresh", "रीफ़्रेश करें", "रिफ्रेश करा")}
            </button>
          </div>
          <p className="status-next-step">
            {currentWorkStage?.[1] ||
              statusText[result.status] ||
              c(
                "See the latest status and available department updates below.",
                "नवीनतम स्थिति और विभागीय अपडेट नीचे देखें।",
                "ताजी स्थिती आणि विभागाची अद्यतने खाली पाहा.",
              )}
          </p>
          <p className="status-summary">
            {result.scrubbed_summary ||
              result.category_label ||
              "Public status view. Sign in to the linked account or enter the receipt for protected information."}
          </p>
          <dl className="details-grid">
            <div>
              <dt>Department</dt>
              <dd>
                {result.responsible_department_id
                  ? departmentNames[result.responsible_department_id] ||
                    c("Assigned department", "संबंधित विभाग", "संबंधित विभाग")
                  : c(
                      "Pending assignment",
                      "विभाग नियुक्त होना बाकी है",
                      "विभाग नेमणे बाकी आहे",
                    )}
              </dd>
            </div>
            {typeof result.incident_code === "string" && (
              <div>
                <dt>Linked incident</dt>
                <dd>{result.incident_code}</dd>
              </div>
            )}
            <div>
              <dt>Last updated</dt>
              <dd>
                {result.last_update_at
                  ? new Date(String(result.last_update_at)).toLocaleString()
                  : result.submitted_at
                    ? new Date(String(result.submitted_at)).toLocaleString()
                    : "Not available"}
              </dd>
            </div>
          </dl>
          {result?.escalation && (
            <section
              className="escalation-summary"
              aria-label="Escalation ownership"
            >
              <h3>
                Responsible now:{" "}
                {result.escalation.intervention_required
                  ? "Addressal Officer"
                  : (
                      {
                        DUTY: "Duty Officer",
                        SUPERVISOR: "Supervisor",
                        SENIOR: "Senior Officer",
                      } as Record<string, string>
                    )[result.escalation.level] || "Duty Officer"}
              </h3>
              <p>
                Service deadline:{" "}
                {new Date(result.escalation.service_due_at).toLocaleString()}
              </p>
              <p>
                Officer’s response due:{" "}
                {new Date(result.escalation.level_due_at).toLocaleString()}
              </p>
              {["RESOLVED", "CLOSED", "RESOLVED_PENDING_ACK"].includes(
                result.status,
              ) && (
                <p>
                  Further deadline reminders are paused while this report is
                  completed or awaiting your response.
                </p>
              )}
              {result.escalation.intervention_required && (
                <p role="status">
                  The Senior Officer’s deadline has passed. The Addressal
                  Officer needs to review this now.
                </p>
              )}
              <ol>
                {result.escalation.history.map((event) => (
                  <li key={event.event_id}>
                    {new Date(event.occurred_at).toLocaleString()} ·{" "}
                    {(
                      {
                        DUTY_ASSIGNED: "Duty Officer assigned",
                        ADVANCED: "Moved to the next responsible officer",
                        POLICY_UPDATED: "Guidelines updated",
                        INTERVENTION_REQUIRED:
                          "Addressal Officer intervention required",
                        RECONCILED: "Earlier deadline recorded",
                      } as Record<string, string>
                    )[event.kind] || "Update recorded"}{" "}
                    ·{" "}
                    {event.kind === "INTERVENTION_REQUIRED"
                      ? "Addressal Officer"
                      : (
                          {
                            DUTY: "Duty Officer",
                            SUPERVISOR: "Supervisor",
                            SENIOR: "Senior Officer",
                          } as Record<string, string>
                        )[event.to_level] || event.to_level}
                  </li>
                ))}
              </ol>
              <p>
                {result.escalation.notifications.length} updates are available
                in your private complaint inbox.
              </p>
            </section>
          )}
          {result.stages?.length ? (
            <GrievanceTimeline stages={result.stages} lang={lang} />
          ) : (
            <div className="notice">
              <ShieldCheck />
              Detailed stages are not available in this view.
            </div>
          )}
          {Boolean(result.resolution_text) &&
            !result.official_notices?.length && (
              <div className="notice">{String(result.resolution_text)}</div>
            )}
          {result.status === "RESOLVED_PENDING_ACK" &&
            result.official_notices?.map((notice) => (
              <section
                className="notice official-notice"
                key={notice.notice_id}
              >
                <h3>{notice.title}</h3>
                <p>{notice.summary_en}</p>
                <ul>
                  {notice.citizen_next_steps.map((step) => (
                    <li key={step}>{step}</li>
                  ))}
                </ul>
                {notice.source_url ? <a
                  href={notice.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {local(
                    lang,
                    "Open official source",
                    "आधिकारिक स्रोत खोलें",
                    "अधिकृत स्रोत उघडा",
                  )}
                </a> : <small>{local(lang, "Department notice", "विभागीय सूचना", "विभागीय सूचना")} · {notice.notice_id}</small>}
              </section>
            ))}
          {before.length > 0 && (
            <section>
              <h3>Citizen photos</h3>
              <div className="proof-grid">
                {before.map((photo) => (
                  <figure key={photo.id}>
                    <ProofPhoto
                      path={photo.preview_url}
                      receipt={loadedReceipt}
                      label="Citizen-submitted photo"
                    />
                  </figure>
                ))}
              </div>
            </section>
          )}
          {(loadedReceipt || api.token) && (
            <Clarifications
              key={result.grievance_id + loadedReceipt}
              id={result.grievance_id}
              receipt={loadedReceipt}
            />
          )}
          {proof.length > 0 && (
            <>
              <h3>Completion evidence</h3>
              <div className="proof-grid">
                {proof.map((p) => (
                  <figure key={p.id}>
                    <ProofPhoto
                      path={p.preview_url}
                      receipt={loadedReceipt}
                      label="Department completion evidence"
                    />
                    <figcaption>
                      {p.caption || "Department-submitted completion photo"}
                    </figcaption>
                  </figure>
                ))}
              </div>
            </>
          )}
          {["RESOLVED_PENDING_ACK", "RESOLVED", "CLOSED", "DISPUTED"].includes(
            result.status,
          ) && (
            <div className="feedback">
              <h3>Is the issue resolved?</h3>
              <p>
                Confirm the fix or explain what still needs attention. Account
                ownership or a valid receipt is required.
              </p>
              <label>
                Response details
                <textarea
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  rows={3}
                  maxLength={2000}
                />
              </label>
              <div className="actions">
                <button
                  className="button primary"
                  disabled={
                    task.busy || action.busy || (!loadedReceipt && !api.token)
                  }
                  onClick={() => void feedback("CONFIRM")}
                >
                  Confirm resolution
                </button>
                <button
                  className="button secondary"
                  disabled={
                    action.busy ||
                    task.busy ||
                    !note.trim() ||
                    (!loadedReceipt && !api.token)
                  }
                  onClick={() => void feedback("DISPUTE")}
                >
                  Dispute resolution
                </button>
              </div>
            </div>
          )}
          {action.error && <Notice>{action.error}</Notice>}
          {message && (
            <p role="status" className="notice">
              {message}
            </p>
          )}
        </section>
      )}
      {receipts.length > 0 && (
        <section className="section">
          <h2>Receipts saved in this browser session</h2>
          {receipts.map((r) => (
            <button
              className="case-row full-width"
              disabled={task.busy}
              key={r.grievance_id}
              onClick={() => {
                setId(r.grievance_id);
                setReceipt(r.receipt_token || "");
                void load(r.grievance_id, r.receipt_token || "");
              }}
            >
              <FileText size={18} aria-hidden="true" />
              <strong>{r.grievance_id}</strong>
              <span className="badge">{readable(r.status)}</span>
            </button>
          ))}
        </section>
      )}
      <Link className="text-button" to="/signin">
        {c(
          "Sign in to view your account-linked cases",
          "अपने खाते की शिकायतें देखने के लिए साइन इन करें",
          "आपल्या खात्याच्या तक्रारी पाहण्यासाठी प्रवेश करा",
        )}
      </Link>
    </main>
  );
}
