/**
 * Hook that listens for 'ai-tts' events and plays audio from a TTS server.
 *
 * Features a robust queuing system:
 * - ALL tokens are accumulated — nothing is dropped
 * - Sentences are flushed to a queue on sentence boundaries (., !, ?, \n)
 * - Queue processes one at a time: fetch audio → wait for completion → next
 * - Auto-flushes remaining buffer when LLM finishes streaming
 * - Handles rapid LLM streaming without dropping any text
 *
 * Requires a running TTS server (edge_tts_server.py or piper_server.py).
 */
import { useEffect, useRef, useCallback, useState } from "react";

export function useTtsServerAudio() {
  const [ttsServerUrl, setTtsServerUrl] = useState("http://localhost:5010/tts");
  const [isPlaying, setIsPlaying] = useState(false);
  const [queueLength, setQueueLength] = useState(0);
    const audioRef = useRef(null);
  const bufferRef = useRef({ text: "", model: "", voice: "" });
  const queueRef = useRef([]);
  const playingRef = useRef(false);
  const pendingFetchesRef = useRef(0);
  const flushTimerRef = useRef(null);

  /**
   * Process the next item in the queue.
   * Each item has already been fetched — we just play the audio.
   */
  const playNext = useCallback(() => {
    if (playingRef.current || queueRef.current.length === 0) return;

    playingRef.current = true;
    setIsPlaying(true);
    setQueueLength(queueRef.current.length);

    const { url, text } = queueRef.current.shift();
    setQueueLength(queueRef.current.length);

    // Clean up previous audio
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }

    const audio = new Audio(url);
    audioRef.current = audio;

    audio.onended = () => {
      playingRef.current = false;
      setIsPlaying(false);
      URL.revokeObjectURL(url);
      playNext(); // Process next in queue
    };

    audio.onerror = () => {
      console.warn("[TTS] Audio playback error for:", text.substring(0, 40));
      playingRef.current = false;
      setIsPlaying(false);
      URL.revokeObjectURL(url);
      playNext(); // Skip failed item, try next
    };

    audio.play().catch((err) => {
      console.warn("[TTS] Play error:", err);
      playingRef.current = false;
      setIsPlaying(false);
      playNext();
    });
  }, []);

    /**
   * Fetch TTS audio for a text sentence, then queue it for playback.
   * Uses model/voice from the event, or defaults to the piper model name.
   */
  const fetchForQueue = useCallback(
    async (text, model = "", voice = "") => {
      pendingFetchesRef.current++;
      try {
        const payload = { input: text };
        if (model) payload.model = model;
        if (voice) payload.voice = voice;

        const res = await fetch(ttsServerUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });

        if (!res.ok) {
          console.warn("[TTS] Server error:", res.status, "for text:", text.substring(0, 40));
          return;
        }

        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        queueRef.current.push({ url, text });
        setQueueLength(queueRef.current.length);
        playNext();
      } catch (err) {
        console.warn("[TTS] Fetch error:", err);
      } finally {
        pendingFetchesRef.current--;
      }
    },
    [ttsServerUrl, playNext]
  );

    /**
   * Flush the current buffer as a complete sentence to the TTS queue.
   * Returns true if flushed, false if buffer was empty.
   */
  const flushBuffer = useCallback(() => {
    const sentence = bufferRef.current.text.trim();
    const model = bufferRef.current.model;
    const voice = bufferRef.current.voice;
    bufferRef.current = { text: "", model: "", voice: "" };
    if (sentence) {
      fetchForQueue(sentence, model, voice);
      return true;
    }
    return false;
  }, [fetchForQueue]);

    /**
   * Handle incoming TTS tokens from the LLM stream.
   * Accumulates tokens and flushes on sentence boundaries.
   * Also auto-flushes on a short timer if the stream pauses mid-sentence.
   */
  useEffect(() => {
    const handleTts = (event) => {
      const { token, model, voice } = event.detail;
      if (!token) return;

      // Reset the idle flush timer on each token
      if (flushTimerRef.current) {
        clearTimeout(flushTimerRef.current);
      }
      flushTimerRef.current = setTimeout(() => {
        flushBuffer();
      }, 3000); // Flush after 3s of silence

      // Store the model/voice from the first token of a new sentence
      if (!bufferRef.current.model && model) {
        bufferRef.current.model = model;
      }
      if (!bufferRef.current.voice && voice) {
        bufferRef.current.voice = voice;
      }

      // Accumulate tokens
      bufferRef.current.text += token;

      // Flush on sentence boundaries for natural speech
      if (/[.!?\n]/.test(token)) {
        flushBuffer();
      }

      // Auto-flush if buffer gets too long (no sentence boundary in a while)
      if (bufferRef.current.text.length > 200) {
        flushBuffer();
      }
    };

    // Also listen for "ai-tts-end" to flush remaining buffer
    const handleTtsEnd = () => {
      if (flushTimerRef.current) {
        clearTimeout(flushTimerRef.current);
      }
      flushBuffer();
    };

    window.addEventListener("ai-tts", handleTts);
    window.addEventListener("ai-tts-end", handleTtsEnd);
    return () => {
      window.removeEventListener("ai-tts", handleTts);
      window.removeEventListener("ai-tts-end", handleTtsEnd);
      if (flushTimerRef.current) {
        clearTimeout(flushTimerRef.current);
      }
    };
  }, [flushBuffer]);

    /**
   * Stop all playback and clear all queues.
   */
  const stop = useCallback(() => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }

    // Revoke all queued blob URLs
    while (queueRef.current.length > 0) {
      const item = queueRef.current.shift();
      if (item?.url) URL.revokeObjectURL(item.url);
    }

    bufferRef.current = { text: "", model: "", voice: "" };
    playingRef.current = false;
    setIsPlaying(false);
    setQueueLength(0);
  }, []);

  return { isPlaying, queueLength, stop };
}
