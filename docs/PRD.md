# Product requirements for voice conversations and Bhopal discovery

## Problem and users

A patient or caregiver presenting the demo needs to ask a follow-up aloud in English or Hindi and explore several Bhopal localities. The demonstration uses fictional records.

## Outcomes and acceptance criteria

* A user starts a conversation explicitly. The assistant transcribes a sample question, runs the existing guide, displays and speaks the answer, then listens again. A district-only follow-up uses the prior specialty.
* Stop, leaving the assistant, hiding the page or switching language ends the current session. A microphone error allows another attempt. A browser without voice support retains typed chat.
* Bhopal discovery offers seven labelled sample providers and nineteen price records. Indore offers three providers and ten prices. All added prices link to a single provider and service.
* The interface explains that browser speech processing may use an online service. Aarogyam receives question text and retains no audio file. Use synthetic questions only.

## Scope and risks

Voice uses browser recognition and synthesis, existing chat context and existing safety responses. Voice availability, language support and recognition accuracy depend on the browser and device. Live dictation quality requires a consenting speaker on the presentation device.

## Epic map

| Delivery area | Verification |
| --- | --- |
| Conversational turn-taking | qa/voice.py exercises two turns, playback completion, stop and recognition errors using simulated browser speech events |
| Bhopal coverage | Catalog counts and scoped pricing tests in tests/ |
| Local privacy | Git and Docker exclusions, tracked-file review and filename-only credential-pattern checks |

Prepared using the installed BMAD Product Manager guidance and Method PRD template.

### Voice entry from Home

Home provides a microphone in search and a Voice Assistant button that expands the inline conversation. Spoken replies and transcripts appear on Home. The Assistant tab offers a microphone inside its question field. Verify mobile header overflow and both voice entry points in qa/voice.py.

Hospital results display expandable names and service-specific prices. Selecting a result sets the hospital for the next voice or text question. Missing provider fees stay unknown. The page-wide synthetic notice remains visible.

Bhopal hospital discovery must return named public-source records. Show locality before location consent, rank mapped facilities by straight-line distance after consent, and cite published MRI evidence and dated rates for the selected provider. Preserve unknown service status when evidence is missing.
