<div align="center">

# MediAssist

### Health information, with sources you can explore.

A Data Science capstone pairing a React Native app with a clinical-language classification and retrieval pipeline.

**React Native · Expo · TypeScript · FastAPI · Bio-ClinicalBERT · FAISS · BM25**

[Portfolio case study](https://abdul-rafeh.github.io/projects/mediassist/) · [Screenshots](#screenshots) · [Architecture](#backend-architecture) · [Run locally](#run-locally)

<img src="exports/screenshots/01-welcome.png" alt="MediAssist welcome screen with suggested health topics" width="280" />

</div>

## About

MediAssist explores how a health-information assistant can route questions, retrieve relevant medical context, and make its answers easier to inspect. Developed for my Data Science capstone and extended with a redesigned mobile experience, it brings model evaluation and retrieval engineering into an app with source exploration, voice input, and appointment preparation.

**This repository contains the mobile app and its FastAPI backend.** See the [backend setup guide](backend/README.md) for the two trained classifiers, retrieval indices, and local configuration. Download the trained models and reference indexes from the [backend assets release](https://github.com/abdul-rafeh/nlp-medical-chatbot/releases/tag/backend-assets-v1).

> Educational research prototype—not a diagnostic tool, an emergency service, or a clinically validated system. Confidence thresholds and retrieval constraints reduce some failure modes; they do not guarantee factual accuracy or patient safety.

## Features

- **Streaming conversations:** receive answers progressively, ask contextual follow-ups, and use suggested next questions.
- **Source exploration:** tap numbered references to inspect retrieved excerpts and publishers. Exact links appear when available; fallback links are explicitly labeled as searches.
- **Appointment preparation:** turn your questions into an editable discussion note and share it through the native share sheet.
- **Voice questions:** record, explicitly submit for transcription, then review or edit the text before sending.
- **Emergency alerts:** show a prominent alert when the backend flags an emergency scenario.
- **Local conversation persistence:** retain the conversation on the device and start a fresh one when needed.

## Screenshots

Captured in the iOS simulator. These are the same six screens featured in the portfolio case study; click a screenshot to view it at full size.

<table>
  <tr><th>Welcome</th><th>Conversation</th><th>Source viewer</th></tr>
  <tr>
    <td><a href="exports/screenshots/01-welcome.png"><img src="exports/screenshots/01-welcome.png" alt="Welcome and suggested health topics" width="240" /></a></td>
    <td><a href="exports/screenshots/02-chat-and-suggestions.png"><img src="exports/screenshots/02-chat-and-suggestions.png" alt="Health question and generated answer" width="240" /></a></td>
    <td><a href="exports/screenshots/03-source-viewer.png"><img src="exports/screenshots/03-source-viewer.png" alt="Retrieved excerpts in the source viewer" width="240" /></a></td>
  </tr>
  <tr><th>Appointment note</th><th>Voice recording</th><th>Ready to transcribe</th></tr>
  <tr>
    <td><a href="exports/screenshots/04-appointment-note.png"><img src="exports/screenshots/04-appointment-note.png" alt="Editable appointment discussion note" width="240" /></a></td>
    <td><a href="exports/screenshots/05-voice-recording.png"><img src="exports/screenshots/05-voice-recording.png" alt="Voice recording controls" width="240" /></a></td>
    <td><a href="exports/screenshots/06-ready-to-transcribe.png"><img src="exports/screenshots/06-ready-to-transcribe.png" alt="Recorded audio awaiting explicit transcription" width="240" /></a></td>
  </tr>
</table>

<details>
<summary><strong>Emergency scenario screenshots — simulated tests</strong></summary>

These prompts triggered the emergency alert during simulator testing. They demonstrate the UI response, not comprehensive emergency-detection accuracy.

| Heart attack | Breathing difficulty | Stroke |
| --- | --- | --- |
| <img src="exports/emergency-tests/01-heart-attack.png" alt="Simulated heart attack alert" width="240" /> | <img src="exports/emergency-tests/02-breathing-emergency.png" alt="Simulated breathing emergency alert" width="240" /> | <img src="exports/emergency-tests/03-stroke.png" alt="Simulated stroke alert" width="240" /> |

</details>

## Backend architecture

The FastAPI backend combines clinical query classification with retrieval-augmented generation. This animation illustrates the capstone pipeline:

![Animated classification and retrieval pipeline](exports/mediassist-pipeline-faster.gif)

1. **Corpus preparation:** roughly 170,000 samples assembled from MedQuAD, USMLE-derived MedQA, ChatDoctor, and HealthCareMagic. The OpenAI Batch API supported labeling and dataset preparation.
2. **Hierarchical classification:** Bio-ClinicalBERT sequence classifiers route queries using a seven-class router and a binary specialist. Optuna's Tree-structured Parzen Estimator tuned training hyperparameters.
3. **Confidence gating:** softmax thresholds reject low-confidence classifications before answer generation—a fail-closed routing policy, rather than a guarantee of clinical correctness.
4. **Domain-specific retrieval:** separate FDA, NIH, and PubMed indices constrain where relevant information is retrieved.
5. **Hybrid search:** FAISS dense retrieval with `all-MiniLM-L6-v2` embeddings combines with BM25 keyword search through Reciprocal Rank Fusion.
6. **Answer generation:** retrieved context supports the generated response; the mobile app presents streamed text, references, and follow-up actions.

### Capstone evaluation

Reported results from the original capstone evaluation:

| Classifier | Evaluation queries | Reported result |
| --- | ---: | --- |
| Model A — seven-class router | 33,283 | **0.82 macro F1** |
| Model B — binary specialist | 10,179 | **0.94 F1 · 94.4% accuracy** |

These metrics measure classification on the evaluated datasets, not end-to-end medical-answer accuracy or clinical safety.

## Run locally

### Prerequisites

- A Node.js version compatible with Expo SDK 54 and React Native 0.81, plus npm.
- For iOS: macOS, Xcode, and an installed iOS simulator runtime.
- For Android: Android Studio, its SDK, and an emulator or connected device.
- Start the included [FastAPI backend](backend/README.md) to enable answers and transcription.

```bash
git clone https://github.com/abdul-rafeh/nlp-medical-chatbot.git
cd nlp-medical-chatbot
npm ci
```

Set `API_BASE_URL` in [`services/api.ts`](services/api.ts) to your backend address:

| Target | Backend address |
| --- | --- |
| iOS simulator | `http://localhost:8000` (default) |
| Android emulator | `http://10.0.2.2:8000` |
| Physical device | Your computer's reachable LAN address, on the same network |

Build and launch:

```bash
npm run ios
# or
npm run android
```

For subsequent development sessions, `npm start` starts Metro. Microphone configuration is included in `app.json`; rebuild the native app after changing native plugins or permissions. Test microphone behavior on a physical device as well as the simulator.

### Backend contract

| Endpoint | Request | Response |
| --- | --- | --- |
| `POST /predict/stream` | JSON `{ "text": "…", "history": [] }` | SSE events: `metadata`, `content`, `done`, or `error` |
| `POST /predict` | Same JSON question and history | Structured answer and metadata |
| `POST /transcribe` | Raw audio bytes with `Content-Type: audio/mp4` | JSON `{ "text": "…" }` |

See [`types/chat.ts`](types/chat.ts) for API contracts. A backend exposing only the older `/ask` endpoint is not compatible with this version. Keep model-provider credentials on the backend; none are needed in the mobile app.

## Project structure

```text
app/                  Expo Router entry and conversation screen
components/chat/      Composer, messages, sources, voice, appointment editor
hooks/useChat.ts       Conversation state, streaming, local persistence
services/api.ts       Backend requests, SSE lifecycle, audio upload
types/chat.ts         Typed API and UI contracts
utils/appointment.ts  Appointment-note construction
constants/theme.ts    Shared visual tokens
backend/              FastAPI service, setup guide, and index builders
tests/                Frontend and backend tests
exports/              App screenshots and architecture animation
```

## Validation

```bash
npx tsc --noEmit
npm run lint
node --test tests/*.test.cjs
```

Frontend tests cover stream completion and cancellation, error handling, appointment-note construction, and transcription uploads. Run the backend helper tests from the repository root:

```bash
MEDIASSIST_BACKEND="$PWD/backend" python3 -m unittest discover -s tests -v
```

`python3 tests/live_backend.py` is an opt-in live integration check. It requires the backend to be running and may invoke its configured model provider.

## Data handling and limitations

- Conversation history is stored locally using AsyncStorage; it is not a secure medical record. Recent messages are sent to the backend for conversation context.
- Audio is uploaded only after selecting **Transcribe**. Review the transcript before sending it as a question. The recording flow cleans up temporary local audio after transcription or cancellation.
- Appointment notes are editable, temporary drafts based on user questions. They are not diagnoses and are not automatically sent to a clinician.
- Some retrieval indices lack original record URLs. The viewer distinguishes source links, search links, and unavailable links rather than inventing citations.
- Emergency detection and contextual follow-ups have limitations. The application has not undergone clinical validation.

See [FEATURES.md](FEATURES.md) for implementation and testing notes.

---

Built by **Abdul Rafeh** as a Data Science capstone. [Explore the project case study →](https://abdul-rafeh.github.io/projects/mediassist/)
