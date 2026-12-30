/// <reference types="vite/client" />
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import {
  ArrowUpRight,
  FileText,
  History,
  LogIn,
  LogOut,
  PanelLeft,
  Plus,
  Search,
  ShieldCheck,
  X,
} from "lucide-react";
import { Account, api, CaseStatus } from "./api";
import { Lang, local, translator } from "./i18n";
import { readable, readStore, saveStore } from "./shared";

type HistoryItem = Pick<
  CaseStatus,
  "grievance_id" | "status"
> & Partial<Pick<CaseStatus, "category_label">>;
const logsUrl =
  import.meta.env.VITE_PUBLIC_LOGS_URL ||
  (/^(localhost|127\.0\.0\.1)$/.test(window.location.hostname)
    ? "http://127.0.0.1:5174/public/ai-logs"
    : "https://d397u3xd8kh7nq.cloudfront.net/public/ai-logs");

export default function CitizenSidebar({
  account,
  lang,
  filed,
  guestHistory,
  onNew,
  onLogout,
}: {
  account: Account | null;
  lang: Lang;
  filed: number;
  guestHistory: HistoryItem[];
  onNew: () => boolean;
  onLogout: () => void;
}) {
  const t = translator(lang);
  const route = useLocation();
  const activeCase =
    route.pathname === "/track"
      ? new URLSearchParams(route.search).get("id")
      : null;
  const c = (en: string, hi: string, mr: string) => local(lang, en, hi, mr);
  const [expanded, setExpanded] = useState(() =>
    readStore("nivaran-workspace-expanded", true),
  );
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [loading, setLoading] = useState(!!account);
  const [failed, setFailed] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const drawerButton = useRef<HTMLButtonElement>(null);
  const token = account?.token;

  useEffect(() => {
    if (!token) return;
    let active = true;
    setLoading(true);
    setFailed(false);
    void api
      .cases(6)
      .then(({ grievances }) => {
        if (active) setHistory(grievances);
      })
      .catch(() => {
        if (active) setFailed(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token, filed]);

  useEffect(() => {
    if (!drawerOpen) return;
    const element = dialog.current;
    element?.showModal();
    return () => {
      element?.close();
      drawerButton.current?.focus();
    };
  }, [drawerOpen]);

  useEffect(() => {
    if (!drawerOpen) return;
    const desktop = window.matchMedia("(min-width: 821px)");
    function closeOnDesktop() {
      if (desktop.matches) setDrawerOpen(false);
    }
    desktop.addEventListener("change", closeOnDesktop);
    return () => desktop.removeEventListener("change", closeOnDesktop);
  }, [drawerOpen]);

  const entries = token ? history : guestHistory.slice(0, 6);
  const historyTitle = token
    ? c("Recent cases", "हाल की शिकायतें", "अलीकडील तक्रारी")
    : c("Saved receipts", "सहेजी गई रसीदें", "जतन केलेल्या पावत्या");

  function content(close: () => void) {
    return (
      <>
        <button
          type="button"
          className="intake-new-report"
          onClick={() => {
            if (onNew()) close();
          }}
        >
          <Plus size={18} />{" "}
          <span>
            {c("Start new report", "नई शिकायत शुरू करें", "नवीन तक्रार सुरू करा")}
          </span>
        </button>
        <nav
          className="intake-nav"
          aria-label={c(
            "Citizen workspace",
            "नागरिक कार्यक्षेत्र",
            "नागरिक कार्यक्षेत्र",
          )}
        >
          <NavLink to="/report" onClick={close}>
            <FileText size={17} />{" "}
            <span>
              {route.pathname === "/report"
                ? c("Current report", "वर्तमान शिकायत", "सध्याची तक्रार")
                : t("file")}
            </span>
          </NavLink>
          <NavLink to="/track" end onClick={close}>
            <Search size={17} /> <span>{t("track")}</span>
          </NavLink>
          {account && (
            <NavLink to="/cases" end onClick={close}>
              <History size={17} /> <span>{t("cases")}</span>
            </NavLink>
          )}
        </nav>
        <section className="intake-history" aria-label={historyTitle}>
          <h2>{historyTitle}</h2>
          {!token && (
            <p className="intake-sidebar-note">
              {c(
                "Saved on this browser only. Copy your receipt ID to track from another device.",
                "केवल इस ब्राउज़र में सहेजा गया। दूसरे डिवाइस से ट्रैक करने के लिए रसीद आईडी सहेजें।",
                "फक्त या ब्राउझरवर जतन केले जाते. दुसऱ्या डिव्हाइसवरून तपासण्यासाठी पावती आयडी जतन करा.",
              )}
            </p>
          )}
          {entries.length ? (
            entries.map((entry) => (
              <Link
                className="intake-history-row"
                key={entry.grievance_id}
                to={`/track?id=${encodeURIComponent(entry.grievance_id)}`}
                onClick={close}
              >
                <span>{entry.category_label || entry.grievance_id}</span>
                <small>
                  {entry.category_label
                    ? entry.grievance_id
                    : readable(entry.status)}
                </small>
              </Link>
            ))
          ) : (
            <p>
              {token && loading
                ? c(
                    "Loading cases…",
                    "शिकायतें लोड हो रही हैं…",
                    "तक्रारी लोड होत आहेत…",
                  )
                : token && failed
                  ? c(
                      "Case history is unavailable.",
                      "शिकायतों का इतिहास उपलब्ध नहीं है।",
                      "तक्रारींचा इतिहास उपलब्ध नाही.",
                    )
                  : c(
                      "Filed cases will appear here.",
                      "दर्ज शिकायतें यहाँ दिखेंगी।",
                      "नोंदवलेल्या तक्रारी येथे दिसतील.",
                    )}
            </p>
          )}
        </section>
        <div className="intake-nav intake-nav-footer">
          <div className="intake-logs-block">
            <a href={logsUrl} target="_blank" rel="noreferrer">
              <ShieldCheck size={17} />{" "}
              <span>
                {c("Public AI logs", "सार्वजनिक एआई रिकॉर्ड", "सार्वजनिक एआय नोंदी")}
              </span>
              <ArrowUpRight size={14} />
            </a>
            <small className="intake-logs-note">
              {c(
                "Anonymized AI decisions — no personal details.",
                "गुमनाम एआई निर्णय — कोई व्यक्तिगत जानकारी नहीं।",
                "निनावी एआय निर्णय — वैयक्तिक माहिती नाही.",
              )}
            </small>
          </div>
          {account ? (
            <div className="intake-account">
              <span className="intake-avatar" aria-hidden="true">
                {account.email[0]?.toUpperCase()}
              </span>
              <span className="intake-email" title={account.email}>
                {account.email}
              </span>
              <button
                type="button"
                aria-label={t("logout")}
                title={t("logout")}
                onClick={onLogout}
              >
                <LogOut size={17} />
              </button>
            </div>
          ) : (
            <Link to="/signin" onClick={close}>
              <LogIn size={17} /> <span>{t("signIn")}</span>
            </Link>
          )}
        </div>
      </>
    );
  }

  const workspaceLabel = c("Workspace", "कार्य क्षेत्र", "कार्य क्षेत्र");
  return (
    <div
      className={`intake-sidebar-slot ${expanded ? "" : "intake-sidebar-narrow"}`}
    >
      <aside
        className="intake-sidebar"
        aria-label={c(
          "Grievance workspace",
          "शिकायत कार्यक्षेत्र",
          "तक्रार कार्यक्षेत्र",
        )}
      >
        <button
          type="button"
          className="intake-sidebar-toggle"
          aria-expanded={expanded}
          aria-controls="intake-desktop-links"
          aria-label={workspaceLabel}
          onClick={() => {
            saveStore("nivaran-workspace-expanded", !expanded);
            setExpanded(!expanded);
          }}
        >
          <PanelLeft size={19} />
          <span>{workspaceLabel}</span>
        </button>
        <div
          id="intake-desktop-links"
          className="intake-sidebar-content"
          hidden={!expanded}
        >
          {content(() => {})}
        </div>
      </aside>
      <button
        ref={drawerButton}
        type="button"
        className="intake-drawer-open"
        aria-haspopup="dialog"
        aria-expanded={drawerOpen}
        onClick={() => setDrawerOpen(true)}
      >
        <PanelLeft size={19} />
        <span>{workspaceLabel}</span>
      </button>
      {drawerOpen && (
        <dialog
          ref={dialog}
          className="intake-drawer"
          aria-label={workspaceLabel}
          onCancel={(event) => {
            event.preventDefault();
            setDrawerOpen(false);
          }}
          onClick={(event) => {
            if (event.currentTarget === event.target) setDrawerOpen(false);
          }}
        >
          <div className="intake-drawer-panel">
            <header>
              <strong>{workspaceLabel}</strong>
              <button
                type="button"
                aria-label={t("cancel")}
                onClick={() => setDrawerOpen(false)}
              >
                <X size={21} />
              </button>
            </header>
            <div className="intake-sidebar-content">
              {content(() => setDrawerOpen(false))}
            </div>
          </div>
        </dialog>
      )}
    </div>
  );
}
