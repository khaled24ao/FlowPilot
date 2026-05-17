# OrbitAI: Production-Style Browser Automation Agent MVP

OrbitAI is a high-performance, visual, and highly interactive **Browser Automation Agent MVP** designed to carry out complex multi-step web tasks autonomously. It uses a **Python/FastAPI** backend that orchestrates **Playwright** browser actions guided by **Groq LLM** intelligence, and communicates in real-time with a gorgeous **Vite-React** frontend using **WebSockets**.

![OrbitAI Live Dashboard Preview](Screenshot.jpeg)

---

## 🚀 Key Features

* **Real-time Live Stream**: Watch the browser viewport update in real-time through low-latency screenshots sent over WebSockets.
* **Structured Action JSON Execution**: Enforces exact JSON parameters via Pydantic model validation on top of the Groq API (JSON Mode) for ultimate reliability.
* **Anti-Looping Engine**: Built-in state trackers detect repetitive action-selector pairings or zero-page changes and dynamically inject severe warnings to redirect the LLM.
* **Element Extraction & Highlighting**: Page state analyser computes highly-precise, bot-resistant element CSS selectors and highlights the element in the browser viewport before interacting with it (great visual feedback!).
* **Sleek, Premium Design**: Features glassmorphism, responsive split panels, interactive action tree, styled console loggers, and Outfit/Jakarta typography.

---

## 🛠️ Architecture & Runtime Loop

```mermaid
sequenceDiagram
    participant User
    participant Frontend (React)
    participant Backend (FastAPI)
    participant Agent (Groq)
    participant Browser (Playwright)

    User->>Frontend: Enter Task & API Key -> Click "Launch"
    Frontend->>Backend: Open WebSocket Connection
    Backend->>Browser: Start Playwright Chromium Context
    loop Every Step (Max 15)
        Backend->>Browser: Capture Page state (URL, Title, Elements, Screenshot)
        Browser-->>Backend: Returns state & JPEG Base64
        Backend->>Frontend: Stream live Screenshot & State
        Backend->>Agent: Construct prompt with History + Elements + Goals
        Agent-->>Backend: Returns Structured JSON Action (thought, action, params)
        Backend->>Frontend: Stream thought & action details
        alt action == 'complete'
            Backend->>Frontend: Send complete event with final summary
        else action == 'fail'
            Backend->>Frontend: Send failure event with reason
        else action is normal (click, type, navigate, scroll)
            Backend->>Browser: Execute action (with visual outline highlights)
        end
    end
    Backend->>Browser: Gracefully close browser instance
```

### Supported Actions List
The agent interprets, generates, and validates these exact JSON actions:
1. `navigate`: `{ "url": "..." }`
2. `click`: `{ "selector": "..." }`
3. `type`: `{ "selector": "...", "text": "..." }`
4. `press`: `{ "key": "..." }` (e.g. `Enter`, `Tab`, `ArrowDown`)
5. `scroll`: `{ "direction": "down" | "up" }`
6. `wait`: `{ "seconds": ... }`
7. `complete`: `{ "summary": "..." }`
8. `fail`: `{ "reason": "..." }`

---

## 📦 Directory Structure

```
d:/protofolio/19/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py            # FastAPI WebSocket & connection router
│   │   ├── config.py          # Configuration loading using Pydantic Settings
│   │   ├── schema.py          # Browser actions, state, and event schemas
│   │   ├── browser.py         # Advanced Playwright control & element highlights
│   │   └── agent.py           # Core execution loop, anti-looping rules, & prompting
│   ├── requirements.txt       # Python dependencies
│   └── .env                   # Configuration file (Groq key, browser parameters)
├── frontend/                  # React + Vite Client
│   ├── src/
│   │   ├── App.jsx            # Dynamic state controller & socket connection
│   │   ├── index.css          # Premium Vanila CSS style definition
│   │   └── main.jsx
│   ├── index.html
│   └── package.json
├── run.bat                    # One-click dual-startup script
└── README.md                  # This documentation
```

---

## ⚙️ Quick Start Setup

### Prerequisites
1. **Python**: Python 3.10+ installed and available on your PATH.
2. **NodeJS**: NodeJS 18+ installed and available on your PATH.
3. **Groq API Key**: A valid key from the [Groq Console](https://console.groq.com/).

### Setup Environment
1. Add your Groq API Key to [backend/.env](file:///d:/protofolio/19/backend/.env):
   ```env
   GROQ_API_KEY=gsk_your_actual_key_here
   ```
   *Note: If you don't save it here, you can input it securely inside the frontend UI at runtime.*

2. Double click the [run.bat](file:///d:/protofolio/19/run.bat) file at the root of the workspace.
   This script will:
   * Launch the FastAPI backend on port `8000`.
   * Start the React frontend server on port `5173`.
   * Automatically open the application in your browser at `http://localhost:5173`.

---

## 🛡️ Anti-Looping & Error Handling

1. **Repetitive Action Alert**: If the LLM generates the exact same `action` on the exact same `selector` three times continuously, the system flags it as stuck and injects a dynamic warning context asking it to choose a different approach.
2. **Element Selection Recovery**: If a selector generated by the LLM is not clickable or no longer visible due to dynamic page rendering, Playwright catches the error and relays it to the LLM agent as a "failed" action. The agent will adapt, scroll, or re-examine elements on the next step.
3. **Graceful Processes Disposal**: The system uses Python `try...finally` resource management blocks inside FastAPI connection hooks. This guarantees that if a user cancels the task or closes their browser tab, all background Playwright Chrome subprocesses are terminated immediately.
