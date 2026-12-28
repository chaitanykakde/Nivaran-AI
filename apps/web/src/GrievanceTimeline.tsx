import {
  Check,
  FileText,
  UserCheck,
  Bot,
  ClipboardCheck,
  Wrench,
  MessageSquare,
  CheckCircle2,
  RotateCcw,
  CalendarClock,
} from "lucide-react";
import { CaseStage } from "./api";
import { Lang, local } from "./i18n";
import { readable } from "./shared";
export default function GrievanceTimeline({
  stages,
  lang,
}: {
  stages: CaseStage[];
  lang: Lang;
}) {
  const c = (en: string, hi: string, mr: string) => local(lang, en, hi, mr);
  const labels: Record<string, string> = {
    submitted: c("Submitted", "शिकायत दर्ज", "तक्रार नोंदवली"),
    assigned: c("Department assigned", "विभाग नियुक्त", "विभाग नियुक्त"),
    ai_review: c("AI review", "AI समीक्षा", "AI परीक्षण"),
    officer_review: c("Officer review", "अधिकारी समीक्षा", "अधिकारी परीक्षण"),
    inspection: c("Site inspection", "स्थल निरीक्षण", "स्थळ पाहणी"),
    work: c("Resolution work", "समाधान का कार्य", "निराकरणाचे काम"),
    verification: c("Completion verification", "कार्य की पुष्टि", "कामाची पडताळणी"),
    addressal_approval: c("Addressal approval", "अधिकारी की मंज़ूरी", "अधिकाऱ्याची मंजुरी"),
    confirmation: c("Citizen confirmation", "नागरिक की पुष्टि", "नागरिकाची पुष्टी"),
    closed: c("Closed", "शिकायत बंद", "तक्रार बंद"),
    reopened: c("Reopened", "पुनः खोली गई", "पुन्हा उघडली"),
  };
  const icons: Record<string, typeof FileText> = {
    submitted: FileText,
    assigned: UserCheck,
    ai_review: Bot,
    officer_review: ClipboardCheck,
    inspection: ClipboardCheck,
    work: Wrench,
    confirmation: MessageSquare,
    closed: CheckCircle2,
    reopened: RotateCcw,
  };
  const descriptions: Record<string, string> = {
    submitted: c(
      "Your grievance enters the system.",
      "आपकी शिकायत प्रणाली में दर्ज होती है।",
      "आपली तक्रार प्रणालीत नोंदवली जाते.",
    ),
    assigned: c(
      "The responsible department is identified.",
      "जिम्मेदार विभाग तय होता है।",
      "जबाबदार विभाग ठरतो.",
    ),
    ai_review: c(
      "The agent reviews the issue and next action.",
      "एजेंट समस्या और अगली कार्रवाई की समीक्षा करता है।",
      "एजंट समस्या आणि पुढील कृती तपासतो.",
    ),
    officer_review: c(
      "An officer reviews the issue and next action.",
      "अधिकारी समस्या और अगली कार्रवाई की समीक्षा करता है।",
      "अधिकारी समस्या आणि पुढील कृती तपासतो.",
    ),
    inspection: c(
      "A site visit is checked when required.",
      "ज़रूरत के अनुसार स्थल की जाँच होती है।",
      "आवश्यकतेनुसार स्थळाची पाहणी होते.",
    ),
    work: c(
      "The department carries out the assigned action.",
      "विभाग निर्धारित कार्रवाई करता है।",
      "विभाग नेमलेली कृती करतो.",
    ),
    confirmation: c(
      "Review the resolution and share your response.",
      "समाधान जाँचें और अपनी प्रतिक्रिया दें।",
      "निराकरण तपासा आणि आपला प्रतिसाद द्या.",
    ),
    closed: c(
      "The grievance is recorded as closed.",
      "शिकायत बंद के रूप में दर्ज होती है।",
      "तक्रार बंद म्हणून नोंदवली जाते.",
    ),
    reopened: c(
      "The reported outcome is being reviewed again.",
      "बताए गए परिणाम की फिर समीक्षा होती है।",
      "नोंदवलेल्या निकालाचे पुन्हा परीक्षण होते.",
    ),
  };
  const completed = stages.filter((s) => s.state === "done").length;
  const format = (value: string) => {
    const date = new Date(value);
    return Number.isNaN(date.getTime())
      ? c("Time not available", "समय उपलब्ध नहीं", "वेळ उपलब्ध नाही")
      : date.toLocaleString({ en: "en-IN", hi: "hi-IN", mr: "mr-IN" }[lang], {
          day: "numeric",
          month: "short",
          year: "numeric",
          hour: "numeric",
          minute: "2-digit",
        });
  };
  return (
    <section className="tracking-journey" aria-labelledby="journey-title">
      <div className="section-heading">
        <div>
          <p className="eyebrow">
            {c(
              "FROM REPORT TO RESOLUTION",
              "शिकायत से समाधान तक",
              "तक्रारीपासून निराकरणापर्यंत",
            )}
          </p>
          <h3 id="journey-title">
            {c("Grievance journey", "शिकायत की प्रगति", "तक्रारीचा प्रवास")}
          </h3>
        </div>
        <span className="badge">
          {completed} / {stages.length}{" "}
          {c("steps complete", "कदम पूरे", "टप्पे पूर्ण")}
        </span>
      </div>
      <progress
        className="journey-progress"
        max={stages.length}
        value={completed}
        aria-label={c(
          "Completed grievance stages",
          "पूरे हुए शिकायत चरण",
          "पूर्ण झालेले तक्रारीचे टप्पे",
        )}
      />
      <p className="journey-caption">
        {c(
          "Every recorded step is shown below. Pending steps have not started yet.",
          "हर दर्ज चरण नीचे है। लंबित चरण अभी शुरू नहीं हुए हैं।",
          "नोंदवलेला प्रत्येक टप्पा खाली आहे. प्रलंबित टप्पे अद्याप सुरू झालेले नाहीत.",
        )}
      </p>
      <ol
        className="timeline case-timeline"
        aria-label={c(
          "Grievance progress",
          "शिकायत की प्रगति",
          "तक्रारीची प्रगती",
        )}
      >
        {stages.map((s, index) => {
          const done = s.state === "done",
            current = s.state === "current";
          const Icon = done ? Check : icons[s.key] || FileText;
          return (
            <li
              key={`${s.key}-${index}`}
              className={`case-stage state-${s.state}`}
              aria-current={current ? "step" : undefined}
            >
              <div className="stage-marker" aria-hidden="true">
                <span className="stage-circle">
                  <Icon size={16} />
                </span>
              </div>
              <div className="stage-content">
                <div className="stage-title">
                  <h3>{labels[s.key] || readable(s.key)}</h3>
                  <span className={`stage-state ${s.state}`}>
                    {done
                      ? c("Completed", "पूरा हुआ", "पूर्ण")
                      : current
                        ? c("In progress", "कार्य जारी", "काम सुरू")
                        : c("Pending", "लंबित", "प्रलंबित")}
                  </span>
                </div>
                <p>
                  {descriptions[s.key] ||
                    c(
                      "Update provided by the service.",
                      "सेवा द्वारा दिया गया अपडेट।",
                      "सेवेने दिलेले अद्यतन.",
                    )}
                </p>
                <div className="stage-metadata">
                  {s.at ? (
                    <time dateTime={s.at}>
                      {current ? c("Since", "से", "पासून") + ": " : ""}
                      {format(s.at)}
                    </time>
                  ) : (
                    <span>
                      {done
                        ? c(
                            "Completion time not recorded",
                            "पूर्ण होने का समय दर्ज नहीं",
                            "पूर्ण झाल्याची वेळ नोंदवलेली नाही",
                          )
                        : current
                          ? c(
                              "Waiting for the next update",
                              "अगले अपडेट की प्रतीक्षा",
                              "पुढील अद्यतनाची प्रतीक्षा",
                            )
                          : c("Not started", "अभी शुरू नहीं", "अद्याप सुरू नाही")}
                    </span>
                  )}
                  {s.detail && (
                    <span className="stage-detail">{readable(s.detail)}</span>
                  )}
                </div>
                {current && s.due_at && (
                  <p className="stage-due">
                    <CalendarClock size={14} />
                    {c("Due by", "समय सीमा", "मुदत")}:{" "}
                    <time dateTime={s.due_at}>{format(s.due_at)}</time>
                  </p>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
