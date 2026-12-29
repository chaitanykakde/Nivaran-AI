import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { Lang, local } from "./i18n";

export default function HowToGuide({
  open,
  lang,
  onClose,
}: {
  open: boolean;
  lang: Lang;
  onClose: () => void;
}) {
  const [step, setStep] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);

  const steps = [
    {
      image: "/guide/step-1.png",
      title: local(
        lang,
        "1. Describe the issue & location",
        "1. समस्या और स्थान बताएँ",
        "1. समस्या आणि ठिकाण सांगा",
      ),
      body: local(
        lang,
        "Type or speak what happened and where it is in your neighbourhood.",
        "लिखकर या बोलकर बताएँ कि आपके क्षेत्र में क्या समस्या है और कहाँ है।",
        "तुमच्या परिसरात कोणती समस्या आहे आणि ती कुठे आहे ते लिहून किंवा बोलून सांगा.",
      ),
    },
    {
      image: "/guide/step-2.png",
      title: local(
        lang,
        "2. Review your draft & add details",
        "2. मसौदा जाँचें और विवरण जोड़ें",
        "2. मसुदा तपासा आणि तपशील जोडा",
      ),
      body: local(
        lang,
        "Check the summary, pin the spot, or attach photos. Nothing is filed yet.",
        "सारांश जाँचें, स्थान चुनें या फ़ोटो जोड़ें। अभी शिकायत दर्ज नहीं हुई है।",
        "सारांश तपासा, ठिकाण निश्चित करा किंवा फोटो जोडा. अद्याप तक्रार नोंदवली गेली नाही.",
      ),
    },
    {
      image: "/guide/step-3.png",
      title: local(
        lang,
        "3. Confirm to file & save your receipt",
        "3. पुष्टि करें और रसीद सहेजें",
        "3. पुष्टी करा आणि पावती जतन करा",
      ),
      body: local(
        lang,
        "Tap Confirm & submit to receive your #GRV tracking number.",
        "पुष्टि करके दर्ज करें और अपना #GRV ट्रैकिंग नंबर प्राप्त करें।",
        "पुष्टी करून नोंदवा आणि तुमचा #GRV ट्रॅकिंग क्रमांक मिळवा.",
      ),
    },
  ];

  useEffect(() => {
    const el = dialog.current;
    if (!el) return;
    if (open) {
      setStep(0);
      if (!el.open) el.showModal();
    } else if (el.open) {
      el.close();
    }
  }, [open]);

  if (!open) return null;

  const current = steps[step];
  const isLast = step === steps.length - 1;

  return (
    <dialog
      ref={dialog}
      className="modal guide-modal"
      aria-labelledby="guide-modal-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === dialog.current) onClose();
      }}
    >
      <div className="guide-header">
        <div>
          <p className="guide-eyebrow">
            {local(
              lang,
              `Step ${step + 1} of ${steps.length}`,
              `चरण ${step + 1} / ${steps.length}`,
              `पायरी ${step + 1} / ${steps.length}`,
            )}
          </p>
          <h2 id="guide-modal-title">{current.title}</h2>
        </div>
        <button
          type="button"
          className="guide-close"
          onClick={onClose}
          aria-label={local(lang, "Close guide", "गाइड बंद करें", "मार्गदर्शक बंद करा")}
        >
          <X size={18} />
        </button>
      </div>

      <figure className="guide-figure">
        <img src={current.image} alt={current.title} />
      </figure>

      <p className="guide-body">{current.body}</p>

      <div className="guide-footer">
        <div className="guide-dots" aria-hidden="true">
          {steps.map((_, idx) => (
            <button
              key={idx}
              type="button"
              className={idx === step ? "active" : ""}
              onClick={() => setStep(idx)}
              tabIndex={-1}
            />
          ))}
        </div>
        <div className="guide-actions">
          {step > 0 && (
            <button
              type="button"
              className="button secondary"
              onClick={() => setStep((s) => s - 1)}
            >
              <ChevronLeft size={16} />
              {local(lang, "Back", "पीछे", "मागे")}
            </button>
          )}
          <button
            type="button"
            className="button primary"
            onClick={() => (isLast ? onClose() : setStep((s) => s + 1))}
          >
            {isLast
              ? local(lang, "Got it", "समझ गया", "समजले")
              : local(lang, "Next", "आगे", "पुढे")}
            {!isLast && <ChevronRight size={16} />}
          </button>
        </div>
      </div>
    </dialog>
  );
}
