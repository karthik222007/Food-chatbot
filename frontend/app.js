// ──────────────────────────────────────────────────────────────────
// FoodieAI – Frontend App Logic
// ──────────────────────────────────────────────────────────────────

// State
let sessionId = "";
let conversationHistory = [];
let activeRecommendations = [];
const foodCache = new Map();
let preferences = {
  vegetarian: false,
  vegan: false,
  gluten_free: false,
  jain: false,
  health_goal: "none",
  budget_max: 500,
  spice_preference: 3,
  allergies: []
};

// Config
const API_URL = "http://localhost:5050/api";

// Initialize Lucide Icons
document.addEventListener("DOMContentLoaded", () => {
  initSession();
  initPreferences();
  initDOMEvents();
  appendAssistantMessage("Hello there! 🍽️ I'm FoodieAI, your friendly personal food companion.\n\nTell me, what are you in the mood for? Or describe any craving, and I'll find the perfect dish for you!", [], true);
  if (window.lucide) {
    window.lucide.createIcons();
  }
});

// ── Session Handling ─────────────────────────────────────────────────────────

function initSession() {
  sessionId = localStorage.getItem("foodieai_session_id");
  if (!sessionId) {
    sessionId = generateUUID();
    localStorage.setItem("foodieai_session_id", sessionId);
  }
  
  // Load saved preferences if available
  const savedPrefs = localStorage.getItem("foodieai_preferences");
  if (savedPrefs) {
    try {
      preferences = JSON.parse(savedPrefs);
    } catch (e) {
      console.warn("Failed to parse saved preferences, using defaults", e);
    }
  }
}

function generateUUID() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return "session-" + Math.random().toString(36).substring(2, 15) + Math.random().toString(36).substring(2, 15);
}

// ── Preferences Synchronisation ──────────────────────────────────────────────

function initPreferences() {
  // Sync preferences object to DOM elements
  document.getElementById("pref-vegetarian").checked = preferences.vegetarian || false;
  document.getElementById("pref-vegan").checked = preferences.vegan || false;
  document.getElementById("pref-gluten-free").checked = preferences.gluten_free || false;
  document.getElementById("pref-jain").checked = preferences.jain || false;
  
  document.getElementById("pref-health-goal").value = preferences.health_goal || "none";
  document.getElementById("pref-budget-max").value = preferences.budget_max || 500;
  document.getElementById("pref-spice-preference").value = preferences.spice_preference !== undefined ? preferences.spice_preference : 3;
  document.getElementById("pref-allergies").value = (preferences.allergies || []).join(", ");
  
  // Update badge labels
  updateSliderLabels();
}

function updateSliderLabels() {
  document.getElementById("budget-value").textContent = `₹${document.getElementById("pref-budget-max").value}`;
  document.getElementById("spice-value").textContent = `${document.getElementById("pref-spice-preference").value}/5`;
}

function savePreferencesFromUI() {
  preferences.vegetarian = document.getElementById("pref-vegetarian").checked;
  preferences.vegan = document.getElementById("pref-vegan").checked;
  preferences.gluten_free = document.getElementById("pref-gluten-free").checked;
  preferences.jain = document.getElementById("pref-jain").checked;
  
  preferences.health_goal = document.getElementById("pref-health-goal").value;
  preferences.budget_max = parseFloat(document.getElementById("pref-budget-max").value);
  preferences.spice_preference = parseInt(document.getElementById("pref-spice-preference").value);
  
  const allergiesRaw = document.getElementById("pref-allergies").value;
  preferences.allergies = allergiesRaw
    .split(",")
    .map(a => a.trim().toLowerCase())
    .filter(a => a.length > 0);
    
  localStorage.setItem("foodieai_preferences", JSON.stringify(preferences));
  updateSliderLabels();
}

// ── DOM Event Listeners ──────────────────────────────────────────────────────

function initDOMEvents() {
  // Preferences Inputs change listeners
  const prefControls = [
    "pref-vegetarian",
    "pref-vegan",
    "pref-gluten-free",
    "pref-jain",
    "pref-health-goal",
    "pref-budget-max",
    "pref-spice-preference"
  ];
  
  prefControls.forEach(id => {
    document.getElementById(id).addEventListener("change", savePreferencesFromUI);
  });
  
  // Custom slider updates (input triggers immediate badge value change)
  document.getElementById("pref-budget-max").addEventListener("input", updateSliderLabels);
  document.getElementById("pref-spice-preference").addEventListener("input", updateSliderLabels);
  
  // Allergy text blur/change
  document.getElementById("pref-allergies").addEventListener("change", savePreferencesFromUI);
  
  // Reset preferences
  document.getElementById("reset-preferences-btn").addEventListener("click", () => {
    preferences = {
      vegetarian: false,
      vegan: false,
      gluten_free: false,
      jain: false,
      health_goal: "none",
      budget_max: 500,
      spice_preference: 3,
      allergies: []
    };
    initPreferences();
    localStorage.setItem("foodieai_preferences", JSON.stringify(preferences));
  });
  
  // Form submission (craving chat)
  document.getElementById("chat-form").addEventListener("submit", handleChatSubmit);
  
  // Modal close handlers
  document.getElementById("modal-close").addEventListener("click", closeModal);
  document.getElementById("detail-modal").addEventListener("click", (e) => {
    if (e.target.id === "detail-modal") closeModal();
  });
  
  // Mobile UI Sidebar Drawer toggle
  document.getElementById("toggle-mobile-prefs").addEventListener("click", () => {
    const sidebar = document.getElementById("preferences-panel");
    sidebar.classList.toggle("mobile-active");
  });
}

// ── Chat Logic ───────────────────────────────────────────────────────────────

function handleChatSubmit(e) {
  e.preventDefault();
  const inputEl = document.getElementById("chat-input");
  const query = inputEl.value.trim();
  if (!query) return;
  
  // Append user message
  appendUserMessage(query);
  inputEl.value = "";
  
  // Show typing indicator
  const typingId = showTypingIndicator();
  
  // Save preferences to ensure current state is sent
  savePreferencesFromUI();
  
  // Call API
  const payload = {
    message: query,
    session_id: sessionId,
    user_id: null,
    preferences: preferences,
    conversation_history: conversationHistory
  };
  
  fetch(`${API_URL}/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(payload)
  })
  .then(res => {
    if (!res.ok) {
      throw new Error(`HTTP error! status: ${res.status}`);
    }
    return res.json();
  })
  .then(data => {
    removeTypingIndicator(typingId);
    
    // Append assistant response with typewriter and inline recommendations
    appendAssistantMessage(data.reply, data.recommendations || []);
    
    // Save history
    conversationHistory.push({ role: "user", content: query });
    conversationHistory.push({ role: "assistant", content: data.reply });
    
    // Limit local history array context length
    if (conversationHistory.length > 20) {
      conversationHistory.shift();
      conversationHistory.shift();
    }
    
    // Render recommendations
    renderRecommendations(data.recommendations || []);
  })
  .catch(err => {
    console.error("API call failed:", err);
    removeTypingIndicator(typingId);
    appendAssistantMessage("I'm having trouble reaching my database brain right now. 😵 Could you try asking again? (Make sure the backend is running).");
  });
}

// ── Message Renderers ────────────────────────────────────────────────────────

function appendUserMessage(text) {
  const messagesArea = document.getElementById("chat-messages-area");
  const msgEl = document.createElement("div");
  msgEl.className = "message user";
  
  msgEl.innerHTML = `
    <div class="message-content">${escapeHTML(text)}</div>
    <span class="message-meta">You</span>
  `;
  
  messagesArea.appendChild(msgEl);
  scrollToBottom(messagesArea);
}

function appendAssistantMessage(text, recommendations = [], isGreeting = false) {
  const messagesArea = document.getElementById("chat-messages-area");
  const msgEl = document.createElement("div");
  msgEl.className = "message assistant";
  
  const contentEl = document.createElement("div");
  contentEl.className = "message-content";
  msgEl.appendChild(contentEl);
  
  const metaEl = document.createElement("span");
  metaEl.className = "message-meta";
  metaEl.textContent = "FoodieAI";
  msgEl.appendChild(metaEl);
  
  messagesArea.appendChild(msgEl);
  scrollToBottom(messagesArea);
  
  // Simulated streaming typewriter effect (word by word)
  const words = text.split(" ");
  let wordIndex = 0;
  
  function typeWord() {
    if (wordIndex < words.length) {
      contentEl.textContent += (wordIndex > 0 ? " " : "") + words[wordIndex];
      contentEl.innerHTML = parseMarkdownSimple(contentEl.textContent);
      wordIndex++;
      scrollToBottom(messagesArea);
      setTimeout(typeWord, 35);
    } else {
      // Done typing - render inline suggestion chips or recommendation cards
      if (recommendations && recommendations.length > 0) {
        renderInChatRecommendations(msgEl, recommendations);
        scrollToBottom(messagesArea);
      }
      if (isGreeting) {
        appendSuggestChips();
      }
    }
  }
  
  typeWord();
}

function renderInChatRecommendations(messageEl, recommendations) {
  const container = document.createElement("div");
  container.className = "in-chat-recs-container";
  
  const header = document.createElement("div");
  header.className = "in-chat-recs-header";
  header.innerHTML = `<strong>Matched suggestions for you:</strong>`;
  container.appendChild(header);
  
  const list = document.createElement("div");
  list.className = "in-chat-recs-list";
  
  recommendations.forEach(food => {
    foodCache.set(food.id, food);
    const card = document.createElement("div");
    card.className = "in-chat-food-card";
    card.addEventListener("click", () => showFoodDetails(food.id));
    
    card.innerHTML = `
      <div class="in-chat-food-header">
        <span class="in-chat-food-title">${escapeHTML(food.name)}</span>
        <span class="in-chat-food-cost">₹${Math.round(food.average_cost)}</span>
      </div>
      <div class="in-chat-food-meta">
        <span>${escapeHTML(food.cuisine)}</span> • 
        <span>${Math.round(food.calories || 0)} kcal</span>
      </div>
    `;
    list.appendChild(card);
  });
  
  container.appendChild(list);
  messageEl.appendChild(container);
  
  // Re-initialise Lucide Icons inside the appended card markup
  if (window.lucide) {
    window.lucide.createIcons();
  }
}

function appendSuggestChips() {
  const messagesArea = document.getElementById("chat-messages-area");
  const chipsContainer = document.createElement("div");
  chipsContainer.className = "suggest-chips-container";
  
  const chips = [
    { text: "🍛 Indian Vegetarian", query: "Indian Vegetarian under 400 rupees" },
    { text: "🥗 Weight Loss Goal", query: "Healthy low calorie meals" },
    { text: "🍕 Fast Food under ₹300", query: "American dishes under 300 rupees" },
    { text: "🌶️ Spicy Snacks", query: "Spicy snacks" },
    { text: "🥞 Healthy Breakfast", query: "Light healthy breakfast" }
  ];
  
  chips.forEach(c => {
    const chip = document.createElement("button");
    chip.className = "suggest-chip";
    chip.textContent = c.text;
    chip.addEventListener("click", () => {
      const inputEl = document.getElementById("chat-input");
      inputEl.value = c.query;
      document.getElementById("chat-form").dispatchEvent(new Event("submit"));
    });
    chipsContainer.appendChild(chip);
  });
  
  messagesArea.appendChild(chipsContainer);
  scrollToBottom(messagesArea);
}

function showTypingIndicator() {
  const messagesArea = document.getElementById("chat-messages-area");
  const indicatorEl = document.createElement("div");
  const id = "typing-" + Date.now();
  indicatorEl.className = "message assistant typing-indicator-container";
  indicatorEl.id = id;
  
  indicatorEl.innerHTML = `
    <div class="message-content typing-indicator">
      <span class="typing-dot"></span>
      <span class="typing-dot"></span>
      <span class="typing-dot"></span>
    </div>
  `;
  
  messagesArea.appendChild(indicatorEl);
  scrollToBottom(messagesArea);
  return id;
}

function removeTypingIndicator(id) {
  const indicator = document.getElementById(id);
  if (indicator) {
    indicator.remove();
  }
}

function scrollToBottom(el) {
  el.scrollTo({
    top: el.scrollHeight,
    behavior: "smooth"
  });
}

// Helper: Escape tags to prevent HTML injection
function escapeHTML(str) {
  return str.replace(/[&<>'"]/g, 
    tag => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      "'": '&#39;',
      '"': '&quot;'
    }[tag] || tag)
  );
}

// Helper: extremely simple markdown parser (bold tags)
function parseMarkdownSimple(text) {
  const escaped = escapeHTML(text);
  return escaped.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
}

// ── Recommendations Rendering ────────────────────────────────────────────────

function renderRecommendations(recommendations) {
  activeRecommendations = recommendations;
  if (recommendations) {
    recommendations.forEach(food => foodCache.set(food.id, food));
  }
  const listArea = document.getElementById("recommendations-list-area");
  listArea.innerHTML = "";
  
  if (!recommendations || recommendations.length === 0) {
    listArea.innerHTML = `
      <div class="empty-state">
        <div class="empty-state-icon">🍲</div>
        <p>No matching recommendations.</p>
        <p class="empty-state-helper">Try asking for cuisines like Indian, Italian, or Chinese, or relax your budget limits!</p>
      </div>
    `;
    return;
  }
  
  recommendations.forEach(food => {
    const card = document.createElement("div");
    card.className = "food-card";
    card.addEventListener("click", () => showFoodDetails(food.id));
    
    // Badges array
    let badgesHTML = `
      <span class="badge cuisine">${escapeHTML(food.cuisine)}</span>
      <span class="badge category">${escapeHTML(food.category)}</span>
    `;
    
    if (food.vegetarian) {
      badgesHTML += `<span class="badge vegetarian">Veg</span>`;
    }
    if (food.vegan) {
      badgesHTML += `<span class="badge vegan">Vegan</span>`;
    }
    if (food.jain) {
      badgesHTML += `<span class="badge jain">Jain</span>`;
    }
    
    card.innerHTML = `
      <div class="food-card-header">
        <h4 class="food-title">${escapeHTML(food.name)}</h4>
        <span class="food-cost">₹${Math.round(food.average_cost)}</span>
      </div>
      
      <div class="food-tags">
        ${badgesHTML}
      </div>
      
      <p class="food-desc">${escapeHTML(food.description || "")}</p>
      
      <div class="food-footer">
        <div class="food-meta-info">
          <span><i data-lucide="zap" class="icon-accent"></i> ${Math.round(food.calories || 0)} kcal</span>
          <span><i data-lucide="clock" class="icon-accent"></i> ${food.preparation_time || 0}m</span>
        </div>
        <button class="card-action-btn">
          View Detail <i data-lucide="arrow-right"></i>
        </button>
      </div>
    `;
    
    listArea.appendChild(card);
  });
  
  // Re-run Lucide Icons to compile dynamically generated tags
  if (window.lucide) {
    window.lucide.createIcons();
  }
}

// ── Detail Modal Handling ────────────────────────────────────────────────────

function showFoodDetails(foodId) {
  let food = activeRecommendations.find(f => f.id === foodId);
  if (!food) {
    food = foodCache.get(foodId);
  }
  if (!food) return;
  
  const modal = document.getElementById("detail-modal");
  const contentEl = document.getElementById("modal-body-content");
  
  // Calculate Preference Match Checklist
  const checklistItems = [];
  
  // 1. Dietary Checkbox Filters
  if (preferences.vegetarian) {
    const passes = (food.vegetarian === true || food.vegan === true);
    checklistItems.push({
      label: passes ? "Vegetarian Match" : "Non-Vegetarian",
      status: passes ? "pass" : "fail",
      detail: passes ? "Dish is vegetarian-friendly" : "Dish contains meat or non-veg ingredients"
    });
  }
  
  if (preferences.vegan) {
    const passes = (food.vegan === true);
    checklistItems.push({
      label: passes ? "Vegan Match" : "Non-Vegan",
      status: passes ? "pass" : "fail",
      detail: passes ? "Dish is vegan-friendly" : "Dish contains animal products"
    });
  }
  
  if (preferences.gluten_free) {
    const passes = (food.gluten_free === true);
    checklistItems.push({
      label: passes ? "Gluten-Free Match" : "Contains Gluten",
      status: passes ? "pass" : "fail",
      detail: passes ? "Dish is prepared without wheat or gluten" : "Dish contains wheat or gluten ingredients"
    });
  }
  
  if (preferences.jain) {
    const passes = (food.jain === true);
    checklistItems.push({
      label: passes ? "Jain Match" : "Non-Jain",
      status: passes ? "pass" : "fail",
      detail: passes ? "Dish is prepared without root vegetables, garlic, or onions" : "Dish contains root vegetables or garlic/onion"
    });
  }
  
  // 2. Budget Filter
  if (preferences.budget_max !== undefined && preferences.budget_max !== null) {
    const passes = (food.average_cost <= preferences.budget_max);
    checklistItems.push({
      label: passes ? `Budget Match: ₹${Math.round(food.average_cost)}` : `Budget Exceeded: ₹${Math.round(food.average_cost)}`,
      status: passes ? "pass" : "fail",
      detail: passes ? `Within your ₹${preferences.budget_max} limit` : `Exceeds your ₹${preferences.budget_max} limit`
    });
  }
  
  // 3. Spice Level Filter
  if (preferences.spice_preference !== undefined && preferences.spice_preference !== null) {
    const passes = (food.spice_level <= preferences.spice_preference);
    checklistItems.push({
      label: passes ? `Spice Level: ${food.spice_level}/5` : `Too Spicy: ${food.spice_level}/5`,
      status: passes ? "pass" : "fail",
      detail: passes ? `Within your preference (Limit: ${preferences.spice_preference}/5)` : `Exceeds your preference (Limit: ${preferences.spice_preference}/5)`
    });
  }
  
  // 4. Allergies Filter
  if (preferences.allergies && preferences.allergies.length > 0) {
    const ALLERGEN_SYNONYMS = {
      "dairy": ["milk", "cheese", "butter", "cream", "ghee", "paneer", "curd", "yogurt", "lactose"],
      "gluten": ["wheat", "flour", "maida", "bread", "pasta", "noodles", "seitan", "rye", "barley"],
      "nuts": ["peanut", "almond", "cashew", "walnut", "pistachio", "hazelnut", "nut"],
      "egg": ["egg", "eggs", "mayonnaise", "omelette"],
      "soy": ["soy", "soya", "tofu", "tempeh", "edamame"],
      "seafood": ["fish", "prawn", "shrimp", "crab", "lobster", "squid", "tuna", "salmon", "anchovy"],
      "shellfish": ["crab", "lobster", "shrimp", "prawn", "clam", "mussel", "oyster"],
      "sesame": ["sesame", "tahini", "til"],
      "mustard": ["mustard", "rai"],
      "sulphites": ["sulphite", "sulfite", "wine", "vinegar"],
    };
    
    preferences.allergies.forEach(allergen => {
      const allergenClean = allergen.trim().toLowerCase();
      if (!allergenClean) return;
      
      const expanded = new Set([allergenClean]);
      for (const [canonical, synonyms] of Object.entries(ALLERGEN_SYNONYMS)) {
        if (allergenClean.includes(canonical) || canonical.includes(allergenClean) || synonyms.some(s => allergenClean.includes(s) || s.includes(allergenClean))) {
          expanded.add(canonical);
          synonyms.forEach(s => expanded.add(s));
        }
      }
      
      const foodAllergens = (food.allergens || []).map(a => a.toLowerCase());
      const foodIngredients = (food.ingredients || []).map(i => i.toLowerCase());
      
      let hasAllergen = false;
      for (const exp of expanded) {
        if (foodAllergens.some(a => a.includes(exp) || exp.includes(a)) || 
            foodIngredients.some(i => i.includes(exp) || exp.includes(i))) {
          hasAllergen = true;
          break;
        }
      }
      
      checklistItems.push({
        label: hasAllergen ? `Contains Allergen: ${allergenClean}` : `Safe from: ${allergenClean}`,
        status: hasAllergen ? "fail" : "pass",
        detail: hasAllergen ? `Ingredients or allergens list contains elements related to ${allergenClean}` : `No ingredients matching ${allergenClean} detected`
      });
    });
  }
  
  // 5. Health Goal Filter
  if (preferences.health_goal && preferences.health_goal !== "none") {
    let passes = false;
    let label = "";
    let detail = "";
    
    if (preferences.health_goal === "weight_loss") {
      passes = (food.calories <= 450);
      label = passes ? `Weight Loss: ${Math.round(food.calories)} kcal` : `Weight Loss: ${Math.round(food.calories)} kcal`;
      detail = passes ? "Low Calorie (Target: <= 450 kcal)" : "Higher Calorie (Target: <= 450 kcal)";
    } else if (preferences.health_goal === "muscle_gain") {
      passes = (food.protein >= 20);
      label = passes ? `Muscle Gain: ${food.protein}g protein` : `Muscle Gain: ${food.protein}g protein`;
      detail = passes ? "High Protein (Target: >= 20g)" : "Lower Protein (Target: >= 20g)";
    } else if (preferences.health_goal === "diabetic_friendly") {
      passes = (food.carbs <= 35);
      label = passes ? `Diabetic Friendly: ${food.carbs}g carbs` : `Diabetic Friendly: ${food.carbs}g carbs`;
      detail = passes ? "Low Carb (Target: <= 35g)" : "Higher Carb (Target: <= 35g)";
    } else if (preferences.health_goal === "heart_healthy") {
      passes = (food.fat <= 10);
      label = passes ? `Heart Healthy: ${food.fat}g fat` : `Heart Healthy: ${food.fat}g fat`;
      detail = passes ? "Low Fat (Target: <= 10g)" : "Higher Fat (Target: <= 10g)";
    }
    
    if (label) {
      checklistItems.push({
        label: label,
        status: passes ? "pass" : "fail",
        detail: detail
      });
    }
  }
  
  // Build Checklist HTML
  let checklistHTML = "";
  if (checklistItems.length > 0) {
    checklistHTML = `
      <div class="match-checklist-block">
        <h4>Preference Match Checklist</h4>
        <div class="match-checklist">
          ${checklistItems.map(item => {
            const icon = item.status === "pass" ? "check-circle" : "alert-triangle";
            const itemClass = item.status === "pass" ? "match-pass" : "match-fail";
            return `
              <div class="checklist-item ${itemClass}">
                <div class="checklist-item-header">
                  <i data-lucide="${icon}" class="icon-${item.status}"></i>
                  <span class="checklist-item-label">${escapeHTML(item.label)}</span>
                </div>
                <p class="checklist-item-detail">${escapeHTML(item.detail)}</p>
              </div>
            `;
          }).join("")}
        </div>
      </div>
    `;
  } else {
    checklistHTML = `
      <div class="match-checklist-block">
        <h4>Preference Match Checklist</h4>
        <div class="checklist-item match-info">
          <div class="checklist-item-header">
            <i data-lucide="info" class="icon-info"></i>
            <span class="checklist-item-label">No active preferences</span>
          </div>
          <p class="checklist-item-detail">Adjust options in the sidebar to customize suggestions.</p>
        </div>
      </div>
    `;
  }
  
  // Ingredients list items
  const ingredientsHTML = (food.ingredients || [])
    .map(ing => `<span class="tag-item">${escapeHTML(ing)}</span>`)
    .join("");
    
  // Allergens list items
  const allergensHTML = (food.allergens || []).length > 0
    ? (food.allergens || []).map(all => `<span class="tag-item allergen-warning">${escapeHTML(all)}</span>`).join("")
    : `<span class="helper-text">None</span>`;
    
  // Tags
  const tagsHTML = (food.tags || [])
    .map(tag => `<span class="badge cuisine">${escapeHTML(tag)}</span>`)
    .join("");
    
  contentEl.innerHTML = `
    <div class="modal-title-area">
      <div class="modal-title-header">
        <h3 class="modal-title">${escapeHTML(food.name)}</h3>
        <span class="modal-cost">₹${Math.round(food.average_cost)}</span>
      </div>
      <div class="food-tags" style="margin-top: 8px;">
        <span class="badge cuisine">${escapeHTML(food.cuisine)}</span>
        <span class="badge category">${escapeHTML(food.category)}</span>
        ${food.vegetarian ? '<span class="badge vegetarian">Vegetarian</span>' : ''}
        ${food.vegan ? '<span class="badge vegan">Vegan</span>' : ''}
        ${food.jain ? '<span class="badge jain">Jain</span>' : ''}
        ${food.gluten_free ? '<span class="badge gluten-free">Gluten-Free</span>' : ''}
      </div>
    </div>
    
    <p class="modal-description">${escapeHTML(food.description || "")}</p>
    
    ${checklistHTML}
    
    <div class="grid-details">
      <div class="detail-block">
        <h4>Preparation Time</h4>
        <p>${food.preparation_time || 0} minutes</p>
      </div>
      <div class="detail-block">
        <h4>Serving Size</h4>
        <p>${escapeHTML(food.serving_size || "1 serving")}</p>
      </div>
    </div>
    
    <div class="list-block">
      <h4>Nutrition Information</h4>
      <div class="nutrition-grid">
        <div class="nutri-item">
          <div class="nutri-val">${Math.round(food.calories || 0)}</div>
          <div class="nutri-lbl">Kcal</div>
        </div>
        <div class="nutri-item">
          <div class="nutri-val">${food.protein || 0}g</div>
          <div class="nutri-lbl">Protein</div>
        </div>
        <div class="nutri-item">
          <div class="nutri-val">${food.carbs || 0}g</div>
          <div class="nutri-lbl">Carbs</div>
        </div>
        <div class="nutri-item">
          <div class="nutri-val">${food.fat || 0}g</div>
          <div class="nutri-lbl">Fat</div>
        </div>
      </div>
    </div>
    
    <div class="list-block">
      <h4><i data-lucide="shopping-bag" class="icon-accent" style="width: 14px; height: 14px;"></i> Key Ingredients</h4>
      <div class="ingredients-tags">
        ${ingredientsHTML || '<span class="helper-text">Not listed</span>'}
      </div>
    </div>
    
    <div class="list-block">
      <h4><i data-lucide="alert-triangle" class="icon-accent" style="width: 14px; height: 14px;"></i> Allergens Warning</h4>
      <div class="allergens-tags">
        ${allergensHTML}
      </div>
    </div>
    
    <div class="list-block">
      <h4>Tags</h4>
      <div class="food-tags">
        ${tagsHTML}
      </div>
    </div>
  `;
  
  modal.classList.add("active");
  if (window.lucide) {
    window.lucide.createIcons();
  }
}

function closeModal() {
  const modal = document.getElementById("detail-modal");
  modal.classList.remove("active");
}
