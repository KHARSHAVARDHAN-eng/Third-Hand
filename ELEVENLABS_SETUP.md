# ElevenLabs, from zero

This is the "where do I actually click" companion to `AGENT_SETUP.md`. That
file has the exact text to paste (the system prompt, every tool's exact
fields). This file is everything *around* that — signing up, finding the
right page, getting the two secrets your backend needs, and testing before
you touch any code.

Total time if you follow it in order: about 45 minutes. Do this before
anything else tonight — it's the slowest part and the one thing that needs a
third party.

---

## 1. Create an account

1. Go to **elevenlabs.io** and click **Sign in** (top right), then **Sign up**.
2. Use Google or email, whichever is faster. Verify your email if asked.
3. You'll land on the main ElevenLabs dashboard. Ignore almost everything on
   it — text-to-speech, voice library, dubbing — none of that is what we need.

You want the **Conversational AI** product, sometimes labelled **Agents** in
the left sidebar. Click it.

---

## 2. Create the agent

1. On the Agents page, click **+ Create an agent** (or **New agent** — wording
   drifts slightly between releases, look for the obvious "add new" button).
2. You'll be offered templates (customer support, receptionist, etc). Pick
   **Blank template** — you're writing your own prompt, you don't want their
   scaffolding fighting you.
3. Give it a name: **Third Hand**. Confirm.

You're now inside the agent's own settings page. This page has several tabs
running along the top or side — typically **Agent**, **Voice**, **Widget**,
**Analysis**, **Advanced**. You'll mostly live in **Agent**.

---

## 3. The Agent tab — prompt, LLM, first message

Inside the **Agent** tab you'll find, stacked vertically:

- **First message** — a text box. Paste:
  ```
  Third Hand here. Tell me which machine you're on and what it's doing wrong, and I'll pull it up on screen.
  ```
- **System prompt** — a much bigger text box below it. This is the important
  one. Open `AGENT_SETUP.md` in your repo, find the section **"1. System
  prompt"**, and paste the whole fenced block (starting with `# Who you are`)
  in here. Don't paraphrase it — paste it exactly, it was written to be pasted.
- **LLM** — a dropdown, usually right there in the Agent tab or under a
  sub-section called **Voice & LLM** or similar. Pick a **Claude Sonnet** or
  **GPT-4-class** model. Do **not** pick a "Flash" / "mini" / "nano" tier —
  this agent makes 3–4 tool calls per turn and the small models drop them
  constantly. If you see a temperature slider, set it around **0.3**.

Save (there's usually an autosave, or a **Save** button at the top of the
page — look for it after every change if you're not sure it's autosaving).

---

## 4. The Voice tab

1. Click the **Voice** tab.
2. Browse the voice library and pick something calm and low-pitched — a
   technician's voice, not a chirpy assistant. Click a voice card to preview
   it, click **Use this voice** (or similar) to select it.
3. If there's a speaking-rate or stability slider, nudge speed up slightly
   (~1.05×) — people describing faults talk fast and you don't want the agent
   dragging.

---

## 5. Adding the tools — the part with the most steps

Look for a **Tools** section — it might be its own tab, or a subsection
inside **Agent**. Either way, you'll find an **Add tool** button.

You are adding **12 tools total**: 8 client tools (browser-side) and 4
webhook tools (your backend). `AGENT_SETUP.md` sections 2 and 3 have every
single field value already written out. Here's how the *form itself* works,
since that's what you don't know yet.

### Adding a CLIENT tool (do this 8 times — once per tool in AGENT_SETUP.md §2)

1. Click **Add tool**.
2. A **Tool Type** dropdown appears — set it to **Client**.
3. **Name** — type the exact tool name, e.g. `focus_part`. Case sensitive,
   must match `frontend/src/clientTools.ts` exactly, or the browser will
   never receive the call.
4. **Description** — paste the one-line description from AGENT_SETUP.md (the
   line starting with `>`). This is what the LLM reads to decide *when* to
   call the tool, so don't shorten it.
5. For each parameter listed in that tool's table: click **Add parameter** (or
   similar), then fill in:
   - **Identifier** — the parameter name, e.g. `part_id`
   - **Data type** — String, Number, etc. (Number for things like `zoom` and
     `level`)
   - **Description** — copy from the table
   - **Required** — toggle on if the table says ✅, leave off if ✖
6. Find the **"Wait for response"** toggle (near the bottom of the tool form).
   Set it exactly per AGENT_SETUP.md §2 — as a quick reference:
   - **OFF**: `focus_part`, `highlight_part`, `set_explode`, `show_step`, `clear_scene`
   - **ON**: `switch_machine`, `get_user_pointer`, `get_view_state`
   - Get this right — it's the difference between the scene moving instantly
     while the agent talks (OFF, correct for most) versus the agent pausing
     until the browser replies (ON, correct only for the three whose return
     value the agent needs before it can answer).
7. Save / confirm the tool. Repeat for all 8.

### Adding a WEBHOOK tool (do this 4 times — once per tool in AGENT_SETUP.md §3)

1. Click **Add tool** again.
2. **Tool Type** → **Webhook**.
3. **Name** — exact name, e.g. `get_procedure`.
4. **Description** — paste from AGENT_SETUP.md.
5. **Method** — `POST` for all four.
6. **URL** — this is the one field you can't fill in until you've done step 6
   below (ngrok). For now type a placeholder like `https://TODO/api/tools/get_procedure`
   and come back to fix it.
7. **Headers** — click **Add header**:
   - Name: `X-Tool-Secret`
   - Value: `third-hand-dev` (or whatever you set `TOOL_SECRET` to in
     `backend/.env`)
   - If it asks whether this is a plain header or a "Secret", plain text is
     fine for a hackathon — Secret is the more correct choice for anything
     real, but it's an extra step of creating a named secret first.
8. **Body parameters** — for `get_procedure` you need one: identifier
   `symptom`, type String, required. AGENT_SETUP.md §3 lists the body fields
   for each of the four tools — repeat this step for each field listed.
9. Save. Repeat for `lookup_part`, `order_part`, `log_repair`.

---

## 6. Get your two secrets

Your backend's `.env` file needs two things from ElevenLabs. Both live
outside the agent page, in your account settings.

**API key** — click your profile icon or avatar (top right corner of any
ElevenLabs page) → look for **API Keys** in the menu that opens. Click
**Create API key** if none exists, give it any label, copy the value. It
looks like `sk_...`. This is `ELEVENLABS_API_KEY`.

**Agent ID** — go back to your agent's settings page. The ID is usually shown
right in the URL in your browser's address bar
(`.../agents/agent_xxxxxxxxxxxx`) or on the page itself near the agent name.
Copy the `agent_xxxxxxxxxxxx` part. This is `ELEVENLABS_AGENT_ID`.

Open `backend/.env` (copy it from `backend/.env.example` if it doesn't exist
yet) and fill both in:

```
ELEVENLABS_API_KEY=sk_your_actual_key_here
ELEVENLABS_AGENT_ID=agent_your_actual_id_here
TOOL_SECRET=third-hand-dev
```

---

## 7. Expose your backend so ElevenLabs can reach it

Your webhook tools point at your laptop, but ElevenLabs' servers are out on
the internet — they can't reach `localhost:8000` directly. `ngrok` gives your
laptop a temporary public address.

1. Install ngrok if you don't have it: https://ngrok.com/download (there's a
   free tier, sign up, it gives you a one-line auth command to run once).
2. With your backend running (`uvicorn main:app --reload --port 8000` in the
   `backend` folder), open a new terminal and run:
   ```
   ngrok http 8000
   ```
3. It prints a line like:
   ```
   Forwarding   https://a1b2-c3d4.ngrok-free.app -> http://localhost:8000
   ```
   That `https://...ngrok-free.app` URL is your public address. Copy it.

4. Go back to each of your 4 webhook tools in the ElevenLabs dashboard and
   replace the placeholder URL:
   - `get_procedure` → `https://a1b2-c3d4.ngrok-free.app/api/tools/get_procedure`
   - `lookup_part` → `.../api/tools/lookup_part`
   - `order_part` → `.../api/tools/order_part`
   - `log_repair` → `.../api/tools/log_repair`

**Important — do this every time you restart ngrok.** The free tier gives you
a new random URL each time you start it, so if you close and reopen ngrok
tomorrow morning, all 4 URLs go stale and you must repaste them. This is the
single most common last-minute failure at demos — budget 5 minutes for it
tomorrow before you do anything else.

---

## 8. Test without touching your frontend

Before you even open your React app, use the dashboard's own test panel —
usually a button labelled **Test AI agent** or a chat icon in the top corner
of the agent page. It gives you a text or voice chat right there in the
browser.

Try:
- Type or say: *"my extruder is clicking"* — it should call `get_procedure`
  behind the scenes (you may see a small tool-call indicator in the test
  panel) and describe the steps back to you.
- *"how much is a nozzle"* → should call `lookup_part` and quote ₹180.
- *"order two of them"* → should call `order_part`.

It **cannot** run the client tools here (`focus_part`, `highlight_part`, etc)
because there's no 3D scene in this test panel — that only happens once you
run your actual frontend. If the three webhook calls above work, your backend
and ngrok tunnel are proven, and anything that goes wrong after this point is
on the browser side, which narrows down debugging enormously.

---

## 9. Now run your actual app

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`, click **Start session**, allow the microphone
when Chrome asks, and talk to it. Watch the LIVE panel on the right — every
tool call it makes (both client and server) appears there, which is your best
debugging tool if something feels wrong.

---

## Troubleshooting the first few times

**Agent doesn't call any scene tools, just talks.** Almost always the LLM —
double check you didn't leave it on a small/fast model. Bigger model fixes
this more reliably than prompt tweaking.

**"could not start" / mic permission error in the LIVE panel.** Chrome needs
HTTPS or `localhost` for mic access — `localhost:5173` is fine, don't access
the dev server by its LAN IP from another device without HTTPS.

**Webhook tool calls fail / time out.** Your ngrok URL is stale (see step 7),
or `uvicorn` isn't running, or you forgot the `X-Tool-Secret` header on one of
the four tools.

**"401 Unauthorized" from a webhook tool.** The header name or value doesn't
match `TOOL_SECRET` in `backend/.env` exactly. Case-sensitive.

**Client tool never fires.** Name mismatch. The dashboard tool name and the
key in `frontend/src/clientTools.ts` must be byte-for-byte identical.

**It answers about the wrong machine, or a part id it invents.** It skipped
calling `switch_machine`, or is guessing ids instead of using the list that
tool returns. Reinforce in testing by starting every session with "I'm on
the [machine]" explicitly until the prompt reliably catches it.
