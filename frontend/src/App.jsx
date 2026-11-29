import { useEffect, useRef, useState } from "react";
import "./App.css";

function App() {
  const [language, setLanguage] = useState("mr");
  const [hasStarted, setHasStarted] = useState(false);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [matches, setMatches] = useState([]);
  const [confirmedCase, setConfirmedCase] = useState(null);
  const [isSearching, setIsSearching] = useState(false);
  const [isConfirming, setIsConfirming] = useState(false);
  const [error, setError] = useState("");
  const [selectedFile, setSelectedFile] = useState(null);
  const [pages, setPages] = useState([]);
  const [documentInfo, setDocumentInfo] = useState(null);
  const [explanations, setExplanations] = useState([]);
  const [hearingDates, setHearingDates] = useState([]);
  const [isUploading, setIsUploading] = useState(false);
  const [isExplaining, setIsExplaining] = useState(false);
  const [pdfMessage, setPdfMessage] = useState("");
  const [pdfPreviewUrl, setPdfPreviewUrl] = useState("");

  useEffect(() => {
    if (!selectedFile) {
      setPdfPreviewUrl("");
      return;
    }

    const previewUrl = URL.createObjectURL(selectedFile);
    setPdfPreviewUrl(previewUrl);

    return () => URL.revokeObjectURL(previewUrl);
  }, [selectedFile]);

  const questionInputRef = useRef(null);
  const fileInputRef = useRef(null);
  const recognitionRef = useRef(null);
  const marathiAudioContextRef = useRef(null);
  const marathiAudioSourceRef = useRef(null);
  const marathiPlaybackIdRef = useRef(0);
  const [isListening, setIsListening] = useState(false);

  const languages = [
    { code: "mr", label: "मराठी", english: "Marathi" },
    { code: "hi", label: "हिन्दी", english: "Hindi" },
  ];

  const text = {
    mr: {
      welcome: "नमस्कार! मी न्यायवाणी आहे. तुमच्या कोर्ट केसची माहिती मिळवण्यासाठी तुमचे नाव किंवा केस नंबर सांगा.",
      placeholder: "तुमचे नाव किंवा केस नंबर लिहा...",
      send: "पाठवा",
      searching: "तुमची केस शोधत आहे...",
      noMatch: "माफ करा, या माहितीसाठी कोणतीही डेमो केस सापडली नाही. कृपया तुमचा केस नंबर किंवा अर्जदाराचे नाव सांगा.",
      found: "मला खालील डेमो केस सापडली आहे. ही तुमची केस आहे का?",
      yes: "हो, ही माझी केस आहे",
      no: "नाही, ही माझी केस नाही",
      declined: "ठीक आहे. कृपया योग्य केस नंबर किंवा नाव पुन्हा सांगा.",
      status: "केसची स्थिती",
      hearing: "पुढील सुनावणी",
      order: "शेवटचा आदेश",
      explanation: "सोप्या भाषेत अर्थ",
      demo: "ही फक्त डेमो माहिती आहे. वास्तविक कोर्ट रेकॉर्ड नाही.",
      listen: "ऐका",
      stop: "थांबवा",
      ask: "तुम्हाला आणखी काही विचारायचे आहे का?",
      caseNumber: "केस नंबर",
      court: "न्यायालय",
      caseType: "प्रकार",
      petitioner: "याचिकाकर्ता",
      respondent: "प्रतिवादी",
    },
    hi: {
      welcome: "नमस्ते! मैं न्यायवाणी हूँ। आपके कोर्ट केस की जानकारी पाने के लिए अपना नाम या केस नंबर बताइए।",
      placeholder: "अपना नाम या केस नंबर लिखें...",
      send: "भेजें",
      searching: "आपका केस खोज रहे हैं...",
      noMatch: "माफ कीजिए, इस जानकारी से कोई डेमो केस नहीं मिला। कृपया अपना केस नंबर या आवेदक का नाम बताइए।",
      found: "मुझे नीचे दिया गया डेमो केस मिला है। क्या यह आपका केस है?",
      yes: "हाँ, यह मेरा केस है",
      no: "नहीं, यह मेरा केस नहीं है",
      declined: "ठीक है। कृपया सही केस नंबर या नाम दोबारा बताइए।",
      status: "केस की स्थिति",
      hearing: "अगली सुनवाई",
      order: "आखिरी आदेश",
      explanation: "आसान भाषा में मतलब",
      demo: "यह केवल डेमो जानकारी है। असली कोर्ट रिकॉर्ड नहीं है।",
      listen: "सुनें",
      stop: "रोकें",
      ask: "क्या आप कुछ और पूछना चाहते हैं?",
      caseNumber: "केस नंबर",
      court: "अदालत",
      caseType: "प्रकार",
      petitioner: "याचिकाकर्ता",
      respondent: "प्रतिवादी",
    },
  };

  const currentText = text[language];

  const addMessage = (role, message) => {
    setMessages((previous) => [
      ...previous,
      { id: `${Date.now()}-${Math.random()}`, role, message },
    ]);
  };

  const speak = async (message, selectedLanguage = language) => {
    if (selectedLanguage === "mr") {
      const playbackId = ++marathiPlaybackIdRef.current;

      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
      if (marathiAudioSourceRef.current) {
        try { marathiAudioSourceRef.current.stop(); } catch {}
        marathiAudioSourceRef.current = null;
      }

      try {
        const AudioContextClass = window.AudioContext || window.webkitAudioContext;
        if (!AudioContextClass) throw new Error("Marathi audio playback is not supported.");

        if (!marathiAudioContextRef.current) {
          marathiAudioContextRef.current = new AudioContextClass();
        }

        const audioContext = marathiAudioContextRef.current;
        if (audioContext.state !== "running") await audioContext.resume();

        const sentences = (message.match(/[^?.!?]+[?.!?]?/g) || [message])
          .flatMap(sentence => {
            const parts = sentence.match(/[^,;:]+[,;:]?|[^,;:]+$/g) || [sentence];
            return parts.flatMap(part => {
              const words = part.trim().split(/\s+/);
              const chunks = [];
              let chunk = "";
              for (const word of words) {
                if (chunk && (chunk.length + word.length + 1 > 70)) {
                  chunks.push(chunk);
                  chunk = word;
                } else {
                  chunk += (chunk ? " " : "") + word;
                }
              }
              if (chunk) chunks.push(chunk);
              return chunks;
            });
          }).filter(Boolean);

        const generateBuffer = async (sentence) => {
          const response = await fetch("/api/tts/marathi", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ text: sentence }),
          });
          if (!response.ok) {
            const detail = await response.json().catch(() => ({}));
            throw new Error(detail.detail || "Marathi audio generation failed.");
          }
          return audioContext.decodeAudioData(await response.arrayBuffer());
        };

        let nextBufferPromise = generateBuffer(sentences[0]);

        for (let i = 0; i < sentences.length; i++) {
          const audioBuffer = await nextBufferPromise;
          if (playbackId !== marathiPlaybackIdRef.current) return;

          const source = audioContext.createBufferSource();
          source.buffer = audioBuffer;
          source.connect(audioContext.destination);
          marathiAudioSourceRef.current = source;

          const endedPromise = new Promise(resolve => {
            source.onended = resolve;
          });

          source.start();

          if (i + 1 < sentences.length) {
            nextBufferPromise = generateBuffer(sentences[i + 1]);
          }

          await endedPromise;
          if (playbackId !== marathiPlaybackIdRef.current) return;
        }
      } catch (error) {
        console.error("Marathi TTS error:", error);
        setError(error.message || "Marathi voice playback failed.");
      }
      return;
    }

    if (!("speechSynthesis" in window)) {
      setError("Your browser does not support voice output.");
      return;
    }

    const synth = window.speechSynthesis;
    const targetLang = selectedLanguage === "mr" ? "mr-IN" : "hi-IN";

    let voices = synth.getVoices();

    if (!voices.length) {
      await new Promise((resolve) => {
        const onVoicesChanged = () => {
          synth.removeEventListener("voiceschanged", onVoicesChanged);
          resolve();
        };

        synth.addEventListener("voiceschanged", onVoicesChanged);
        setTimeout(() => {
          synth.removeEventListener("voiceschanged", onVoicesChanged);
          resolve();
        }, 2000);
      });

      voices = synth.getVoices();
    }

    const matchingVoices = voices.filter(
      (voice) => voice.lang.toLowerCase() === targetLang.toLowerCase()
    );

    const selectedVoice =
      selectedLanguage === "mr"
        ? matchingVoices[0]
        : matchingVoices.find((voice) =>
            voice.name.toLowerCase().includes("google")
          ) ||
          matchingVoices.find(
            (voice) => voice.name.toLowerCase() === "lekha"
          ) ||
          matchingVoices[0];

    if (!selectedVoice) {
      setError(
        selectedLanguage === "mr"
          ? "Marathi voice is not available on this device. Please install a Marathi voice."
          : "Hindi voice is not available on this device."
      );
      return;
    }

    synth.cancel();

    const utterance = new SpeechSynthesisUtterance(message);
    utterance.voice = selectedVoice;
    utterance.lang = targetLang;
    utterance.rate = 0.85;
    utterance.pitch = 1;
    utterance.volume = 1;

    utterance.onerror = (event) => {
      if (event.error === "interrupted" || event.error === "canceled") return;
      console.error("Speech playback error:", event.error);
      setError("Voice playback failed: " + event.error);
    };

    synth.resume();
    synth.speak(utterance);
  };

  const stopSpeaking = () => {
    marathiPlaybackIdRef.current += 1;
    if (marathiAudioSourceRef.current) {
      try { marathiAudioSourceRef.current.stop(); } catch {}
      marathiAudioSourceRef.current = null;
    }
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  };

  const handleLanguageChange = async (newLanguage) => {
    setLanguage(newLanguage);

    if (pages.length > 0) {
      await explainPages(pages, newLanguage);
    }
  };

  const handleQuestionSubmit = async (event, spokenQuery = null) => {
    event?.preventDefault();

    const query = (spokenQuery ?? question).trim();
    if (!query || isSearching || isConfirming) return;

    setError("");
    setQuestion("");
    addMessage("user", query);
    setIsSearching(true);
    setMatches([]);

    const isGenericPersonalQuery =
      /^(मेरी|मेरा|मेरे|मुझे|माझी|माझा|माझे|माझ्या|मला|my)(?:\s|$)/i.test(query) &&
      /(तारीख|सुनवाई|सुनावणी|पुढील|hearing|date|केस|case|स्थिति|स्थिती|status|कब|कधी|when)/i.test(query) &&
      !/\d/.test(query);

    if (confirmedCase && !/\d/.test(query)) {
      const asksDate = /(तारीख|सुनवाई|सुनावणी|पुढील|hearing|date|कब|कधी|when)/i.test(query);
      const asksStatus = /(स्थिति|स्थिती|स्टेटस|status|pending|लंबित|प्रलंबित)/i.test(query);
      const asksOrder = /(आदेश|ऑर्डर|order|मतलब|समझ|स्पष्टीकरण)/i.test(query);
      const asksCourt = /(कोर्ट|अदालत|न्यायालय|court)/i.test(query);

      if (asksDate || asksStatus || asksOrder || asksCourt) {
        const hearingDate = new Date(`${confirmedCase.next_hearing}T00:00:00`);
        const formattedDate = new Intl.DateTimeFormat(
          language === "mr" ? "mr-IN" : "hi-IN",
          { day: "numeric", month: "long", year: "numeric" }
        ).format(hearingDate);

        const answer = asksDate
          ? language === "hi"
            ? `आपकी अगली सुनवाई ${formattedDate} को है। ध्यान दें, यह डेमो केस की तारीख है।`
            : `तुमची पुढील सुनावणी ${formattedDate} रोजी आहे. लक्षात ठेवा, ही डेमो केसची तारीख आहे.`
          : asksStatus
            ? language === "hi"
              ? `आपके केस की स्थिति ${confirmedCase.status === "Pending" ? "लंबित" : confirmedCase.status} है।`
              : `तुमच्या केसची स्थिती ${confirmedCase.status === "Pending" ? "प्रलंबित" : confirmedCase.status} आहे.`
            : asksOrder
              ? `${confirmedCase.order_explanation} ${currentText.demo}`
              : language === "hi"
                ? `आपका केस ${confirmedCase.court} में है। यह केवल डेमो जानकारी है।`
                : `तुमची केस ${confirmedCase.court} येथे आहे. ही फक्त डेमो माहिती आहे.`;

        addMessage("assistant", answer);
        speak(answer);
        setIsSearching(false);
        return;
      }
    }

    if (isGenericPersonalQuery) {
      const prompt =
        language === "hi"
          ? "ज़रूर, मैं आपकी अगली सुनवाई की तारीख बता सकती हूँ। कृपया अपना केस नंबर या केस में दर्ज आवेदक का नाम बताइए।"
          : "नक्कीच, मी तुम्हाला पुढील सुनावणीची तारीख सांगू शकते. कृपया तुमचा केस नंबर किंवा केस मधील अर्जदाराचे नाव सांगा।";

      addMessage("assistant", prompt);
      speak(prompt);
      setIsSearching(false);
      return;
    }

    try {
      const response = await fetch("/api/cases/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Case search failed.");
      }

      if (!data.matches?.length) {
        addMessage("assistant", currentText.noMatch);
        speak(currentText.noMatch);
        return;
      }

      setMatches(data.matches);
      addMessage("assistant", currentText.found);

      const firstCase = data.matches[0];

      const spokenCaseNumber =
        firstCase.case_number === "DEMO-2026-001"
          ? language === "hi"
            ? "डेमो, दो हज़ार छब्बीस, शून्य शून्य एक"
            : "डेमो, दोन हजार सव्वीस, शून्य शून्य एक"
          : firstCase.case_number;

      const spokenCourt =
        firstCase.court === "Demo District Court, Mumbai"
          ? language === "hi"
            ? "डेमो जिला अदालत, मुंबई"
            : "डेमो जिल्हा न्यायालय, मुंबई"
          : firstCase.court;

      const spokenCaseType =
        firstCase.case_type === "Civil"
          ? language === "hi" ? "दीवानी मामला" : "दिवाणी प्रकरण"
          : firstCase.case_type;

      const spokenPetitioner =
        firstCase.petitioner === "Demo Applicant A"
          ? language === "hi" ? "डेमो आवेदक ए" : "डेमो अर्जदार ए"
          : firstCase.petitioner;

      const spokenRespondent =
        firstCase.respondent === "Demo Respondent A"
          ? language === "hi" ? "डेमो प्रतिवादी ए" : "डेमो प्रतिवादी ए"
          : firstCase.respondent;

      const caseAnnouncement =
        language === "hi"
          ? `मुझे एक मामला मिला है।
             केस नंबर: ${spokenCaseNumber}।
             अदालत: ${spokenCourt}।
             मामले का प्रकार: ${spokenCaseType}।
             याचिकाकर्ता: ${spokenPetitioner}।
             प्रतिवादी: ${spokenRespondent}।
             ध्यान दें: यह केवल डेमो जानकारी है। यह असली कोर्ट रिकॉर्ड नहीं है।
             क्या यह आपका मामला है? कृपया हाँ या नहीं बताएं।`
          : `मला एक प्रकरण सापडले आहे.
             केस नंबर: ${spokenCaseNumber}.
             न्यायालय: ${spokenCourt}.
             प्रकरणाचा प्रकार: ${spokenCaseType}.
             याचिकाकर्ता: ${spokenPetitioner}.
             प्रतिवादी: ${spokenRespondent}.
             लक्षात ठेवा: ही फक्त डेमो माहिती आहे. हा खरा न्यायालयीन रेकॉर्ड नाही.
             हे तुमचे प्रकरण आहे का? कृपया हो किंवा नाही सांगा.`;

      speak(caseAnnouncement);
    } catch (err) {
      setError(err.message || "Unable to search cases.");
    } finally {
      setIsSearching(false);
    }
  };

  const startVoiceInput = () => {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
      setError("Voice input is not supported here. Please use Chrome or Edge, or type your name or case number.");
      return;
    }

    if (isListening) {
      recognitionRef.current?.stop();
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = language === "mr" ? "mr-IN" : "hi-IN";
    recognition.interimResults = false;
    recognition.maxAlternatives = 5;

    recognition.onstart = () => {
      setIsListening(true);
      setError("");
    };

    recognition.onresult = (event) => {
      const alternatives = Array.from(event.results?.[0] ?? [])
        .map((result) => result.transcript?.trim())
        .filter(Boolean);

      const transcript = alternatives[0];

      if (!transcript) return;

      const normalizedTranscript = transcript
        .toLowerCase()
        .replace(/[.,!?।]/g, "")
        .trim();

      const affirmative = /^(हाँ|हां|जी हाँ|जी हां|हाँ यह मेरा केस है|हां यह मेरा केस है|जी हाँ यह मेरा केस है|हो|होय|हो ही मेरी केस है|हो ही माझी केस आहे|हो ही माझी केस है|होय ही माझी केस आहे|होय ही माझी केस है|हो मेरी केस है|हो, ही माझी केस आहे|हो ही माझी केस आहे|yes)$/u.test(normalizedTranscript);

      const negative = /^(नहीं|नही|जी नहीं|नहीं यह मेरा केस नहीं है|हां नहीं|नाही|नाही ही माझी केस नाही|नाही, ही माझी केस नाही|no)$/u.test(normalizedTranscript);

      if (matches.length > 0 && (affirmative || negative)) {
        if (matches.length === 1) {
          setQuestion("");
          handleConfirmation(matches[0].case_id, affirmative);
        } else {
          setError("Multiple cases found. Please select the correct case using the buttons.");
        }
        return;
      }

      const numberWords = {
        "शून्य": "0", "एक": "1", "दो": "2", "दोन": "2",
        "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5",
        "पाच": "5", "छह": "6", "छः": "6", "सहा": "6",
        "सात": "7", "आठ": "8", "नौ": "9", "नऊ": "9"
      };

      const toSearchableTranscript = (value) =>
        value
          .split(/\s+/u)
          .map((word) => numberWords[word] ?? word)
          .join(" ");

      const normalizeCaseNumber = (value) =>
        value
          .toLowerCase()
          .replace(/डेमो/g, "demo")
          .replace(/[०-९]/g, (digit) =>
            String("०१२३४५६७८९".indexOf(digit))
          )
          .replace(/[^a-z0-9]/g, "");

      const extractCaseNumber = (value) => {
        const normalized = normalizeCaseNumber(toSearchableTranscript(value));
        const match = normalized.match(/demo\d{7}/);

        if (!match) return null;

        return `DEMO-${match[0].slice(4, 8)}-${match[0].slice(8)}`;
      };

      const searchableTranscript =
        extractCaseNumber(transcript) ?? toSearchableTranscript(transcript);

      setQuestion(transcript);

      const findExactAlternative = async () => {
        for (const alternative of alternatives) {
          const candidate = extractCaseNumber(alternative) ?? toSearchableTranscript(alternative);

          try {
            const response = await fetch("/api/cases/search", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ query: candidate }),
            });

            if (!response.ok) continue;

            const data = await response.json();

            const exactMatch = data.matches?.some(
              (caseItem) =>
                normalizeCaseNumber(caseItem.case_number) ===
                normalizeCaseNumber(candidate)
            );

            if (exactMatch) return candidate;
          } catch {
            return null;
          }
        }

        return null;
      };

      findExactAlternative().then((exactQuery) => {
        handleQuestionSubmit(null, exactQuery ?? searchableTranscript);
      });
    };

    recognition.onerror = (event) => {
      setIsListening(false);

      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        setError("Microphone permission was denied. Please allow microphone access and try again.");
      } else if (event.error === "no-speech") {
        setError("No speech detected. Please try speaking again.");
      } else {
        setError("Voice input failed. Please try again or type your details.");
      }
    };

    recognition.onend = () => {
      setIsListening(false);
    };

    recognitionRef.current = recognition;

    try {
      recognition.start();
    } catch {
      setIsListening(false);
      setError("Could not start voice input. Please try again.");
    }
  };

  const handleConfirmation = async (caseId, confirmed) => {
    if (isConfirming) return;

    setIsConfirming(true);
    setError("");

    try {
      const response = await fetch("/api/cases/confirm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          case_id: caseId,
          confirmed,
          language,
        }),
      });

      const data = await response.json();

      if (!response.ok || !data.success) {
        throw new Error(data.message || "Unable to confirm this case.");
      }

      setMatches([]);

      if (!confirmed) {
        addMessage("user", currentText.no);
        addMessage("assistant", currentText.declined);
        return;
      }

      addMessage("user", currentText.yes);

      const caseData = data.case;
      setConfirmedCase(caseData);

      const hearingDate = new Date(`${caseData.next_hearing}T00:00:00`);
      const formattedHearingDate = new Intl.DateTimeFormat(
        language === "mr" ? "mr-IN" : "hi-IN",
        { day: "numeric", month: "long", year: "numeric" }
      ).format(hearingDate);

      const localizedOrder = {
        "The matter is listed for the next hearing.":
          language === "mr"
            ? "हे प्रकरण पुढील सुनावणीसाठी ठेवण्यात आले आहे."
            : "इस मामले को अगली सुनवाई के लिए रखा गया है।",
        "The court has directed the parties to submit documents.":
          language === "mr"
            ? "न्यायालयाने दोन्ही पक्षांना कागदपत्रे सादर करण्याचे निर्देश दिले आहेत."
            : "अदालत ने दोनों पक्षों को दस्तावेज़ जमा करने का निर्देश दिया है।",
      };

      const displayedOrder =
        localizedOrder[caseData.latest_order] || caseData.latest_order;

      const displayedStatus =
        caseData.status === "Pending"
          ? (language === "mr" ? "प्रलंबित" : "लंबित")
          : caseData.status;

      const details = [
        `${currentText.status}: ${displayedStatus}`,
        `${currentText.hearing}: ${formattedHearingDate}`,
        `${currentText.order}: ${displayedOrder}`,
        `${currentText.explanation}: ${caseData.simple_explanation}`,
        currentText.demo,
      ].join("\n");

      addMessage("assistant", details);
      speak(details);
      addMessage("assistant", currentText.ask);
    } catch (err) {
      setError(err.message || "Unable to confirm this case.");
    } finally {
      setIsConfirming(false);
    }
  };

  const explainPages = async (pageData, selectedLanguage) => {
    setIsExplaining(true);
    setError("");

    try {
      const response = await fetch("/api/orders/explain", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          language: selectedLanguage,
          pages: pageData,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Could not explain this document.");
      }

      setExplanations(data.explanations || []);
      setPdfMessage(data.message || "");

      const spokenExplanation = (data.explanations || [])
        .flatMap((page) => page.explanations || [])
        .join(" ");

      if (spokenExplanation.trim()) {
        speak(spokenExplanation, selectedLanguage);
      }
    } catch (err) {
      setError(err.message || "Something went wrong while explaining.");
      setExplanations([]);
    } finally {
      setIsExplaining(false);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) return;

    setIsUploading(true);
    setError("");
    setPdfMessage("");
    setPages([]);
    setExplanations([]);
    setDocumentInfo(null);
    setHearingDates([]);

    try {
      const formData = new FormData();
      formData.append("file", selectedFile);

      const response = await fetch("/api/orders/upload", {
        method: "POST",
        body: formData,
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "PDF upload failed.");
      }

      setPages(data.pages || []);
      setDocumentInfo(data.document || null);
      setHearingDates(data.hearing_dates || []);

      if (data.pages?.length) {
        await explainPages(data.pages, language);
      } else {
        setPdfMessage("No readable text was found in this PDF.");
      }
    } catch (err) {
      setError(err.message || "Unable to upload the PDF.");
    } finally {
      setIsUploading(false);
    }
  };

  if (!hasStarted) {
    return (
      <div className="welcome-gate">
        <div className="welcome-gate-card">
          <div className="brand-icon">न्य</div>
          <h1>NyayVaani</h1>
          <p className="welcome-tagline">JUSTICE IN YOUR LANGUAGE</p>
          <h2>{currentText.welcome}</h2>
          <p className="welcome-instruction">
            {language === "mr"
              ? "तुमची भाषा निवडा आणि पुढे जाण्यासाठी सुरुवात करा."
              : "अपनी भाषा चुनें और आगे बढ़ने के लिए शुरू करें।"}
          </p>
          <div className="welcome-language-options">
            {languages.map((item) => (
              <button
                key={item.code}
                className={`language-card ${language === item.code ? "active" : ""}`}
                onClick={() => handleLanguageChange(item.code)}
              >
                <strong>{item.label}</strong>
                <small>{item.english}</small>
              </button>
            ))}
          </div>
          <button
            className="welcome-start-button"
            onClick={() => {
              if (language === "mr") {
                const AudioContextClass = window.AudioContext || window.webkitAudioContext;
                if (AudioContextClass) {
                  if (!marathiAudioContextRef.current) {
                    marathiAudioContextRef.current = new AudioContextClass();
                  }
                  void marathiAudioContextRef.current.resume();
                }
              }
              speak(currentText.welcome);
              setHasStarted(true);
            }}
          >
            {language === "mr" ? "सुरू करा" : "शुरू करें"} <span>→</span>
          </button>
          <p className="welcome-note">🎙 Voice-powered legal assistance</p>
        </div>
      </div>
    );
  }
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
            Understand your court case and orders without complicated legal
            language. Speak naturally, listen and understand with NyayVaani.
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
                  onClick={() => handleLanguageChange(item.code)}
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
            <button
              className="mic-button"
              aria-label={isListening ? "Stop voice input" : "Start voice input"}
              onClick={startVoiceInput}
            >
              <span>🎙</span>
            </button>

            <p className="mic-title">Talk to NyayVaani</p>
            <p className="mic-subtitle">
              {isListening ? "Listening... speak your name or case number" : "Tap the microphone and speak your name or case number"}
            </p>
          </div>

          <section className="conversation-section">
            <div className="conversation-heading">
              <p className="section-label">YOUR CONVERSATION</p>
              <button
                type="button"
                onClick={() => {
                  setMessages([]);
                  setMatches([]);
                  setError("");
                  stopSpeaking();
                }}
              >
                New conversation
              </button>
            </div>

            <div className="conversation-messages" aria-live="polite">
              {messages.length === 0 && (
                <div className="chat-message assistant-message">
                  <p>{currentText.welcome}</p>
                  <button
                    type="button"
                    className="listen-button"
                    onClick={() => speak(currentText.welcome)}
                  >
                    🔊 {currentText.listen}
                  </button>
                </div>
              )}

              {messages.map((item) => (
                <div
                  key={item.id}
                  className={`chat-message ${
                    item.role === "user" ? "user-message" : "assistant-message"
                  }`}
                >
                  <p>{item.message}</p>
                  {item.role === "assistant" && (
                    <button
                      type="button"
                      className="listen-button"
                      onClick={() => speak(item.message)}
                    >
                      🔊 {currentText.listen}
                    </button>
                  )}
                </div>
              ))}

              {isSearching && (
                <div className="chat-message assistant-message">
                  <p>{currentText.searching}</p>
                </div>
              )}

              {matches.map((item) => (
                <div className="case-match-card" key={item.case_id}>
                  <p><strong>{currentText.caseNumber}:</strong> {item.case_number}</p>
                  <p><strong>{currentText.court}:</strong> {language === "hi" ? item.court.replace("Demo District Court", "डेमो जिला न्यायालय") : item.court.replace("Demo District Court", "डेमो जिल्हा न्यायालय")}</p>
                  <p><strong>{currentText.caseType}:</strong> {language === "hi" ? item.case_type === "Civil" ? "दीवानी" : "आपराधिक" : item.case_type === "Civil" ? "दिवाणी" : "फौजदारी"}</p>
                  <p><strong>{currentText.petitioner}:</strong> {language === "hi" ? item.petitioner.replace("Demo Applicant", "डेमो आवेदक") : item.petitioner.replace("Demo Applicant", "डेमो अर्जदार")}</p>
                  <p><strong>{currentText.respondent}:</strong> {language === "hi" ? item.respondent.replace("Demo Respondent", "डेमो प्रतिवादी") : item.respondent.replace("Demo Respondent", "डेमो प्रतिवादी")}</p>
                  <p className="demo-warning">{currentText.demo}</p>

                  <div className="confirmation-buttons">
                    <button
                      type="button"
                      disabled={isConfirming}
                      onClick={() => handleConfirmation(item.case_id, true)}
                    >
                      {currentText.yes}
                    </button>
                    <button
                      type="button"
                      disabled={isConfirming}
                      onClick={() => handleConfirmation(item.case_id, false)}
                    >
                      {currentText.no}
                    </button>
                  </div>
                </div>
              ))}
              {confirmedCase && (
                <div className="follow-up-questions">
                  <p>{language === "hi" ? "आप ये सवाल भी पूछ सकते हैं:" : "तुम्ही हे प्रश्नही विचारू शकता:"}</p>
                  {(language === "hi"
                    ? [
                        "मेरी अगली सुनवाई कब है?",
                        "मेरे केस की स्थिति क्या है?",
                        "आखिरी आदेश का मतलब क्या है?",
                        "मेरा केस किस कोर्ट में है?"
                      ]
                    : [
                        "माझी पुढील सुनावणी कधी आहे?",
                        "माझ्या केसची स्थिती काय आहे?",
                        "शेवटच्या आदेशाचा अर्थ काय आहे?",
                        "माझी केस कोणत्या कोर्टात आहे?"
                      ]
                  ).map((questionText) => (
                    <button
                      key={questionText}
                      type="button"
                      disabled={isSearching || isConfirming}
                      onClick={() => handleQuestionSubmit(null, questionText)}
                    >
                      {questionText}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <form className="input-section" onSubmit={handleQuestionSubmit}>
              <input
                ref={questionInputRef}
                type="text"
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                placeholder={currentText.placeholder}
                disabled={isSearching || isConfirming}
              />
              <button
                className="send-button"
                type="submit"
                disabled={isSearching || isConfirming || !question.trim()}
              >
                {currentText.send} ↗
              </button>
            </form>

            {error && (
              <p className="document-error" role="alert">
                {error}
              </p>
            )}

            <button
              type="button"
              className="listen-button"
              onClick={stopSpeaking}
            >
              {currentText.stop}
            </button>
          </section>

          <details className="document-section">
            <summary>Have a court order PDF? Explain it here</summary>

            <p className="section-label">OPTIONAL PDF EXPLANATION</p>

            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,application/pdf"
              className="pdf-file-input"
              onChange={(event) =>
                setSelectedFile(event.target.files?.[0] || null)
              }
            />

            <div className="document-upload-controls">
              <button
                type="button"
                className="pdf-select-button"
                onClick={() => fileInputRef.current?.click()}
              >
                Choose PDF
              </button>
              <span className="selected-file-name">
                {selectedFile ? selectedFile.name : "No file selected"}
              </span>
            </div>

            <button
              type="button"
              className="pdf-upload-button"
              onClick={handleUpload}
              disabled={!selectedFile || isUploading || isExplaining}
            >
              {isUploading
                ? "Uploading..."
                : isExplaining
                  ? "Preparing explanation..."
                  : "Upload & Explain"}
            </button>

            {pdfMessage && (
              <p className="document-message">{pdfMessage}</p>
            )}

            {documentInfo && (
              <div className="document-info">
                <strong>{documentInfo.filename}</strong>
                <span>{documentInfo.total_pages} pages extracted</span>
              </div>
            )}

            {hearingDates.length > 0 && (
              <div className="hearing-dates">
                <h3>Hearing dates found in the document</h3>
                {hearingDates.map((item, index) => (
                  <p key={`${item.page_number}-${index}`}>
                    Page {item.page_number}: {item.date_text} — Not verified
                  </p>
                ))}
              </div>
            )}

            {pdfPreviewUrl && (
              <div className="document-workspace">
                <section className="pdf-preview-panel">
                  <h3>{language === "mr" ? "मूळ कोर्ट ऑर्डर" : "मूल कोर्ट ऑर्डर"}</h3>
                  <iframe
                    title="Original court order PDF"
                    src={pdfPreviewUrl}
                    className="pdf-preview-frame"
                  />
                </section>

                <section className="explanation-panel">
                  <h3>
                    {language === "mr"
                      ? "सोप्या भाषेत स्पष्टीकरण"
                      : "आसान भाषा में समझें"}
                  </h3>

                  {isExplaining && (
                    <p className="document-message">
                      {language === "mr"
                        ? "तुमच्या भाषेत स्पष्टीकरण तयार होत आहे..."
                        : "आपकी भाषा में स्पष्टीकरण तैयार हो रहा है..."}
                    </p>
                  )}

                  {explanations.length > 0 ? (
                    explanations.map((item, index) => (
                      <article
                        className="explanation-item"
                        key={`${item.page_number}-${index}`}
                      >
                        <p className="explanation-page">
                          {language === "mr" ? "पान" : "पृष्ठ"} {item.page_number}
                        </p>
                        <p className="original-text">
                          <strong>
                            {language === "mr" ? "मूळ मजकूर:" : "मूल पाठ:"}
                          </strong>{" "}
                          {item.original_text}
                        </p>
                        {item.explanations.map((explanation, explanationIndex) => (
                          <p
                            className="translated-explanation"
                            key={explanationIndex}
                          >
                            {explanation}
                          </p>
                        ))}
                      </article>
                    ))
                  ) : (
                    !isExplaining && (
                      <p className="document-message">
                        {pdfMessage ||
                          (language === "mr"
                            ? "PDF अपलोड करा आणि स्पष्टीकरण मिळवा."
                            : "PDF अपलोड करें और उसका आसान मतलब जानें।")}
                      </p>
                    )
                  )}
                </section>
              </div>
            )}
          </details>

          <div className="privacy-note">
            <span>🔒</span> Your documents and conversations are treated with
            care.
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
                (height, index) => (
                  <span key={index} style={{ height: `${height}px` }} />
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
        <span>© 2026 NyayVaani</span>
        <span>Making justice easier to understand.</span>
        <span>Built with purpose ♥</span>
      </footer>
    </div>
  );
}

export default App;
