import { useEffect, useState, FormEvent } from "react";
import { ArrowRight, Landmark } from "lucide-react";
import { api, Card } from "./api";
import { Lang, local } from "./i18n";
import { Notice } from "./shared";
export type PlaceDetails = {
  taluka: string;
  address: string;
  landmark: string;
};
export function hasExactPlace(card: Card) {
  const text = [
    card.address,
    card.broad_location_locality,
    card.nearby_landmark,
  ].some(
    (value) =>
      value?.trim() &&
      value.trim().toLocaleLowerCase() !==
        card.broad_location_taluka?.trim().toLocaleLowerCase(),
  );
  return (
    text ||
    (typeof card.latitude === "number" && typeof card.longitude === "number")
  );
}
export function locationReply(place: PlaceDetails) {
  return `${[place.address.trim(), place.landmark.trim() ? `near ${place.landmark.trim()}` : ""].filter(Boolean).join(" ")}, ${place.taluka.trim()} taluka, the district`;
}

export function useTalukas() {
  const [items, setItems] = useState<string[]>([]);
  const [unavailable, setUnavailable] = useState(false);
  useEffect(() => {
    let active = true;
    api
      .request<{ talukas: (string | { taluka_name: string })[] }>(
        "/api/reference/talukas",
      )
      .then((data) => {
        if (active) {
          setItems(
            (data.talukas || [])
              .map((t) => (typeof t === "string" ? t : t.taluka_name))
              .filter(Boolean),
          );
          setUnavailable(!data.talukas?.length);
        }
      })
      .catch(() => {
        if (active) setUnavailable(true);
      });
    return () => {
      active = false;
    };
  }, []);
  return { items, unavailable };
}
export default function LocationDetails({
  card,
  lang,
  busy,
  suggestedAddress,
  onSave,
}: {
  card: Card;
  lang: Lang;
  busy: boolean;
  suggestedAddress?: string | null;
  onSave: (place: PlaceDetails, confirmSuggestion: boolean) => Promise<void>;
}) {
  const { items, unavailable } = useTalukas();
  const [place, setPlace] = useState<PlaceDetails>({
    taluka: card.broad_location_taluka || "",
    address:
      card.address ||
      (card.nearby_landmark ? "" : card.broad_location_locality) ||
      "",
    landmark: card.nearby_landmark || "",
  });
  const [error, setError] = useState("");
  const [useSuggestion, setUseSuggestion] = useState(Boolean(suggestedAddress));
  function change(key: keyof PlaceDetails, value: string) {
    if (key === "taluka" && value !== card.broad_location_taluka) {
      setUseSuggestion(false);
    }
    setPlace((p) => ({ ...p, [key]: value }));
    setError("");
  }
  const c = (en: string, hi: string, mr: string) => local(lang, en, hi, mr);
  function submit(e: FormEvent) {
    e.preventDefault();
    if (!place.taluka.trim()) {
      setError(
        c(
          "Please select or enter the taluka.",
          "कृपया तालुका चुनें या लिखें।",
          "कृपया तालुका निवडा किंवा लिहा.",
        ),
      );
      return;
    }
    if (!useSuggestion && !place.address.trim() && !place.landmark.trim()) {
      setError(
        c(
          "Add an exact address or a named nearby landmark.",
          "सटीक पता या पास की नामित पहचान बताएँ।",
          "अचूक पत्ता किंवा जवळची नामांकित खूण द्या.",
        ),
      );
      return;
    }
    void onSave(place, useSuggestion);
  }
  return (
    <section
      className="location-details"
      aria-label={c(
        "Enter incident location",
        "घटना का स्थान लिखें",
        "घटनेचे ठिकाण लिहा",
      )}
    >
      <form onSubmit={submit}>
        <div className="location-fields">
          <label>
            {c("Taluka", "तालुका", "तालुका")}
            {items.length ? (
              <select
                required
                value={place.taluka}
                onChange={(e) => change("taluka", e.target.value)}
                disabled={busy}
              >
                <option value="">
                  {c("Select taluka", "तालुका चुनें", "तालुका निवडा")}
                </option>
                {place.taluka && !items.includes(place.taluka) && (
                  <option>{place.taluka}</option>
                )}
                {items.map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            ) : (
              <input
                aria-label="Taluka"
                required
                value={place.taluka}
                disabled={busy}
                onChange={(e) => change("taluka", e.target.value)}
                placeholder="e.g. Nanded"
              />
            )}
          </label>
          <label>
            {c("Exact address / place", "सटीक पता / स्थान", "अचूक पत्ता / ठिकाण")}
            <input
              value={useSuggestion ? (suggestedAddress ?? "") : place.address}
              maxLength={useSuggestion ? undefined : 160}
              disabled={busy}
              onChange={(e) => {
                // An edited suggestion becomes the citizen's own address.
                setUseSuggestion(false);
                change("address", e.target.value.slice(0, 160));
              }}
              placeholder={c(
                "Street, area, building or shop",
                "सड़क, इलाका, भवन या दुकान",
                "रस्ता, परिसर, इमारत किंवा दुकान",
              )}
            />
          </label>
          <label className="wide-field">
            {c("Nearby landmark", "पास की पहचान", "जवळची खूण")}
            <input
              value={place.landmark}
              maxLength={160}
              disabled={busy}
              onChange={(e) => change("landmark", e.target.value)}
              placeholder={c(
                "e.g. opposite the district hospital gate",
                "जैसे जिला अस्पताल के गेट के सामने",
                "उदा. जिल्हा रुग्णालयाच्या प्रवेशद्वारासमोर",
              )}
            />
          </label>
        </div>
        {useSuggestion && (
          <div className="actions">
            <small>
              {c(
                "Check this address. You can edit it above.",
                "यह पता जाँचें। इसे ऊपर बदल सकते हैं।",
                "हा पत्ता तपासा. वर तो बदलू शकता.",
              )}{" "}
              <span translate="no">Google Maps</span>
            </small>
            <button
              type="button"
              className="text-button"
              disabled={busy}
              onClick={() => setUseSuggestion(false)}
            >
              {c("Enter a different address", "दूसरा पता लिखें", "वेगळा पत्ता लिहा")}
            </button>
          </div>
        )}
        {unavailable && (
          <p className="caption">
            {c(
              "Location directory is unavailable. You can type the taluka; the service will validate it.",
              "स्थान सूची उपलब्ध नहीं है। तालुका लिख सकते हैं।",
              "ठिकाणांची सूची उपलब्ध नाही. तालुका लिहू शकता.",
            )}
          </p>
        )}
        {error && <Notice>{error}</Notice>}
        <div className="actions">
          <button className="button primary" disabled={busy}>
            <Landmark size={18} />
            {c("Save location details", "स्थान सहेजें", "ठिकाणाचे तपशील जतन करा")}
            <ArrowRight size={17} />
          </button>
        </div>
        <p className="caption">
          {c(
            "Use GPS only when you are at the problem location.",
            "GPS तभी दें जब आप समस्या वाले स्थान पर हों।",
            "समस्येच्या ठिकाणी असाल तरच GPS वापरा.",
          )}
        </p>
      </form>
    </section>
  );
}
