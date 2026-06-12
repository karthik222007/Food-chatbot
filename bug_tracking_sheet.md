# FoodieAI Bug Tracking Sheet

The following bugs and stabilization areas must be resolved during the stabilization phase.

| Bug ID | Description | Severity | Target Phase | Status |
| :--- | :--- | :--- | :--- | :--- |
| **BUG-01** | LLM-based dish generation is coupled with explanation logic. It should not invent or change dishes, only explain them. | High | Phase 1 | Closed |
| **BUG-02** | Query parsing does not translate user intent into structured filters reliably. | High | Phase 2 | Closed |
| **BUG-03** | Sidebar filters do not act as the authoritative source of truth for chatbot context (chatbot ignores active filters). | High | Phase 3 | Closed |
| **BUG-04** | Search matching does not implement a multi-tiered hierarchy (Exact -> Fuzzy -> Semantic). | Medium | Phase 4 | Closed |
| **BUG-05** | Food database is small (62 dishes); needs to expand to 150-300 dishes across diverse categories. | Medium | Phase 5 | Closed |
| **BUG-06** | Scoring model is ad-hoc; needs a formal weighted ranking engine (40% match, 25% prefs, 15% pop, 10% nutrition, 10% history). | Medium | Phase 6 | Closed |
| **BUG-07** | Frontend is basic black/orange; lacks a food identity (Tomato Red, Warm Orange, Charcoal theme). | Low | Phase 7 | Closed |
| **BUG-08** | Conversational UI is generic; lacks streaming, auto-scroll, suggest chips, and in-chat recommendation cards. | Low | Phase 8 | Closed |
| **BUG-09** | UI elements lack smooth page/card animations and micro-interactions. | Low | Phase 9 | Closed |
| **BUG-10** | Explanations do not highlight specific checklist matches (e.g. why budget/calories match). | Medium | Phase 10 | Closed |
