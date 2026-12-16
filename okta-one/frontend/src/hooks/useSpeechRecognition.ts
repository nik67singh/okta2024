import { useCallback, useEffect, useRef, useState } from 'react';

interface SpeechRecognitionHandlers {
  onTranscriptUpdate: (transcript: string) => void;
  onCommit: (finalTranscript: string) => void;
  onCancel: () => void;
}

export const useSpeechRecognition = ({
  onTranscriptUpdate,
  onCommit,
  onCancel,
}: SpeechRecognitionHandlers) => {
  const [isRecording, setIsRecording] = useState(false);
  // Lazy initializer: runs once on mount, never triggers a re-render
  const [isSupported] = useState(
    () =>
      typeof window !== 'undefined' &&
      ('SpeechRecognition' in window || 'webkitSpeechRecognition' in window)
  );
  const recognitionRef = useRef<SpeechRecognition | null>(null);
  const accumulatedFinalRef = useRef('');
  const isCancelledRef = useRef(false);

  // Keep callbacks in refs so event handlers never go stale.
  // Updated in an effect (not during render) to satisfy react-hooks/refs.
  const onTranscriptUpdateRef = useRef(onTranscriptUpdate);
  const onCommitRef = useRef(onCommit);
  const onCancelRef = useRef(onCancel);
  useEffect(() => {
    onTranscriptUpdateRef.current = onTranscriptUpdate;
    onCommitRef.current = onCommit;
    onCancelRef.current = onCancel;
  });

  // Release the mic if the component unmounts while recording
  useEffect(() => {
    return () => {
      recognitionRef.current?.abort();
    };
  }, []);

  const start = useCallback(() => {
    const SpeechRecognitionAPI =
      window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!SpeechRecognitionAPI) return;

    accumulatedFinalRef.current = '';
    isCancelledRef.current = false;

    const recognition = new SpeechRecognitionAPI();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = navigator.language;

    recognition.onresult = (event: SpeechRecognitionEvent) => {
      let interim = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        if (result.isFinal) {
          accumulatedFinalRef.current += result[0].transcript;
        } else {
          interim += result[0].transcript;
        }
      }
      onTranscriptUpdateRef.current(accumulatedFinalRef.current + interim);
    };

    recognition.onerror = () => {
      isCancelledRef.current = true;
      setIsRecording(false);
      onCancelRef.current();
    };

    recognition.onend = () => {
      setIsRecording(false);
      if (!isCancelledRef.current) {
        onCommitRef.current(accumulatedFinalRef.current);
      }
    };

    recognition.start();
    recognitionRef.current = recognition;
    setIsRecording(true);
  }, []);

  const confirm = useCallback(() => {
    if (!recognitionRef.current) return;
    isCancelledRef.current = false;
    recognitionRef.current.stop();
  }, []);

  const cancel = useCallback(() => {
    isCancelledRef.current = true;
    recognitionRef.current?.abort();
    setIsRecording(false);
    onCancelRef.current();
  }, []);

  return { isRecording, isSupported, start, confirm, cancel };
};
