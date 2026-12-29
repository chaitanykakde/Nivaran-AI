import { useState } from "react";
import type {
  PolicyDraftMetadata,
  PolicyAnswer,
} from "../../../packages/contracts/types/policy";

/** Values stay in component state until the citizen explicitly saves them. */
export function PolicyFields({
  policy,
  busy,
  save,
}: {
  policy: PolicyDraftMetadata;
  busy: boolean;
  save: (answers: Record<string, PolicyAnswer | null>) => Promise<void>;
}) {
  const [answers, setAnswers] = useState<Record<string, PolicyAnswer | null>>(
    policy.policy_answers ?? {},
  );
  const fields = policy.field_definitions ?? [];
  if (!fields.length) return null;
  return (
    <form
      className="panel policy-fields"
      aria-label="Policy questions"
      onSubmit={(e) => {
        e.preventDefault();
        void save(answers);
      }}
    >
      <h3>Additional details · {policy.policy_version}</h3>
      <p>
        These details help the officer apply the current policy to your report.
      </p>
      {fields.map((field) => {
        const value = answers[field.field_id];
        const error = policy.field_errors?.find(
          (item) => item.field_id === field.field_id,
        );
        const change = (value: PolicyAnswer | null) =>
          setAnswers((previous) => ({ ...previous, [field.field_id]: value }));
        const id = `policy-${field.field_id}`;
        return (
          <label
            key={id}
            htmlFor={id}
            style={{ display: "grid", gap: 6, margin: "14px 0" }}
          >
            {field.prompt}
            {field.type === "boolean" || field.type === "enum" ? (
              <select
                id={id}
                value={value == null ? "" : String(value)}
                onChange={(e) =>
                  change(
                    !e.target.value
                      ? null
                      : field.type === "boolean"
                        ? e.target.value === "true"
                        : e.target.value,
                  )
                }
              >
                <option value="">Select an answer</option>
                {(field.type === "boolean"
                  ? ["true", "false"]
                  : field.constraint.split("|")
                ).map((option) => (
                  <option key={option} value={option}>
                    {field.type === "boolean"
                      ? option === "true"
                        ? "Yes"
                        : "No"
                      : option}
                  </option>
                ))}
              </select>
            ) : (
              <input
                id={id}
                type={field.type === "integer" ? "number" : "text"}
                step={field.type === "integer" ? 1 : undefined}
                min={
                  field.type === "integer"
                    ? field.constraint.split("..")[0]
                    : undefined
                }
                max={
                  field.type === "integer"
                    ? field.constraint.split("..")[1]
                    : undefined
                }
                value={value == null ? "" : String(value)}
                onChange={(e) =>
                  change(
                    e.target.value === ""
                      ? null
                      : field.type === "integer"
                        ? Number(e.target.value)
                        : e.target.value,
                  )
                }
              />
            )}
            {error && (
              <small role="status">
                {error.code === "missing"
                  ? "Please answer this question."
                  : "Check this answer and save again."}
              </small>
            )}
          </label>
        );
      })}
      <button className="button secondary" disabled={busy}>
        Save details
      </button>
    </form>
  );
}
