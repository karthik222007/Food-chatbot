# FoodieAI System Architecture Audit

This document describes the codebase structure, file responsibilities, and routing paths of FoodieAI as of the start of the stabilization phase.

---

## 1. Directory Structure

```text
FOOD CHATBOT/
├── backend/
│   ├── app/
│   │   ├── routes/
│   │   │   ├── chat.py             # Main chatbot endpoint (/api/chat)
│   │   │   ├── foods.py            # Food details & query endpoint (/api/foods)
│   │   │   ├── favorites.py        # User favorite toggles (/api/favorites)
│   │   │   ├── history.py          # Session history endpoints
│   │   │   └── preferences.py      # Stored preferences upsert
│   │   ├── services/
│   │   │   ├── recommendation_engine.py  # (Legacy) 3-phase matching model
│   │   │   ├── safety_filter.py          # Ingredient/allergy/diet checks
│   │   │   ├── ai_service.py             # Groq LLM client wrapper & fallbacks
│   │   │   └── recipe_api_service.py     # External Spoonacular/TheMealDB APIs
│   │   ├── models.py               # SQLAlchemy models (Food, User, Favorite, ChatHistory)
│   │   ├── schemas.py              # Marshmallow schema validations
│   │   └── config.py               # Flask environment configurations
│   ├── run.py                      # Server entrypoint
│   ├── requirements.txt            # Python dependencies
│   └── seed_data.py                # Database seed definitions (62 dishes)
└── frontend/
    ├── index.html                  # Main dashboard layout
    ├── style.css                   # Custom glassmorphism UI styles
    └── app.js                      # UI state manager & endpoint fetch client
```

---

## 2. Recommendation Flow

The request-response pipeline follows this sequence of operations:

```mermaid
sequenceDiagram
    participant User as Frontend Client
    participant API as Routes (chat.py)
    participant Engine as RecommendationEngine
    participant Safety as SafetyFilter
    participant Web as RecipeAPIService
    participant LLM as AIService

    User->>API: POST /api/chat (message, preferences, history)
    API->>Engine: get_recommendations()
    Engine->>Web: search_recipes() (Spoonacular or TheMealDB)
    Web-->>Engine: List of mapped raw dishes
    Note over Engine: If APIs fail, fallback to SQLite Food table
    Engine->>Safety: filter() (Strict Diet, Allergy, Budget, Spice checks)
    Safety-->>Engine: List of filtered safe dishes
    Engine->>Engine: _rank() (Dynamic token text-matching scoring)
    Engine-->>API: Top 5 ranked matching dishes
    API->>LLM: generate_response() (with recommendations)
    LLM-->>API: Dialogue copy (explaining matching recommendations)
    API-->>User: JSON response (reply text + recommendations array)
```

---

## 3. Core Component Mapping

- **Recommendation Generation**: Currently encapsulated in [recommendation_engine.py](file:///Users/kotakondahimakoushik/FOOD%20CHATBOT/backend/app/services/recommendation_engine.py) (uses `RecipeAPIService` first, then local DB query).
- **Dietary/Allergy Filters**: Enforced strictly inside [safety_filter.py](file:///Users/kotakondahimakoushik/FOOD%20CHATBOT/backend/app/services/safety_filter.py) which handles allergy checks against ingredient/allergen lists and diet modes (veg, vegan, jain, gluten-free).
- **AI Response Generation**: Wrapped in [ai_service.py](file:///Users/kotakondahimakoushik/FOOD%20CHATBOT/backend/app/services/ai_service.py) via Groq API wrapper using Llama-3, falling back to a structured rule-based dialogue template if the key is missing or calls fail.
