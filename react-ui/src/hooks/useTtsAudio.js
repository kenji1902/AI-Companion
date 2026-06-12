/**
 * Hook that listens for 'ai-tts' custom events and plays them
 * via the Web Speech API (browser-native TTS).
 *
 * This is the simplest approach — no audio server needed.
 * The browser's built-in TTS handles playback directly.
 *
 * For higher quality, replace with an audio blob player
 * that fetches from the TTS server URL instead.
 */
import { useEffect, useRef, useCallback } from "react";

export function useTtsAudio() {
  const synthRef = useRef(null);
  const queueRef = useRef([]);
  const speakingRef = useRef(false);

  useEffect(() => {
    synthRef.current = window.speechSynthesis;

    const handleTts = (event) => {
      const { token } = event.detail;
      if (!token || !token.trim()) return;

      // For browser TTS, we accumulate short segments
      // to avoid choppy speech on very short tokens
      queueRef.current.push(token);
      processQueue();
    };

    window.addEventListener("ai-tts", handleTts);
    return () => window.removeEventListener("ai-tts", handleTts);
  }, []);

  const processQueue = useCallback(() => {
    if (speakingRef.current || queueRef.current.length === 0) return;
    if (!synthRef.current) return;

    // Take accumulated text (up to a sentence) for smoother speech
    let text = "";
    while (queueRef.current.length > 0) {
      text += queueRef.current.shift();
      if (text.includes(".") || text.includes("!") || text.includes("?")) {
        break;
      }
    }

    if (!text.trim()) {
      processQueue();
      return;
    }

    speakingRef.current = true;
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 1.0;
    utterance.pitch = 1.0;

    // Pick a voice if available
    const voices = synthRef.current.getVoices();
    const englishVoice = voices.find((v) => v.lang.startsWith("en"));
    if (englishVoice) utterance.voice = englishVoice;

    utterance.onend = () => {
      speakingRef.current = false;
      processQueue();
    };

    utterance.onerror = () => {
      speakingRef.current = false;
      processQueue();
    };

    synthRef.current.speak(utterance);
  }, []);

  const stop = useCallback(() => {
    if (synthRef.current) {
      synthRef.current.cancel();
    }
    queueRef.current = [];
    speakingRef.current = false;
  }, []);

  return { stop };
}
