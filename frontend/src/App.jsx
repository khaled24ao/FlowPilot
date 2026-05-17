import React, { useState, useEffect, useRef } from "react";

function App() {
  const [task, setTask] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [status, setStatus] = useState("idle"); // idle | running | success | failed
  const [steps, setSteps] = useState([]);
  const [currentStep, setCurrentStep] = useState(null);
  const [screenshot, setScreenshot] = useState(null);
  const [currentUrl, setCurrentUrl] = useState("");
  const [currentTitle, setCurrentTitle] = useState("");
  const [logs, setLogs] = useState([]);
  const [resultSummary, setResultSummary] = useState("");
  const [showResultModal, setShowResultModal] = useState(false);

  const socketRef = useRef(null);
  const logEndRef = useRef(null);

  // Automatically scroll console log container to bottom
  useEffect(() => {
    if (logEndRef.current) {
      logEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [logs]);

  // Load API key from localStorage if saved
  useEffect(() => {
    const savedKey = localStorage.getItem("orbit_groq_api_key");
    if (savedKey) {
      setApiKey(savedKey);
    }
  }, []);

  const saveApiKey = (key) => {
    setApiKey(key);
    localStorage.setItem("orbit_groq_api_key", key);
  };

  const addLog = (msg) => {
    const time = new Date().toLocaleTimeString();
    setLogs((prev) => [...prev, `[${time}] ${msg}`]);
  };

  const startAgentTask = () => {
    if (!task.trim()) {
      alert("Please enter a task for the browser agent.");
      return;
    }

    // Reset past task states
    setStatus("running");
    setSteps([]);
    setCurrentStep(null);
    setScreenshot(null);
    setCurrentUrl("");
    setCurrentTitle("");
    setLogs([]);
    setResultSummary("");
    setShowResultModal(false);

    addLog("Connecting to OrbitAI Automation Server...");

    // Open WebSocket
    const wsUrl = `ws://${window.location.hostname}:8000/ws`;
    const socket = new WebSocket(wsUrl);
    socketRef.current = socket;

    socket.onopen = () => {
      addLog("Connected to backend server.");
      // Send task details
      socket.send(JSON.stringify({
        task: task,
        apiKey: apiKey
      }));
    };

    socket.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        
        switch (data.type) {
          case "log":
            addLog(data.message);
            break;

          case "state":
            setCurrentUrl(data.url);
            setCurrentTitle(data.title);
            if (data.screenshot) {
              setScreenshot(`data:image/jpeg;base64,${data.screenshot}`);
            }
            break;

          case "action":
            const newActionStep = {
              step: data.step,
              thought: data.thought,
              action: data.action,
              params: data.params,
              status: "running"
            };
            setCurrentStep(newActionStep);
            setSteps((prev) => {
              // Avoid duplicates if duplicate events come through
              const filtered = prev.filter((s) => s.step !== data.step);
              return [...filtered, newActionStep];
            });
            addLog(`LLM Thought: "${data.thought}"`);
            addLog(`Executing: ${data.action.toUpperCase()} ${JSON.stringify(data.params)}`);
            break;

          case "completed":
            setStatus(data.status === "success" ? "success" : "failed");
            setResultSummary(data.summary);
            setShowResultModal(true);
            addLog(`Task completed. Status: ${data.status.toUpperCase()}. Summary: ${data.summary}`);
            
            // Mark last step in list as succeeded/failed
            setSteps((prev) => {
              if (prev.length === 0) return prev;
              const nextSteps = [...prev];
              nextSteps[nextSteps.length - 1].status = data.status === "success" ? "success" : "failed";
              return nextSteps;
            });
            break;

          case "error":
            setStatus("failed");
            setResultSummary(`Error: ${data.message}`);
            setShowResultModal(true);
            addLog(`Critical agent error: ${data.message}`);
            break;

          default:
            logger.warn("Unknown event type received", data);
        }
      } catch (err) {
        addLog(`Error parsing socket message: ${err}`);
      }
    };

    socket.onclose = (event) => {
      addLog(`Connection closed by server (Code: ${event.code}).`);
      setStatus((current) => (current === "running" ? "failed" : current));
    };

    socket.onerror = (error) => {
      addLog(`WebSocket connection error: ${error}`);
      setStatus("failed");
    };
  };

  const stopAgentTask = () => {
    if (socketRef.current) {
      addLog("Sending halt signal... Closing websocket.");
      socketRef.current.close();
      socketRef.current = null;
    }
    setStatus("failed");
    addLog("Task execution manually cancelled by user.");
  };

  return (
    <div className="app-container">
      {/* Header */}
      <header className="app-header">
        <div className="logo-container">
          <div className="logo-icon">O</div>
          <div className="logo-title">OrbitAI <span style={{ fontWeight: 300, color: "var(--accent-teal)" }}>Browser Agent</span></div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "1rem" }}>
          <div className={`badge-status ${status}`}>
            <span style={{ fontSize: "0.5rem" }}>●</span> {status}
          </div>
        </div>
      </header>

      {/* Main Workspace Dashboard */}
      <main className="dashboard-grid">
        {/* Left Control Panel / Action List */}
        <section className="control-sidebar">
          
          {/* Inputs Section */}
          <div className="config-section">
            <div className="input-group">
              <label className="input-label">Groq API Key (Optional if set in .env)</label>
              <input 
                type="password"
                className="text-input"
                placeholder="gsk_..."
                value={apiKey}
                onChange={(e) => saveApiKey(e.target.value)}
                disabled={status === "running"}
              />
            </div>

            <div className="input-group">
              <label className="input-label">Describe your Browser Task</label>
              <textarea 
                className="text-input textarea-input"
                placeholder="e.g. Go to duckduckgo.com, search for FastAPI documentation, click the first link, and verify its key features."
                value={task}
                onChange={(e) => setTask(e.target.value)}
                disabled={status === "running"}
              />
            </div>

            {status === "running" ? (
              <button className="btn-stop" onClick={stopAgentTask}>
                ⏹️ Halt Task Execution
              </button>
            ) : (
              <button className="btn-primary" onClick={startAgentTask}>
                🚀 Launch Browser Agent
              </button>
            )}
          </div>

          {/* Steps & Logs Section */}
          <div className="history-section">
            <h2 className="section-title">
              <span>Execution Steps History</span>
              {steps.length > 0 && <span style={{ color: "var(--text-muted)", fontSize: "0.75rem" }}>{steps.length} Actions</span>}
            </h2>

            {steps.length === 0 ? (
              <div style={{ color: "var(--text-muted)", fontSize: "0.85rem", textAlign: "center", padding: "2rem 0" }}>
                Launch a task to see real-time reasoning and actions.
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
                {steps.map((s, idx) => (
                  <div key={idx} className={`step-card ${idx === steps.length - 1 ? 'active' : ''}`}>
                    <span className="step-badge">Step {s.step}</span>
                    <div className="step-thought">{s.thought}</div>
                    
                    <div className="step-action-desc">
                      <span className={`action-pill ${s.action}`}>{s.action}</span>
                      <code style={{ fontSize: "0.75rem", wordBreak: "break-all" }}>
                        {JSON.stringify(s.params)}
                      </code>
                    </div>

                    {idx === steps.length - 1 && status === "running" ? (
                      <div className="step-result" style={{ color: "var(--accent-teal)" }}>
                        ⌛ Executing in Playwright...
                      </div>
                    ) : (
                      <div className="step-result">
                        {idx === steps.length - 1 && status === "success" ? (
                          <span className="result-success">✓ Succeeded</span>
                        ) : idx === steps.length - 1 && status === "failed" ? (
                          <span className="result-failed">✗ Failed</span>
                        ) : (
                          <span className="result-success">✓ Succeeded</span>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Log Stream Console Footer */}
          <div style={{ padding: "0 1.25rem 1.25rem 1.25rem" }}>
            <h3 className="section-title" style={{ marginBottom: "0.5rem" }}>Live Server Stream</h3>
            <div className="console-panel">
              {logs.length === 0 ? (
                <div style={{ color: "var(--text-muted)" }}>Logs will stream here in real time...</div>
              ) : (
                logs.map((l, idx) => (
                  <div key={idx} className="console-log-row">{l}</div>
                ))
              )}
              <div ref={logEndRef} />
            </div>
          </div>

        </section>

        {/* Right Section - Live Mockup Viewport */}
        <section className="viewport-panel">
          <div className="browser-mockup">
            {/* Browser frame decoration */}
            <div className="browser-header-bar">
              <div className="browser-dots">
                <span className="browser-dot red"></span>
                <span className="browser-dot yellow"></span>
                <span className="browser-dot green"></span>
              </div>
              <div className="browser-address-bar">
                {currentUrl || "about:blank"}
              </div>
            </div>

            {/* Screen capture display */}
            <div className="browser-content">
              {screenshot ? (
                <img src={screenshot} alt="Live browser view" className="live-screenshot" />
              ) : (
                <div className="screenshot-placeholder">
                  <div className="placeholder-pulse">🌐</div>
                  <div style={{ fontSize: "0.85rem", fontWeight: 500 }}>
                    {status === "running" ? "Awaiting first frame..." : "Viewport is idle."}
                  </div>
                </div>
              )}

              {/* Floating current action label */}
              {status === "running" && currentStep && (
                <div className="floating-action-indicator">
                  <span style={{ animation: "pulse-border 1.5s infinite", borderRadius: "50%", width: "8px", height: "8px", background: "var(--accent-teal)", display: "inline-block" }}></span>
                  <span>Agent Action: <strong>{currentStep.action.toUpperCase()}</strong></span>
                </div>
              )}
            </div>
          </div>
        </section>
      </main>

      {/* Completion Dialog Modal overlay */}
      {showResultModal && (
        <div className="overlay-dialog">
          <div className={`dialog-card ${status}`}>
            <h2 className="dialog-title">
              {status === "success" ? "🎉 Task Successfully Completed" : "❌ Task Execution Failed"}
            </h2>
            <div className="dialog-body">
              <p style={{ fontWeight: 600, color: "var(--text-primary)", marginBottom: "0.5rem" }}>
                Summary of Agent Results:
              </p>
              <div style={{ background: "var(--bg-primary)", padding: "1rem", borderRadius: "0.5rem", fontFamily: "inherit", fontSize: "0.85rem", whiteSpace: "pre-line", border: "1px solid var(--border-glass)" }}>
                {resultSummary}
              </div>
            </div>
            <button className="dialog-close-btn" onClick={() => setShowResultModal(false)}>
              Acknowledge and Close
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
