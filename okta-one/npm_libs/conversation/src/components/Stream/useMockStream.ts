import { MOCK_TEXT_STREAM_TOKENS } from './data.mock';
import { MutableRefObject, useCallback, useRef, useState } from 'react';

export const useMockStream = () => {
  const mockData = MOCK_TEXT_STREAM_TOKENS;
  const [textArray, setTextArray] = useState<string[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [isDone, setIsDone] = useState(false);
  const timeoutRef: MutableRefObject<NodeJS.Timeout | null> = useRef(null);

  const startStream = useCallback(() => {
    setTextArray([]);
    setIsStreaming(true);
    setIsDone(false);

    let currentIndex = 0;

    const pushChunk = () => {
      if (currentIndex < mockData.length) {
        setTextArray((prev) => [...prev, mockData[currentIndex]]);
        currentIndex++;
        const delay = Math.floor(Math.random() * 60) + 10;
        timeoutRef.current = setTimeout(pushChunk, delay);
      } else {
        setIsStreaming(false);
        setIsDone(true);
      }
    };

    pushChunk();
  }, [mockData]);

  const stopStream = useCallback(() => {
    if (timeoutRef.current) {
      clearTimeout(timeoutRef.current);
      setIsStreaming(false);
    }
  }, []);

  return { textArray, isStreaming, isDone, startStream, stopStream };
};
