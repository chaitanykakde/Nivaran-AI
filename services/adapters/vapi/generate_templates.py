"""Generate placeholder-only Vapi configuration from the actual adapter schemas. No network."""
import json
from pathlib import Path

from vapi_adapter.bridge import TOOLS

HERE = Path(__file__).resolve().parent
DESCRIPTIONS = {
    "nivaran_start": "Open one anonymous civic grievance draft for this call. Never pass contact details or a draft ID.",
    "nivaran_reply": "Answer intake questions for the current call's draft. Does not submit a grievance.",
    "nivaran_edit": "Correct only caller-specified draft fields. Invalidates any previous confirmation.",
    "nivaran_review": "Get the ready draft to read aloud warmly, then ask the caller to confirm with Yes, Haan (हाँ), or Ho (हो). Does not submit.",
    "nivaran_confirm": "Submit only after a separate review and a fresh caller confirmation (Yes / हाँ / हो or full phrase) verified from the final transcript. No Boolean or tokens accepted.",
}
SERVER = {"url": "https://YOUR_ADAPTER_HOST/webhooks/vapi", "credentialId": "YOUR_CUSTOM_CREDENTIAL_ID",
          "timeoutSeconds": 45, "backoffPlan": {"type": "exponential", "maxRetries": 2,
          "baseDelaySeconds": 1, "excludedStatusCodes": [400, 401, 403, 404, 413, 415]}}


def inline(schema, defs):
    if isinstance(schema, list):
        return [inline(item, defs) for item in schema]
    if not isinstance(schema, dict):
        return schema
    if "$ref" in schema:
        return inline(defs[schema["$ref"].split("/")[-1]], defs)
    if "anyOf" in schema:
        # Vapi's Function editor requires primitive property types. Optional values
        # are omitted by the model, not sent as JSON null. Backend accepts omission.
        variants = [item for item in schema["anyOf"] if item.get("type") != "null"]
        if len(variants) != 1:
            raise ValueError("Unsupported Vapi property union")
        return inline(variants[0], defs)
    # Dashboard's publish validator accepts a smaller dialect than JSON Schema.
    # Enforce lengths/defaults/extra-field rejection on the server, not in the tool editor.
    allowed = {"type", "properties", "required", "description", "enum", "items", "additionalProperties"}
    return {key: ({name: inline(prop, defs) for name, prop in value.items()}
                  if key == "properties" else inline(value, defs))
            for key, value in schema.items() if key in allowed}


def templates():
    tools = []
    for name, model in TOOLS.items():
        schema = model.model_json_schema()
        schema.setdefault("required", [])
        tools.append({"type": "function", "async": False,
                      "function": {"name": name, "description": DESCRIPTIONS[name],
                                   "parameters": inline(schema, schema.get("$defs", {}))},
                      "server": SERVER})
    assistant = {
        "name": "Nivaran AI inbound intake",
        "firstMessage": "Namaste! I’m Nivaran’s AI helper for Nanded. How can I help you today? You can speak in English, Hindi, or Marathi.",
        "server": SERVER, "serverMessages": ["tool-calls", "transcript", "status-update"],
        "artifactPlan": {"recordingEnabled": False, "videoRecordingEnabled": False,
                         "loggingEnabled": False, "pcapEnabled": False, "transcriptPlan": {"enabled": False}},
        "model": {"messages": [{"role": "system", "content": (HERE / "SYSTEM_PROMPT.md").read_text()}],
                  "toolIds": [f"YOUR_{name.upper()}_TOOL_ID" for name in TOOLS]},
    }
    return tools, assistant


if __name__ == "__main__":
    for name, value in zip(("tools.example.json", "assistant.patch.example.json"), templates()):
        (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
