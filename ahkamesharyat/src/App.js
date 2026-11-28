import { useState, useRef, useEffect } from "react";
import "./App.css";

const content = {
  en: {
    title: "AhkameSharyat",
    tagline: "Islamic rulings — simple, authentic, reliable",
    greeting: "Assalamu Alaikum! I am AhkameSharyat. You can ask me any Islamic question.",
    placeholder: "Write your question...",
    send: "Send",
    quickLabel: "Common Questions",
    sourcesLabel: "Original passages from Bahar-e-Shariat",
    aiLabel: "AI-generated summary, verify with the passages above",
    disclaimer: "This is a search tool over Bahar-e-Shariat, not a fatwa. For your own situation, ask a qualified mufti.",
    copied: "Copied!",
    questions: [
      "How to make intention for prayer?",
      "What is the method of Wuzu?",
      "When does Zakat become obligatory?",
      "What breaks the fast?",
    ],
  },
  ur: {
    title: "احکامِ شریعت",
    tagline: "اسلامی مسائل — آسان، صحیح، مستند",
    greeting: "السلام علیکم! میں احکامِ شریعت ہوں۔ آپ مجھ سے اسلامی مسائل پوچھ سکتے ہیں۔",
    placeholder: "اپنا سوال لکھیں...",
    send: "بھیجیں",
    quickLabel: "عام سوالات",
    sourcesLabel: "بہارِ شریعت کی اصل عبارات",
    aiLabel: "اے آئی کا خلاصہ، اوپر دی گئی عبارات سے تصدیق کریں",
    disclaimer: "یہ بہارِ شریعت میں تلاش کا ذریعہ ہے، فتویٰ نہیں۔ اپنے معاملے کے لیے مستند مفتی سے رجوع کریں۔",
    copied: "کاپی ہوگیا!",
    questions: [
      "نماز کی نیت کیسے کریں؟",
      "وضو کا طریقہ بتائیں",
      "زکوٰۃ کب فرض ہوتی ہے؟",
      "روزہ توڑنے سے کیا ہوتا ہے؟",
    ],
  },
};

function QuranBookLoader({ lang }) {
  return (
    <div className="book-loader">
      <div className="book">
        <div className="book-cover left-cover"></div>
        <div className="book-cover right-cover"></div>
        <div className="page page1"></div>
        <div className="page page2"></div>
        <div className="page page3"></div>
        <div className="spine"></div>
      </div>
      <p className="book-text">
        {lang === "ur" ? "جواب تلاش ہو رہا ہے..." : "Searching for answer..."}
      </p>
    </div>
  );
}

// Sleek Golden Outline Logo
function LogoSVG() {
  return (
    <svg width="55" height="55" viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg" className="app-logo">
      <defs>
        <linearGradient id="goldGradient" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#bf953f" />
          <stop offset="25%" stopColor="#fcf6ba" />
          <stop offset="50%" stopColor="#b38728" />
          <stop offset="75%" stopColor="#fbf5b7" />
          <stop offset="100%" stopColor="#aa771c" />
        </linearGradient>
      </defs>
      {/* Left Page Outline */}
      <path 
        d="M 50,75 C 38,72 22,72 12,76 L 12,31 C 22,27 38,27 50,30" 
        fill="none" 
        stroke="url(#goldGradient)" 
        strokeWidth="4.5" 
        strokeLinecap="round" 
        strokeLinejoin="round"
      />
      {/* Right Page Outline */}
      <path 
        d="M 50,75 C 62,72 78,72 88,76 L 88,31 C 78,27 62,27 50,30" 
        fill="none" 
        stroke="url(#goldGradient)" 
        strokeWidth="4.5" 
        strokeLinecap="round" 
        strokeLinejoin="round"
      />
      {/* Bottom Pages Thickness Effect */}
      <path 
        d="M 12,76 C 22,80 38,80 50,77 C 62,80 78,80 88,76" 
        fill="none" 
        stroke="url(#goldGradient)" 
        strokeWidth="2.5" 
        strokeLinecap="round"
      />
      {/* Center Divider Line */}
      <line 
        x1="50" y1="30" x2="50" y2="77" 
        stroke="url(#goldGradient)" 
        strokeWidth="3.5" 
        strokeLinecap="round"
      />
    </svg>
  );
}

function App() {
  const [lang, setLang] = useState("ur");
  const [darkMode, setDarkMode] = useState(true);
  const [messages, setMessages] = useState([
    { role: "bot", text: content.ur.greeting, sources: [] },
  ]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [copiedIdx, setCopiedIdx] = useState(null);
  const chatBoxRef = useRef(null);
  const recognitionRef = useRef(null);

  const t = content[lang];

  // Theme Sync Management
  useEffect(() => {
    document.body.setAttribute("data-theme", darkMode ? "dark" : "light");
    if (darkMode) {
      document.body.className = "dark-mode";
    } else {
      document.body.className = "light-mode";
    }
  }, [darkMode]);

  // Auto Scroll Behavior
  useEffect(() => {
    if (chatBoxRef.current) {
      chatBoxRef.current.scrollTop = chatBoxRef.current.scrollHeight;
    }
  }, [messages]);

  const toggleLang = () => {
    const newLang = lang === "ur" ? "en" : "ur";
    setLang(newLang);
    setMessages([{ role: "bot", text: content[newLang].greeting, sources: [] }]);
    setInput("");
  };

  const toggleTheme = () => setDarkMode(!darkMode);

  const copyText = (text, idx) => {
    navigator.clipboard.writeText(text).then(() => {
      setCopiedIdx(idx);
      setTimeout(() => setCopiedIdx(null), 2000);
    });
  };

  // Optimized Voice Assistant with Auto-Send and Proper Reset
  const startListening = () => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      alert("Tumhara browser microphone support nahi karta. Chrome use karo.");
      return;
    }
    
    const recognition = new SpeechRecognition();
    recognition.lang = lang === "ur" ? "ur-PK" : "en-US";
    recognition.interimResults = false; 
    recognition.continuous = false;
    
    recognition.onstart = () => setIsListening(true);
    
    recognition.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      if (transcript.trim()) {
        setInput(transcript);
        sendMessage(transcript);
      }
    };
    
    recognition.onend = () => {
      setIsListening(false);
      recognitionRef.current = null;
    };
    
    recognition.onerror = (event) => {
      console.error("Speech Recognition Error:", event.error);
      setIsListening(false);
    };
    
    recognitionRef.current = recognition;
    recognition.start();
  };

  const stopListening = () => {
    if (recognitionRef.current) {
      recognitionRef.current.stop();
    }
    setIsListening(false);
  };

  const sendMessage = async (text) => {
    if (!text.trim() || isLoading) return;
    const userMessage = { role: "user", text, sources: [] };
    const updatedMessages = [...messages, userMessage];
    setMessages([...updatedMessages, { role: "bot", text: "", sources: [], loading: true }]);
    setInput("");
    setIsLoading(true);

    try {
      const response = await fetch("http://127.0.0.1:8000/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ 
          message: text, 
          language: lang,
          history: messages // FIXED: Pichli conversations ab backend ko as history send ho rahi hain context bachane ke liye
        }),
      });

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let fullText = "";
      let sources = [];
      let mode = "answer";
      let started = false;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const chunk = decoder.decode(value, { stream: true });
        const lines = chunk.split("\n");
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const jsonStr = line.slice(6).trim();
          if (!jsonStr) continue;
          try {
            const parsed = JSON.parse(jsonStr);
            if (parsed.type === "sources") {
              sources = parsed.sources;
              mode = parsed.mode || "answer";
              setMessages([...updatedMessages, { role: "bot", text: "", sources, mode, loading: false }]);
              started = true;
            } else if (parsed.type === "text") {
              fullText += parsed.content;
              if (started) {
                setMessages([...updatedMessages, { role: "bot", text: fullText, sources, mode, loading: false }]);
              }
            } else if (parsed.type === "done") {
              setIsLoading(false);
            }
          } catch (e) {}
        }
      }
    } catch (error) {
      setMessages([
        ...updatedMessages,
        {
          role: "bot",
          text: lang === "ur" ? "معذرت، کوئی مسئلہ ہوا۔ دوبارہ کوشش کریں۔" : "Sorry, something went wrong. Please try again.",
          sources: [],
          loading: false,
        },
      ]);
      setIsLoading(false);
    }
  };

  return (
    <div className={`app ${lang === "ur" ? "rtl" : "ltr"} ${darkMode ? "dark" : "light"}`}>
      <header className="header">
        <div className="header-controls">
          <button onClick={toggleLang} className="ctrl-btn">
            {lang === "ur" ? "English" : "اردو"}
          </button>
          <button onClick={toggleTheme} className="ctrl-btn theme-btn" title="Toggle theme">
            {darkMode ? "☀️" : "🌙"}
          </button>
        </div>
        <div className="header-brand">
          <LogoSVG />
          <div>
            <h1>{t.title}</h1>
            <p className="brand-tagline">{t.tagline}</p>
          </div>
        </div>
      </header>

      <div className="chat-box" ref={chatBoxRef}>
        {messages.map((msg, i) => (
          <div key={i} className={`message ${msg.role}`}>
            {msg.loading ? (
              <QuranBookLoader lang={lang} />
            ) : (
              <>
                {msg.role === "bot" && msg.sources && msg.sources.length > 0 && (
                  <div className="sources-section">
                    <p className="sources-label">📖 {t.sourcesLabel}</p>
                    {msg.sources.map((s, idx) => (
                      <div key={idx} className="passage-card">
                        <p className="passage-head">
                          {s.volume} — {lang === "ur" ? "صفحہ" : "Page"} {s.page_range}{s.bab ? ` — ${s.bab}` : ""}
                        </p>
                        {s.text && <p className="passage-text" dir="rtl">{s.text}</p>}
                      </div>
                    ))}
                  </div>
                )}

                {msg.role === "bot" && msg.text && msg.sources && msg.sources.length > 0 && msg.mode !== "passages_only" && (
                  <p className="ai-label">{t.aiLabel}</p>
                )}

                {/* Clean HTML Text Alignment Element with Layout Direction Security */}
                <div style={{ 
                  whiteSpace: "pre-wrap", 
                  direction: lang === "ur" ? "rtl" : "ltr", 
                  textAlign: lang === "ur" ? "right" : "left",
                  unicodeBidi: "plaintext"
                }}>
                  {msg.text}
                </div>

                {msg.role === "bot" && msg.text && (
                  <button
                    className="copy-btn"
                    onClick={() => copyText(msg.text, i)}
                    title="Copy"
                  >
                    {copiedIdx === i ? t.copied : "📋"}
                  </button>
                )}

                {msg.role === "bot" && msg.sources && msg.sources.length > 0 && (
                  <p className="disclaimer">{t.disclaimer}</p>
                )}
              </>
            )}
          </div>
        ))}
      </div>

      <div className="quick-questions">
        <p className="quick-label">{t.quickLabel}</p>
        {t.questions.map((q, i) => (
          <button key={i} onClick={() => sendMessage(q)} disabled={isLoading}>
            {q}
          </button>
        ))}
      </div>

      <div className="input-area">
        <input
          type="text"
          placeholder={t.placeholder}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && sendMessage(input)}
          dir={lang === "ur" ? "rtl" : "ltr"}
          disabled={isLoading}
        />
        <button
          className={`mic-btn ${isListening ? "listening" : ""}`}
          onClick={isListening ? stopListening : startListening}
          disabled={isLoading}
          title={isListening ? "Stop" : "Mic"}
        >
          {isListening ? "⏹" : "🎙"}
        </button>
        <button onClick={() => sendMessage(input)} disabled={isLoading}>
          {t.send}
        </button>
      </div>
    </div>
  );
}

export default App;