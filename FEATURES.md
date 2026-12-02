# Chat features

## Using the app

- **Sources:** tap an inline number such as [1], or the source badge below an answer. The sheet shows numbered retrieved excerpts. Original URLs open when present; otherwise external links are explicitly labeled source searches. Existing FDA, NIH and PubMed indexes discarded record URLs, so these searches must not be presented as exact article citations. HealthCareMagic excerpts have no fabricated external link.
- **Follow-ups:** ask a question, then try “And side effects?” or “Can you explain that more simply?”. The backend resolves context from up to ten recent messages. Ambiguous referents produce a clarification question. Failed answers are excluded from subsequent context. Context is capped and is not a patient record.
- **Next questions:** successful completed answers show up to three topic-aware suggestions. Tap one to send it. Errors, emergencies and clarification turns do not show suggestions.
- **Appointment preparation:** after asking a question, tap “Prepare for an appointment”. Edit the discussion note, fill in your own details, and use “Share reviewed note” to open the native share sheet. It quotes user questions rather than inferring symptoms, medication use or diagnoses. The draft is temporary; closing asks before discarding edits. No clinician receives it automatically.
- **Voice:** choose “Use voice”, grant microphone permission, record up to 60 seconds, stop, and choose “Transcribe”. Audio is uploaded to the backend and OpenAI only on that action. Review/edit the resulting text before sending. Cancel discards the recording. Local temporary audio is cleaned up after transcription or cancellation. The backend processes audio in memory, accepts up to 10 MB, and does not write recordings to disk.

## Running

The frontend uses `http://localhost:8000`, which works for the iOS simulator. A physical phone needs the computer's reachable LAN address configured through `setBaseUrl`, and microphone access. Expo SDK 54-compatible `expo-audio`, `expo-file-system`, and AsyncStorage 2.2 are installed. For a custom native build, rebuild after adding microphone configuration.

The matching backend lives in `../capstone/backend`. Start with its virtual environment:

```sh
venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

`TRANSCRIPTION_MODEL` optionally overrides the default `gpt-transcribe`. The implementation follows [OpenAI file transcription documentation](https://developers.openai.com/api/docs/guides/speech-to-text) and [Expo audio documentation](https://docs.expo.dev/versions/latest/sdk/audio/); installed SDK 54 types were used for compatibility.

## Verification

```sh
npx tsc --noEmit
npx expo lint
node --test tests/*.test.cjs
python3 -m unittest discover -s tests -v
```

For a nonstandard backend path set `MEDIASSIST_BACKEND` when running the Python unit tests. An opt-in live check sends synthetic questions through the running backend (and its configured OpenAI account):

```sh
python3 tests/live_backend.py
```

Live checks cover numbered citation metadata and answer markers, short follow-ups, ambiguity, topic changes, and audio input validation. A synthetic speech file was also transcribed successfully. Simulator walkthroughs captured the welcome screen, chat, source viewer, appointment editor, recording controls, and three synthetic emergency alerts. These are demonstrations, not comprehensive device or clinical validation; interruption handling, physical-device audio, and the complete sharing flow need further testing.
