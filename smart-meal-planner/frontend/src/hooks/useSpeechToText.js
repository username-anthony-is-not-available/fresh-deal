import { useState, useRef, useCallback } from 'react';

export function useSpeechToText({ language = 'en-CA', onResult } = {}) {
  const [isListening, setIsListening] = useState(false);
  const [transcript, setTranscript] = useState('');
  const recognitionRef = useRef(null);

  const SpeechRecognition =
    typeof window !== 'undefined' &&
    (window.SpeechRecognition || window.webkitSpeechRecognition);

  const isSupported = Boolean(SpeechRecognition);

  const startListening = useCallback(() => {
    if (!SpeechRecognition) return false;
    const recognition = new SpeechRecognition();
    recognition.lang = language === 'fr' ? 'fr-CA' : language === 'en' ? 'en-CA' : language;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.onstart = () => setIsListening(true);
    recognition.onend = () => setIsListening(false);
    recognition.onerror = () => setIsListening(false);
    recognition.onresult = (event) => {
      const text = event?.results?.[0]?.[0]?.transcript || '';
      setTranscript(text);
      if (text && onResult) onResult(text);
    };

    recognitionRef.current = recognition;
    recognition.start();
    return true;
  }, [SpeechRecognition, language, onResult]);

  const stopListening = useCallback(() => {
    if (recognitionRef.current) {
      recognitionRef.current.stop();
      setIsListening(false);
    }
  }, []);

  return {
    isSupported,
    isListening,
    transcript,
    startListening,
    stopListening,
  };
}
