import { useState } from "react";
import "./App.css";

function App() {
  const [language, setLanguage] = useState("mr");
  const [question, setQuestion] = useState("");

  const languages = [
    { code: "mr", label: "मराठी", english: "Marathi" },
    { code: "hi", label: "हिन्दी", english: "Hindi" },
  ];

  return (
    <div className="app">
      <nav className="navbar">
        <div className="brand">
          <div className="brand-icon">न्य</div>
          <div>
            <h2>NyayVaani</h2>
            <span>JUSTICE IN YOUR LANGUAGE</span>
          </div>
        </div>

        <div className="nav-right">
          <span className="nav-status">● Voice-first legal assistant</span>
          <button className="nav-language">EN / IN</button>
        </div>
      </nav>

      <main className="hero">
        <div className="hero-content">
          <div className="eyebrow">
            <span>✦</span> LEGAL SUPPORT, MADE SIMPLE
          </div>

          <h1>
            Your court case.
            <br />
            <span>In your language.</span>
          </h1>

          <p className="hero-description">
            Understand your court orders without complicated
            legal language. Speak naturally, listen and
            understand with NyayVaani.
          </p>

          <div className="language-section">
            <p className="section-label">CHOOSE YOUR LANGUAGE</p>

            <div className="language-options">
              {languages.map((item) => (
                <button
                  key={item.code}
                  className={`language-card ${
                    language === item.code ? "active" : ""
                  }`}
                  onClick={() => setLanguage(item.code)}
                >
                  <span className="language-check">
                    {language === item.code ? "✓" : ""}
                  </span>
                  <strong>{item.label}</strong>
                  <small>{item.english}</small>
                </button>
              ))}
            </div>
          </div>

          <div className="voice-section">
            <button className="mic-button" aria-label="Start voice input">
              <span>🎙</span>
            </button>

            <p className="mic-title">Talk to NyayVaani</p>
            <p className="mic-subtitle">
              Tap the microphone to start your conversation
            </p>
          </div>

          <div className="input-section">
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={
                language === "mr"
                  ? "तुमचा प्रश्न येथे लिहा..."
                  : "अपना सवाल यहां लिखें..."
              }
            />
            <button
              className="send-button"
              onClick={() => {
                if (question.trim()) {
                  alert("Your question: " + question);
                }
              }}
            >
              Send ↗️
            </button>
          </div>

          <div className="privacy-note">
            <span>🔒</span> Your documents and conversations are treated
            with care.
          </div>
        </div>

        <aside className="hero-side">
          <div className="visual-card">
            <div className="visual-top">
              <span>NYAYVAANI ASSISTANT</span>
              <span className="online-dot">● ONLINE</span>
            </div>

            <div className="orb">
              <div className="orb-inner">न्याय</div>
            </div>

            <div className="waveform">
              {[20, 35, 50, 28, 65, 42, 75, 35, 55, 25, 45, 65, 30].map(
                (height, i) => (
                  <span key={i} style={{ height: `${height}px` }} />
                )
              )}
            </div>

            <h3>Here to help you understand.</h3>
            <p>Simple explanations. Clear answers. Your language.</p>

            <div className="visual-footer">
              <span>✦</span> VOICE-POWERED LEGAL ASSISTANCE
            </div>
          </div>

          <div className="feature-strip">
            <div>
              <span>◉</span>
              <p>Voice first</p>
            </div>
            <div>
              <span>文</span>
              <p>Two languages</p>
            </div>
            <div>
              <span>▤</span>
              <p>PDF explanation</p>
            </div>
          </div>
        </aside>
      </main>

      <footer>
        <span>©️ 2026 NyayVaani</span>
        <span>Making justice easier to understand.</span>
        <span>Built with purpose ♥️</span>
      </footer>
    </div>
  );
}

export default App;