# Where and how to get the missing keys

Local notes for `backend/.env`. This file is not committed. Never paste a real key into chat, an issue or a commit.

Everything in `backend/.env.example` works as it is except the values below. All of them are optional: with none set, MMSS runs fully offline with fixed-template reports.

| Variable | What it is | Where it comes from | Cost |
| --- | --- | --- | --- |
| `MMSS_SECRET_KEY` | Encrypts saved camera URLs | You generate it (command below) | free |
| `MMSS_ACCESS_TOKEN` | Password for the sign-in cookie | You generate it (command below) | free |
| `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` | Text model that words reports | A model provider (section 2) | free tier or paid |
| `VLM_API_KEY`, `VLM_MODEL`, `VLM_BASE_URL` | Image-capable model that double-checks a candidate | A model provider (section 3) | free tier or paid |
| `ALERT_WEBHOOK_URL` | Where one alert message is posted | Slack or Discord (section 4) | free |
| `PLATE_MODEL` | License plate detector | Does not exist yet. Leave empty. | n/a |

Put values in `backend/.env`. Create it once with `Copy-Item backend\.env.example backend\.env`. It is gitignored. After any change:

```powershell
docker compose up -d --force-recreate api worker
```

## 1. The two you make yourself (live mode only)

No signup. Run from `backend/`:

```powershell
# MMSS_SECRET_KEY
.\venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# MMSS_ACCESS_TOKEN
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

Paste each output after the matching `=` in `backend/.env`, then set `LIVE_ENABLED=true`.

- Keep the secret key. If it changes, camera URLs saved earlier can no longer be decrypted.
- With the token set, every route except health and auth needs the sign-in cookie. Log in with the token at `POST /api/auth/login`.

## 2. Text model key (`LLM_*`)

MMSS talks to any OpenAI-compatible endpoint. You need three values: a base URL, a key and a model name. Pick one provider.

| Provider | Get the key | `LLM_BASE_URL` | Notes |
| --- | --- | --- | --- |
| Google Gemini | https://aistudio.google.com/apikey (sign in with a Google account, "Create API key") | `https://generativelanguage.googleapis.com/v1beta/openai/` | Has a free tier at the time of writing. Check its limits and data terms. Same key also works for the image model (section 3). |
| OpenAI | https://platform.openai.com/api-keys ("Create new secret key"). Needs a billing balance. | `https://api.openai.com/v1` (already the default) | Paid, per use. |
| Groq | https://console.groq.com/keys ("Create API Key") | `https://api.groq.com/openai/v1` | Free plan, no card needed at the time of writing. Fast. Text models. |
| OpenRouter | https://openrouter.ai/keys | `https://openrouter.ai/api/v1` | One key for many providers. Some models are free, some paid. |
| Ollama (on your machine) | https://ollama.com/download, then `ollama pull <model>` | `http://localhost:11434/v1` (from Docker: `http://host.docker.internal:11434/v1`) | No key and no signup. `LLM_API_KEY` can be any text, for example `ollama`. Nothing leaves your machine. Slower on CPU. |

Steps for a hosted provider:

1. Create the key at the link above. It is shown once. Copy it straight into `backend/.env`.
2. Find the exact model name. Names change often, so list them instead of guessing. After setting the three values in your shell (or reading them from `.env`):

   ```powershell
   $base = "https://generativelanguage.googleapis.com/v1beta/openai"   # your LLM_BASE_URL without the trailing slash
   $key  = "PASTE_KEY_HERE"
   (Invoke-RestMethod "$base/models" -Headers @{ Authorization = "Bearer $key" }).data.id
   ```

   This also proves the key works. A 401 means the key or base URL is wrong. Copy one model id from the list into `LLM_MODEL`. Choose a small, fast model; the report text is only a few sentences.
3. Fill in `.env`:

   ```text
   LLM_ENABLED=true
   LLM_BASE_URL=<from the table>
   LLM_API_KEY=<your key>
   LLM_MODEL=<model id from step 2>
   ```

Requirements: the model must follow a JSON-only instruction. MMSS asks for a JSON schema first and falls back to plain JSON mode, then to the fixed template, so a model that cannot do JSON just produces template reports.

What is sent: structured event text only (event types, times, track numbers, zone names, thresholds), plus the session name, camera ID, location and zone names you typed. No video and no images. Hosted providers keep their own logs, and some free tiers may use submitted data to improve their products. Read the provider's terms before using real site names.

## 3. Image model key (`VLM_*`)

Optional second check of a candidate object. It must be a model that accepts images. It only ever receives small blurred crops of the candidate object.

- **Easiest:** reuse the same provider. With Gemini, the same key and base URL work; set `VLM_MODEL` to an image-capable model from the same `/models` list.
- **OpenAI:** the same key, with a vision-capable model from the list.
- **OpenRouter:** same key; on https://openrouter.ai/models filter by "image" input.
- **Local:** `ollama pull qwen2.5vl:7b` (a vision-language model in the Ollama library), then `VLM_BASE_URL=http://localhost:11434/v1`, any text as `VLM_API_KEY`. It needs a lot of RAM and is slow without a GPU.

```text
VLM_ENABLED=true
VLM_BASE_URL=<base url>
VLM_API_KEY=<key>
VLM_MODEL=<image-capable model id>
```

`VLM_MAX_CALLS_PER_MINUTE=6` caps usage and cost. Without a VLM, verification still runs with the second detector.

## 4. Alert webhook (`ALERT_WEBHOOK_URL`)

A webhook is just a private URL. MMSS posts exactly one message to it when an alert is created: `{"text": "...", "level": "...", "alert_id": "...", "incident_id": "..."}`. Anyone who has the URL can post to that channel, so treat it like a password.

**Slack**

1. Go to https://api.slack.com/apps, "Create New App", "From scratch". Name it and pick your workspace.
2. Open "Incoming Webhooks" and switch "Activate Incoming Webhooks" on.
3. "Add New Webhook to Workspace", choose a channel, "Allow".
4. Copy the URL (it starts with `https://hooks.slack.com/services/`).

**Discord**

1. In your server: Server Settings, Integrations, Webhooks, "New Webhook". Choose the channel.
2. "Copy Webhook URL".
3. Add `/slack` at the end of the URL. Discord then accepts Slack-style `text` messages, which is what MMSS sends. (This is how Discord documents its Slack-compatible endpoint. I have not tested it against MMSS, so test as below.)

Test the URL before using it:

```powershell
Invoke-RestMethod -Method Post -Uri "PASTE_WEBHOOK_URL" -ContentType "application/json" -Body '{"text":"MMSS webhook test"}'
```

A message should appear in the channel. Then set `ALERT_WEBHOOK_URL=` to that URL. A run uses the webhook if the URL was set when the run was started, so start a new run after changing it. Failures are recorded on the alert and never retried; the in-app alert always exists.

## 5. Check that it worked

1. Recreate the containers (command at the top).
2. `Invoke-RestMethod http://127.0.0.1:8080/api/system` should show `llm_enabled: true` and your `llm_model` (and `vlm_enabled`, `webhook_configured`). The API never returns keys or URLs.
3. For the text model, run the 10-incident check from `backend/`:

   ```powershell
   .\venv\Scripts\python.exe scripts\evaluate_llm.py
   ```

   For each step it prints whether the model text was accepted or replaced by the template, and the text. Read it for tone. Frequent template fallbacks mean the model is too weak or ignores JSON.
4. To confirm the webhook, start a run that opens a medium or high priority incident and watch the channel.

## 6. Keep keys safe

- Keys only go in `backend/.env`. It is gitignored and excluded from the Docker image. Do not put them in `.env.example`, code, tests or chat.
- If a key leaks, delete it at the provider and create a new one.
- Spend limits: set a monthly budget in the provider's console for paid keys.

## 7. Leave these as they are

- `PLATE_MODEL`: empty. No plate model exists. The fallback blurs the lower band of vehicle boxes. A real one needs the model track (dataset audit, then training).
- `LLM_PROVIDER`: ignored by the code. Safe to delete from `.env.example`.
- Everything else (ports, limits, thresholds, redaction settings): defaults are fine.

## 8. Docker note

Inside the containers `localhost` means the container itself. For Ollama running on your machine use `http://host.docker.internal:11434/v1`.
